#!/usr/bin/env python3
"""Check a judgment file against rubric version 1 (evaluation/judge-rubric.md).

Usage:
    python evaluation/validate_judgment.py JUDGMENT [--answers DIR] [--format text|json]

The script checks:
    - the fields rubric_version ("1"), judge_model, status, criteria, and answers
    - a score from 1 to 5 for each criterion of the case, and no score for another criterion
    - evidence (criterion, line, exact quotation, reason) for each score lower than 5
    - the caps: invented-first-screen, unanswered, headings-only
    - the field total, if it is present
    - with --answers DIR: each quotation is in DIR/answer-<label>.md. A line number that is more
      than 3 lines from the quotation is a warning.

An incomplete judgment ("status": "incomplete") is never a score: the script reports it and exits with 1.

Exit codes:
    0  The judgment is complete and valid. It can be used as a score.
    1  The judgment has errors, or it is incomplete.
    2  The command or a file is not correct.

Only the Python standard library is necessary.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

CORE = ["clarity", "concreteness", "tone", "structure", "usability"]
OPTIONAL = ["diagram", "focus"]
PLACE_LISTS = ["invented", "wrong_reference", "unlabeled_inference"]
CAPS = {
    "invented-first-screen": {"concreteness": 3, "usability": 3},
    "unanswered": {"usability": 2},
    "headings-only": {name: 1 for name in CORE + OPTIONAL},
}
LINE_TOLERANCE = 3


class UsageError(Exception):
    """A file or the command cannot be used."""


def flat(text: str) -> str:
    return " ".join(re.sub(r"[*_`]", "", text).split())


def find_line(lines: list[str], quote: str) -> int | None:
    """The first line where the quotation starts. A quotation can continue on the next lines."""
    target = flat(quote)
    if not target:
        return None
    for index in range(len(lines)):
        window = flat(" ".join(lines[index : index + 6]))
        if window.startswith(target) or target in flat(lines[index]):
            return index + 1
    whole = flat(" ".join(lines))
    if target in whole:
        position = whole.index(target)
        consumed = 0
        for index, line in enumerate(lines):
            consumed += len(flat(line)) + 1
            if consumed > position:
                return index + 1
    return None


def is_score(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 5


def check(data: dict, answers_dir: Path | None) -> tuple[list[str], list[str], list[str]]:
    """Return errors, warnings, and a summary line for each answer."""
    errors: list[str] = []
    warnings: list[str] = []
    summary: list[str] = []
    if data.get("rubric_version") != "1":
        errors.append(f"rubric_version is {data.get('rubric_version')!r}, not \"1\"")
    if not isinstance(data.get("judge_model"), str) or not data.get("judge_model"):
        errors.append("judge_model is missing")
    status = data.get("status")
    if status == "incomplete":
        reason = data.get("incomplete_reason") or "no reason given"
        errors.append(f"the judgment is incomplete ({reason}). It is not a score. Run the judge again.")
        return errors, warnings, summary
    if status != "complete":
        errors.append(f"status is {status!r}, not \"complete\" or \"incomplete\"")
    criteria = data.get("criteria")
    if not isinstance(criteria, list) or not criteria:
        errors.append("criteria is missing")
        return errors, warnings, summary
    unknown = [name for name in criteria if name not in CORE + OPTIONAL]
    if unknown:
        errors.append(f"unknown criteria: {', '.join(map(str, unknown))}")
    for name in CORE:
        if name not in criteria:
            errors.append(f"the core criterion {name} is not in criteria")
    answers = data.get("answers")
    if not isinstance(answers, dict) or not answers:
        errors.append("answers is missing")
        return errors, warnings, summary
    preferred = data.get("preferred")
    if preferred is not None and preferred not in list(answers) + ["tie"]:
        errors.append(f"preferred is {preferred!r}, not a label of an answer or \"tie\"")

    for label, answer in sorted(answers.items()):
        where = f"answer {label}"
        if not re.fullmatch(r"[A-Z]", str(label)):
            errors.append(f"{where}: the label is not one uppercase letter")
        if not isinstance(answer, dict):
            errors.append(f"{where}: not an object")
            continue
        lines: list[str] | None = None
        if answers_dir is not None:
            path = answers_dir / f"answer-{label}.md"
            if not path.is_file():
                errors.append(f"{where}: {path} not found")
            else:
                lines = path.read_text(encoding="utf-8").splitlines()

        def place(item, context: str) -> None:
            if not isinstance(item, dict):
                errors.append(f"{where}: {context}: not an object")
                return
            line, quote = item.get("line"), item.get("quote")
            if not (isinstance(line, int) and not isinstance(line, bool) and line >= 1):
                errors.append(f"{where}: {context}: no line number")
            if not isinstance(quote, str) or not quote.strip():
                errors.append(f"{where}: {context}: no quotation")
                return
            if lines is None:
                return
            found = find_line(lines, quote)
            if found is None:
                errors.append(f"{where}: {context}: the quotation is not in the answer: {quote[:60]!r}")
            elif isinstance(line, int) and abs(found - line) > LINE_TOLERANCE:
                warnings.append(f"{where}: {context}: line {line}, but the quotation is on line {found}")

        scores = answer.get("scores")
        if not isinstance(scores, dict):
            errors.append(f"{where}: scores is missing")
            continue
        for name in criteria:
            if name not in scores:
                errors.append(f"{where}: no score for {name}")
            elif not is_score(scores[name]):
                errors.append(f"{where}: the score for {name} is {scores[name]!r}, not an integer from 1 to 5")
        for name in scores:
            if name not in criteria:
                errors.append(f"{where}: score for {name}, which is not a criterion of the case")
        evidence = answer.get("evidence")
        if not isinstance(evidence, list):
            errors.append(f"{where}: evidence is missing")
            evidence = []
        covered = set()
        for index, item in enumerate(evidence, 1):
            place(item, f"evidence {index}")
            if isinstance(item, dict):
                if item.get("criterion") not in criteria:
                    errors.append(f"{where}: evidence {index}: criterion {item.get('criterion')!r} is not a criterion of the case")
                if not isinstance(item.get("reason"), str) or not item.get("reason", "").strip():
                    errors.append(f"{where}: evidence {index}: no reason")
                covered.add(item.get("criterion"))
        for name in criteria:
            if is_score(scores.get(name)) and scores[name] < 5 and name not in covered:
                errors.append(f"{where}: {name} is {scores[name]}, but no evidence names a line and a quotation")
        for key in PLACE_LISTS:
            items = answer.get(key, [])
            if not isinstance(items, list):
                errors.append(f"{where}: {key} is not a list")
                continue
            for index, item in enumerate(items, 1):
                place(item, f"{key} {index}")
        unanswered = answer.get("unanswered", [])
        caps = []
        if any(isinstance(item, dict) and item.get("first_screen") for item in answer.get("invented", []) or []):
            caps.append("invented-first-screen")
        if isinstance(unanswered, list) and unanswered:
            caps.append("unanswered")
        if answer.get("headings_only") is True:
            caps.append("headings-only")
        for cap in caps:
            for name, highest in CAPS[cap].items():
                value = scores.get(name)
                if name in criteria and is_score(value) and value > highest:
                    errors.append(f"{where}: cap {cap}: {name} is {value}, the highest permitted score is {highest}")
        total = sum(scores[name] for name in criteria if is_score(scores.get(name)))
        if "total" in answer and answer["total"] != total:
            errors.append(f"{where}: total is {answer['total']!r}, but the sum of the scores is {total}")
        summary.append(f"{label}: {total} of {5 * len(criteria)}" + (f" (caps: {', '.join(caps)})" if caps else ""))
    return errors, warnings, summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check a judgment file against rubric version 1.",
        epilog="Exit codes: 0 = complete and valid, 1 = errors or incomplete, 2 = incorrect command or file.",
    )
    parser.add_argument("judgment", type=Path)
    parser.add_argument("--answers", type=Path, metavar="DIR", help="folder with answer-A.md, answer-B.md, ...")
    parser.add_argument("--format", choices=["text", "json"], default="text")
    args = parser.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    try:
        if args.answers is not None and not args.answers.is_dir():
            raise UsageError(f"folder not found: {args.answers}")
        try:
            data = json.loads(args.judgment.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise UsageError(f"cannot read {args.judgment}: {exc}") from exc
        if not isinstance(data, dict):
            raise UsageError(f"{args.judgment}: not a JSON object")
    except UsageError as exc:
        print(f"validate_judgment.py: {exc}", file=sys.stderr)
        return 2
    errors, warnings, summary = check(data, args.answers)
    if args.format == "json":
        print(json.dumps({"valid": not errors, "errors": errors, "warnings": warnings, "totals": summary}, indent=2))
    else:
        for message in errors:
            print(f"E {message}")
        for message in warnings:
            print(f"W {message}")
        for line in summary:
            print(line)
        print(f"{len(errors)} error(s), {len(warnings)} warning(s).")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
