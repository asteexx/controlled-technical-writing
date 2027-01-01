"""The findings of the linter: the formats of the output, and the baseline of known findings."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from ctw.console import UsageError

SEVERITY_LETTER = {"error": "E", "warning": "W"}
BASELINE_VERSION = 1


@dataclass
class Finding:
    file: str
    line: int
    column: int
    severity: str
    rule: str
    message: str
    match: str = ""
    suggestion: str = ""
    start: int = field(default=-1, repr=False)
    end: int = field(default=-1, repr=False)
    context: str = field(default="", repr=False)  # The text of the line, for the baseline
    word_list: bool = field(default=False, repr=False)  # A match of a word list. A longer match can cover it.

    def as_dict(self) -> dict:
        return {
            "file": self.file,
            "line": self.line,
            "column": self.column,
            "severity": self.severity,
            "rule": self.rule,
            "message": self.message,
            "match": self.match,
            "suggestion": self.suggestion,
        }


def format_text(findings: list[Finding]) -> str:
    lines = []
    for f in findings:
        line = f"{f.file}:{f.line}:{f.column}: {SEVERITY_LETTER[f.severity]} {f.rule} {f.message}"
        if f.match:
            line += f" | \"{f.match}\""
        if f.suggestion:
            line += f" -> {f.suggestion}"
        lines.append(line)
    return "\n".join(lines)


def github_escape(text: str, property_value: bool = False) -> str:
    text = text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    if property_value:
        text = text.replace(":", "%3A").replace(",", "%2C")
    return text


def format_github(findings: list[Finding]) -> str:
    """Workflow commands of GitHub Actions. GitHub shows each finding on its line in the pull request."""
    lines = []
    for f in findings:
        message = f.message
        if f.match:
            message += f" | \"{f.match}\""
        if f.suggestion:
            message += f" -> {f.suggestion}"
        properties = ",".join(
            [
                f"file={github_escape(f.file, True)}",
                f"line={f.line}",
                f"col={f.column}",
                f"title={github_escape(f.rule, True)}",
            ]
        )
        lines.append(f"::{f.severity} {properties}::{github_escape(message)}")
    return "\n".join(lines)


def baseline_key(finding: Finding) -> tuple[str, str, str, str]:
    return (finding.file, finding.rule, finding.match, finding.context)


def read_baseline(path: Path) -> dict[tuple[str, str, str, str], int]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise UsageError(f"cannot read baseline {path}: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("findings"), list):
        raise UsageError(f"baseline {path} must be a JSON object with a list \"findings\"")
    counts: dict[tuple[str, str, str, str], int] = {}
    for entry in data["findings"]:
        if not isinstance(entry, dict) or not {"file", "rule", "match"} <= set(entry):
            raise UsageError(f"baseline {path}: each finding needs \"file\", \"rule\", and \"match\"")
        key = (str(entry["file"]), str(entry["rule"]), str(entry["match"]), str(entry.get("context", "")))
        counts[key] = counts.get(key, 0) + 1
    return counts


def apply_baseline(findings: list[Finding], counts: dict[tuple[str, str, str, str], int]) -> tuple[list[Finding], int]:
    """Hide the findings of the baseline.

    A finding matches by file, rule ID, matched text, and the text of its line. The line number is not part of
    the match, so a finding stays hidden when lines move. If the same finding occurs more often than in the
    baseline, the linter shows the additional findings.
    """
    remaining = dict(counts)
    kept = []
    hidden = 0
    for finding in findings:
        key = baseline_key(finding)
        if remaining.get(key, 0) > 0:
            remaining[key] -= 1
            hidden += 1
        else:
            kept.append(finding)
    return kept, hidden


def write_baseline(path: Path, findings: list[Finding]) -> None:
    data = {
        "schema_version": BASELINE_VERSION,
        "findings": [
            {"file": f.file, "rule": f.rule, "match": f.match, "context": f.context, "severity": f.severity}
            for f in sorted(findings, key=lambda f: (f.file, f.line, f.column, f.rule))
        ],
    }
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
