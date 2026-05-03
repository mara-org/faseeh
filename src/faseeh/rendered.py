from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Iterable, Optional, Union

from .models import Finding, ProjectResult, ScanResult
from .scanner import HTML_EXTENSIONS, SKIP_DIRS, scan_target

try:
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
    from playwright.sync_api import sync_playwright
except Exception:
    PlaywrightTimeoutError = TimeoutError
    sync_playwright = None


VIEWPORTS = {
    "desktop": {"width": 1366, "height": 768},
    "mobile": {"width": 390, "height": 844},
}

RENDER_SCRIPT = r"""
() => {
  const arabicRe = /[\u0600-\u06FF]/;
  const tags = new Set(["BUTTON", "A", "LABEL", "P", "SPAN", "H1", "H2", "H3", "H4", "LI", "TD", "TH", "INPUT", "TEXTAREA", "SELECT"]);
  const textOf = (element) => {
    if (element instanceof HTMLInputElement || element instanceof HTMLTextAreaElement) {
      return element.placeholder || element.value || element.getAttribute("aria-label") || "";
    }
    return (element.innerText || element.textContent || "").trim().replace(/\s+/g, " ");
  };
  const cssPath = (element) => {
    if (!element || !element.tagName) return "document";
    if (element.id) return `${element.tagName.toLowerCase()}#${element.id}`;
    const cls = String(element.className || "").trim().split(/\s+/).filter(Boolean)[0];
    if (cls) return `${element.tagName.toLowerCase()}.${cls}`;
    const parent = element.parentElement;
    if (!parent) return element.tagName.toLowerCase();
    const siblings = Array.from(parent.children).filter((child) => child.tagName === element.tagName);
    const index = siblings.indexOf(element) + 1;
    return `${element.tagName.toLowerCase()}:nth-of-type(${index})`;
  };
  const visible = (element) => {
    const style = window.getComputedStyle(element);
    const rect = element.getBoundingClientRect();
    return style.display !== "none" && style.visibility !== "hidden" && rect.width > 0 && rect.height > 0;
  };
  const findings = [];
  const pageText = document.body ? document.body.innerText || "" : "";
  const direction = document.body ? window.getComputedStyle(document.body).direction : window.getComputedStyle(document.documentElement).direction;
  if (arabicRe.test(pageText) && direction !== "rtl") {
    findings.push({
      category: "rendered_rtl_direction",
      severity: "high",
      selector: "body",
      text: direction || "<missing>",
      message: "Rendered page direction is not RTL even though Arabic content is visible.",
      suggestion: "Set dir=\"rtl\" on html/body and verify computed direction in the browser."
    });
  }
  for (const element of Array.from(document.querySelectorAll("*"))) {
    if (!tags.has(element.tagName) || !visible(element)) continue;
    const text = textOf(element);
    if (!arabicRe.test(text)) continue;
    const rect = element.getBoundingClientRect();
    const horizontalTextOverflow = element.scrollWidth > element.clientWidth + 2;
    const verticalTextOverflow = element.scrollHeight > element.clientHeight + 2;
    const viewportOverflow = rect.left < -2 || rect.right > window.innerWidth + 2;
    if (horizontalTextOverflow || verticalTextOverflow) {
      findings.push({
        category: "rendered_text_overflow",
        severity: "high",
        selector: cssPath(element),
        text,
        message: "Rendered Arabic text overflows its element box.",
        suggestion: "Allow wrapping, reduce fixed widths, or test the component with longer Arabic labels."
      });
    }
    if (viewportOverflow && !["HTML", "BODY"].includes(element.tagName)) {
      findings.push({
        category: "rendered_viewport_overflow",
        severity: "high",
        selector: cssPath(element),
        text,
        message: "Rendered Arabic element extends outside the viewport.",
        suggestion: "Check responsive widths, horizontal scrolling, and RTL positioning."
      });
    }
    if (findings.length >= 30) break;
  }
  return findings;
}
"""


def scan_rendered_any(
    target: str,
    artifact_dir: str = "faseeh-artifacts",
    viewport_mode: str = "both",
    include_static: bool = True,
) -> Union[ScanResult, ProjectResult]:
    if sync_playwright is None:
        raise ValueError(
            "rendered mode requires Playwright. Install with: "
            "python3 -m pip install -e '.[render]' && python3 -m playwright install chromium"
        )
    path = Path(target)
    targets = [target]
    project_mode = False
    if not target.startswith(("http://", "https://")) and path.is_dir():
        targets = [str(file) for file in _html_files(path)]
        project_mode = True

    artifact_root = Path(artifact_dir)
    artifact_root.mkdir(parents=True, exist_ok=True)
    results: list[ScanResult] = []
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch()
        try:
            for item in targets:
                results.append(
                    _scan_rendered_target(
                        browser=browser,
                        target=item,
                        artifact_root=artifact_root,
                        viewport_names=_viewport_names(viewport_mode),
                        include_static=include_static,
                    )
                )
        finally:
            browser.close()

    if not project_mode:
        return results[0]
    summary = _empty_summary()
    for result in results:
        for severity, count in result.summary.items():
            summary[severity] += count
    return ProjectResult(target=target, status=_status(summary), summary=summary, results=results)


def _scan_rendered_target(
    browser: Any,
    target: str,
    artifact_root: Path,
    viewport_names: list[str],
    include_static: bool,
) -> ScanResult:
    static_findings = scan_target(target).findings if include_static else []
    findings = list(static_findings)
    page_url = _target_url(target)
    for viewport_name in viewport_names:
        context = browser.new_context(viewport=VIEWPORTS[viewport_name], device_scale_factor=1)
        page = context.new_page()
        screenshot_path = artifact_root / f"{_slug(target)}-{viewport_name}.png"
        try:
            page.goto(page_url, wait_until="networkidle", timeout=10000)
        except PlaywrightTimeoutError:
            page.goto(page_url, wait_until="load", timeout=10000)
        rendered = page.evaluate(RENDER_SCRIPT)
        if rendered:
            page.screenshot(path=str(screenshot_path), full_page=True)
        context.close()
        findings.extend(_rendered_findings(rendered, viewport_name, screenshot_path))
    findings = _dedupe(findings)
    summary = _empty_summary()
    for finding in findings:
        summary[finding.severity] += 1
    return ScanResult(target=target, status=_status(summary), summary=summary, findings=findings)


def _rendered_findings(
    rows: list[dict[str, str]],
    viewport_name: str,
    screenshot_path: Path,
) -> Iterable[Finding]:
    for row in rows:
        suggestion = row["suggestion"]
        if screenshot_path.exists():
            suggestion = f"{suggestion} Screenshot: {screenshot_path}"
        yield Finding(
            severity=row["severity"],
            category=row["category"],
            location=f"rendered:{viewport_name}:{row['selector']}",
            excerpt=_excerpt(row.get("text", "")),
            message=row["message"],
            suggestion=suggestion,
        )


def _target_url(target: str) -> str:
    if target.startswith(("http://", "https://")):
        return target
    return Path(target).resolve().as_uri()


def _viewport_names(mode: str) -> list[str]:
    if mode == "both":
        return ["desktop", "mobile"]
    if mode in VIEWPORTS:
        return [mode]
    raise ValueError(f"unsupported viewport mode: {mode}")


def _html_files(path: Path) -> Iterable[Path]:
    for item in sorted(path.rglob("*")):
        if any(part in SKIP_DIRS for part in item.parts):
            continue
        if item.is_file() and item.suffix.lower() in HTML_EXTENSIONS:
            yield item


def _dedupe(findings: list[Finding]) -> list[Finding]:
    seen = set()
    unique = []
    for finding in findings:
        key = (finding.category, finding.location, finding.excerpt)
        if key in seen:
            continue
        seen.add(key)
        unique.append(finding)
    return sorted(unique, key=lambda item: (-_severity_rank(item.severity), item.location))


def _empty_summary() -> dict[str, int]:
    return {"high": 0, "medium": 0, "low": 0}


def _status(summary: dict[str, int]) -> str:
    if summary["high"]:
        return "block"
    if summary["medium"] or summary["low"]:
        return "review"
    return "pass"


def _severity_rank(value: str) -> int:
    return {"high": 3, "medium": 2, "low": 1}.get(value, 0)


def _slug(value: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9._-]+", "-", value.strip()).strip("-")
    return clean[-90:] or "page"


def _excerpt(value: str, limit: int = 90) -> str:
    clean = " ".join(str(value).split())
    if len(clean) <= limit:
        return clean
    return clean[: limit - 1] + "..."
