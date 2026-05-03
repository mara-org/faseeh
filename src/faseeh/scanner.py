from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable, Optional, Union
from urllib.error import URLError
from urllib.request import Request, urlopen

from .models import Finding, ProjectResult, ScanResult
from .parser import Node, parse_html, walk

ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
LATIN_RE = re.compile(r"[A-Za-z]")
DIGIT_RE = re.compile(r"\d")
SAR_RE = re.compile(r"(ر\.?س|ريال|SAR|SR)", re.IGNORECASE)
PHONE_WORD_RE = re.compile(r"(phone|mobile|tel|جوال|هاتف|رقم)", re.IGNORECASE)
SAUDI_PHONE_HINT_RE = re.compile(r"(05|\+966|966|5xxxxxxxx|05x|٥)", re.IGNORECASE)
LTR_TOKEN_RE = re.compile(
    r"(@[\w.-]+|https?://\S+|www\.\S+|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+|[A-Za-z][A-Za-z0-9_-]{1,})"
)
ADDRESS_WORD_RE = re.compile(
    r"(address|street|city|district|neighbou?rhood|عنوان|شارع|مدينة|حي)", re.IGNORECASE
)
INLINE_ISOLATION_TAGS = {"bdi", "code", "kbd"}

TEXT_TAGS = {"p", "span", "a", "li", "label", "button", "td", "th", "h1", "h2", "h3", "h4"}
FORM_TAGS = {"input", "textarea", "select"}
SKIP_DIRS = {".git", ".hg", ".svn", "__pycache__", "node_modules", "dist", "build", ".venv", "venv"}
HTML_EXTENSIONS = {".html", ".htm"}


def scan_any(target: str) -> Union[ScanResult, ProjectResult]:
    path = Path(target)
    if not target.startswith(("http://", "https://")) and path.is_dir():
        return scan_directory(path)
    return scan_target(target)


def scan_directory(path: Path) -> ProjectResult:
    files = list(_html_files(path))
    results = [scan_target(str(file)) for file in files]
    summary = _empty_summary()
    for result in results:
        for severity, count in result.summary.items():
            summary[severity] += count
    status = _status(summary)
    return ProjectResult(target=str(path), status=status, summary=summary, results=results)


def scan_target(target: str) -> ScanResult:
    html = load_target(target)
    root = parse_html(html)
    findings = sorted(_scan(root), key=lambda item: (-_severity_rank(item.severity), item.location))
    summary = _empty_summary()
    for finding in findings:
        summary[finding.severity] += 1
    status = _status(summary)
    return ScanResult(target=target, status=status, summary=summary, findings=findings)


def load_target(target: str) -> str:
    try:
        if target.startswith(("http://", "https://")):
            request = Request(target, headers={"User-Agent": "faseeh/0.1"})
            with urlopen(request, timeout=10) as response:
                content_type = response.headers.get("Content-Type", "")
                if "html" not in content_type and content_type:
                    raise ValueError(f"target does not look like HTML: {content_type}")
                return response.read().decode("utf-8", errors="replace")
        return Path(target).read_text(encoding="utf-8")
    except (OSError, URLError) as exc:
        raise ValueError(f"could not read target {target}: {exc}") from exc


def _scan(root: Node) -> Iterable[Finding]:
    nodes = walk(root)
    full_text = root.text
    html_node = _first_tag(nodes, "html")
    body_node = _first_tag(nodes, "body")
    lang = (html_node.attrs.get("lang", "") if html_node else "").lower()
    direction = _page_direction(html_node, body_node)

    if _has_arabic(full_text) and "ar" not in lang:
        yield Finding(
            severity="medium",
            category="document_language",
            location=_location(html_node or root),
            excerpt=lang or "<missing>",
            message="Arabic content is present but the document language is not Arabic.",
            suggestion='Set lang="ar" or an Arabic locale such as lang="ar-SA" on the html tag.',
        )

    if _has_arabic(full_text) and direction != "rtl":
        yield Finding(
            severity="high",
            category="rtl_direction",
            location=_location(body_node or html_node or root),
            excerpt=direction or "<missing>",
            message="Arabic content is present but the page is not explicitly RTL.",
            suggestion='Set dir="rtl" on html or body for Arabic-first pages.',
        )

    for node in nodes:
        if node.tag in FORM_TAGS:
            yield from _check_form_field(node)
        text = _clean(node.text)
        if not text:
            continue
        if node.tag in {"button", "a"}:
            yield from _check_action_text(node, text)
        if node.tag in TEXT_TAGS:
            yield from _check_mixed_direction(node, text)
            yield from _check_currency(node, text)
        if node.tag == "label":
            yield from _check_label(node, text)


def _check_action_text(node: Node, text: str) -> Iterable[Finding]:
    classes = node.attrs.get("class", "")
    if _has_arabic(text) and "nowrap" in classes:
        yield Finding(
            severity="high",
            category="text_overflow_risk",
            location=_location(node),
            excerpt=_excerpt(text),
            message="Arabic text is placed in an action element that appears to prevent wrapping.",
            suggestion="Allow wrapping or define a responsive min-width for Arabic labels.",
        )
        return
    if _has_arabic(text) and len(text) > 34:
        yield Finding(
            severity="medium",
            category="text_overflow_risk",
            location=_location(node),
            excerpt=_excerpt(text),
            message="Arabic action text is long enough to cause button or link overflow on mobile.",
            suggestion="Test this action on a narrow viewport or shorten the label.",
        )


def _check_mixed_direction(node: Node, text: str) -> Iterable[Finding]:
    if not (_has_arabic(text) and LTR_TOKEN_RE.search(text)):
        return
    if _has_isolation(node):
        return
    if node.attrs.get("dir") in {"auto", "rtl"} and node.tag in {"bdi", "code"}:
        return
    yield Finding(
        severity="medium",
        category="mixed_direction",
        location=_location(node),
        excerpt=_excerpt(text),
        message="Arabic and Latin text are mixed without an obvious direction isolation hint.",
        suggestion='Wrap Latin tokens with bdi/code or set dir="auto" on the inline text container.',
    )


def _check_currency(node: Node, text: str) -> Iterable[Finding]:
    if not DIGIT_RE.search(text):
        return
    has_money_words = any(word in text for word in ["المجموع", "الإجمالي", "الضريبة", "الشحن", "سعر"])
    if has_money_words and not SAR_RE.search(text):
        yield Finding(
            severity="medium",
            category="currency_format",
            location=_location(node),
            excerpt=_excerpt(text),
            message="A money-related Arabic label has a number but no visible SAR/riyal currency marker.",
            suggestion="Show ر.س, ريال, or SAR consistently next to Saudi money amounts.",
        )
    if SAR_RE.search(text) and re.search(r"\d+\.\d{3,}", text):
        yield Finding(
            severity="low",
            category="currency_format",
            location=_location(node),
            excerpt=_excerpt(text),
            message="SAR amount has more than two decimal places.",
            suggestion="Use two decimal places for money amounts unless the product has a clear reason.",
        )


def _check_form_field(node: Node) -> Iterable[Finding]:
    attrs = " ".join(node.attrs.get(key, "") for key in ["name", "id", "placeholder", "aria-label", "type"])
    if PHONE_WORD_RE.search(attrs):
        placeholder = node.attrs.get("placeholder", "")
        pattern = node.attrs.get("pattern", "")
        inputmode = node.attrs.get("inputmode", "")
        if not (SAUDI_PHONE_HINT_RE.search(placeholder) or SAUDI_PHONE_HINT_RE.search(pattern)):
            yield Finding(
                severity="medium",
                category="saudi_phone_hint",
                location=_location(node),
                excerpt=_excerpt(attrs),
                message="Phone field is detected but does not show a Saudi phone format hint.",
                suggestion="Add a placeholder or helper text such as 05XXXXXXXX or +9665XXXXXXXX.",
            )
        if inputmode and inputmode not in {"tel", "numeric"}:
            yield Finding(
                severity="low",
                category="saudi_phone_hint",
                location=_location(node),
                excerpt=inputmode,
                message="Phone field inputmode is not optimized for numeric or telephone input.",
                suggestion='Use inputmode="tel" or inputmode="numeric" for Saudi phone fields.',
            )
    if ADDRESS_WORD_RE.search(attrs):
        placeholder = node.attrs.get("placeholder", "")
        aria = node.attrs.get("aria-label", "")
        readable_hint = " ".join([placeholder, aria])
        if readable_hint and LATIN_RE.search(readable_hint) and not _has_arabic(readable_hint):
            yield Finding(
                severity="medium",
                category="local_address_hint",
                location=_location(node),
                excerpt=_excerpt(readable_hint),
                message="Local address field uses a generic non-Arabic hint on an Arabic/Saudi flow.",
                suggestion="Use a local Arabic hint such as المدينة، الحي، الشارع، أو رقم المبنى.",
            )


def _check_label(node: Node, text: str) -> Iterable[Finding]:
    if PHONE_WORD_RE.search(text) and not SAUDI_PHONE_HINT_RE.search(text):
        yield Finding(
            severity="low",
            category="saudi_phone_hint",
            location=_location(node),
            excerpt=_excerpt(text),
            message="Phone label is Arabic but does not explain the expected Saudi number format.",
            suggestion="Add nearby helper text with the expected Saudi mobile format.",
        )


def _has_arabic(text: str) -> bool:
    return bool(ARABIC_RE.search(text))


def _has_isolation(node: Node) -> bool:
    if node.tag in INLINE_ISOLATION_TAGS:
        return True
    if node.attrs.get("dir") == "auto":
        return True
    return any(child.tag in INLINE_ISOLATION_TAGS or child.attrs.get("dir") == "auto" for child in node.children)


def _page_direction(html_node: Optional[Node], body_node: Optional[Node]) -> str:
    if body_node and body_node.attrs.get("dir"):
        return body_node.attrs["dir"].lower()
    if html_node and html_node.attrs.get("dir"):
        return html_node.attrs["dir"].lower()
    return ""


def _first_tag(nodes: list[Node], tag: str) -> Optional[Node]:
    for node in nodes:
        if node.tag == tag:
            return node
    return None


def _location(node: Node) -> str:
    identifier = node.attrs.get("id")
    if identifier:
        return f"{node.tag}#{identifier}:{node.line}"
    classes = node.attrs.get("class")
    if classes:
        return f"{node.tag}.{classes.split()[0]}:{node.line}"
    return f"{node.tag}:{node.line}"


def _clean(text: str) -> str:
    return " ".join(text.split())


def _excerpt(text: str, limit: int = 90) -> str:
    clean = _clean(text)
    if len(clean) <= limit:
        return clean
    return clean[: limit - 1] + "..."


def _severity_rank(value: str) -> int:
    return {"high": 3, "medium": 2, "low": 1}.get(value, 0)


def _empty_summary() -> dict[str, int]:
    return {"high": 0, "medium": 0, "low": 0}


def _status(summary: dict[str, int]) -> str:
    if summary["high"]:
        return "block"
    if summary["medium"] or summary["low"]:
        return "review"
    return "pass"


def _html_files(path: Path) -> Iterable[Path]:
    for item in sorted(path.rglob("*")):
        if any(part in SKIP_DIRS for part in item.parts):
            continue
        if item.is_file() and item.suffix.lower() in HTML_EXTENSIONS:
            yield item
