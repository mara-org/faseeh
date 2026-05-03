from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional

from .reporters import render
from .rendered import scan_rendered_any
from .scanner import scan_any


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.rendered:
            result = scan_rendered_any(
                target=args.target,
                artifact_dir=args.artifacts,
                viewport_mode=args.viewport,
                include_static=not args.no_static,
            )
        else:
            result = scan_any(args.target)
        output = render(result, args.format)
        if args.output:
            Path(args.output).write_text(output + "\n", encoding="utf-8")
        else:
            print(output)
        if args.fail_on and _blocked(result.summary, args.fail_on):
            return 2
        return 0 if result.status == "pass" else 1
    except ValueError as exc:
        print(f"faseeh: {exc}", file=sys.stderr)
        return 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="faseeh",
        description="Arabic and RTL release QA for web interfaces.",
    )
    parser.add_argument("target", help="HTML file path, directory, or local URL to scan")
    parser.add_argument("--format", choices=["text", "json", "csv"], default="text")
    parser.add_argument("--output", default="", help="Write report to file")
    parser.add_argument("--fail-on", choices=["low", "medium", "high"], default="")
    parser.add_argument("--rendered", action="store_true", help="Render pages in Chromium and capture visual findings")
    parser.add_argument("--artifacts", default="faseeh-artifacts", help="Directory for rendered screenshots")
    parser.add_argument("--viewport", choices=["desktop", "mobile", "both"], default="both")
    parser.add_argument("--no-static", action="store_true", help="Rendered mode only: skip static HTML checks")
    parser.add_argument("--version", action="version", version="faseeh 0.1.0")
    return parser


def _blocked(summary: dict[str, int], fail_on: str) -> bool:
    if fail_on == "low":
        return bool(summary["low"] or summary["medium"] or summary["high"])
    if fail_on == "medium":
        return bool(summary["medium"] or summary["high"])
    if fail_on == "high":
        return bool(summary["high"])
    return False


if __name__ == "__main__":
    raise SystemExit(main())
