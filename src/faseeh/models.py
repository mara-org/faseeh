from __future__ import annotations

from dataclasses import dataclass


SEVERITY_ORDER = {"low": 1, "medium": 2, "high": 3}


@dataclass(frozen=True)
class Finding:
    severity: str
    category: str
    location: str
    excerpt: str
    message: str
    suggestion: str

    def as_dict(self) -> dict[str, str]:
        return {
            "severity": self.severity,
            "category": self.category,
            "location": self.location,
            "excerpt": self.excerpt,
            "message": self.message,
            "suggestion": self.suggestion,
        }


@dataclass(frozen=True)
class ScanResult:
    target: str
    status: str
    summary: dict[str, int]
    findings: list[Finding]

    def as_dict(self) -> dict:
        return {
            "target": self.target,
            "status": self.status,
            "summary": self.summary,
            "findings": [finding.as_dict() for finding in self.findings],
        }


@dataclass(frozen=True)
class ProjectResult:
    target: str
    status: str
    summary: dict[str, int]
    results: list[ScanResult]

    @property
    def findings(self) -> list[tuple[str, Finding]]:
        rows: list[tuple[str, Finding]] = []
        for result in self.results:
            rows.extend((result.target, finding) for finding in result.findings)
        return rows

    def as_dict(self) -> dict:
        return {
            "target": self.target,
            "status": self.status,
            "summary": self.summary,
            "results": [result.as_dict() for result in self.results],
        }
