from __future__ import annotations

import csv
import io
import json
from typing import Union

from .models import Finding, ProjectResult, ScanResult


Report = Union[ScanResult, ProjectResult]


def render(result: Report, output_format: str) -> str:
    if output_format == "json":
        return json.dumps(result.as_dict(), ensure_ascii=False, indent=2)
    if output_format == "csv":
        return render_csv(result)
    if output_format == "text":
        return render_text(result)
    raise ValueError(f"unsupported format: {output_format}")


def render_text(result: Report) -> str:
    total_findings = _finding_count(result)
    lines = [
        f"FASEEH {result.status.upper()}: {total_findings} finding(s)",
        f"Target: {result.target}",
        f"Summary: high={result.summary['high']} medium={result.summary['medium']} low={result.summary['low']}",
    ]
    if isinstance(result, ProjectResult):
        lines.append(f"Files scanned: {len(result.results)}")
    if total_findings == 0:
        lines.append("")
        lines.append("No Arabic/RTL release issues found by the current rules.")
        return "\n".join(lines)
    for target, finding in _finding_rows(result):
        lines.extend(
            [
                "",
                f"{finding.severity.upper()}  {finding.category}  {target}:{finding.location}",
                finding.message,
                f"Excerpt: {finding.excerpt}",
                f"Review: {finding.suggestion}",
            ]
        )
    return "\n".join(lines)


def render_csv(result: Report) -> str:
    output = io.StringIO()
    fieldnames = ["target", "severity", "category", "location", "excerpt", "message", "suggestion"]
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    for target, finding in _finding_rows(result):
        row = {"target": target}
        row.update(finding.as_dict())
        writer.writerow(row)
    return output.getvalue().strip()


def _finding_count(result: Report) -> int:
    if isinstance(result, ProjectResult):
        return len(result.findings)
    return len(result.findings)


def _finding_rows(result: Report) -> list[tuple[str, Finding]]:
    if isinstance(result, ProjectResult):
        return result.findings
    return [(result.target, finding) for finding in result.findings]
