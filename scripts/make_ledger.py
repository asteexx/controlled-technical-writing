#!/usr/bin/env python3
"""Make a draft fact ledger from the source texts of a rewrite.

Usage:
    python scripts/make_ledger.py --source SOURCE [SOURCE ...] --output LEDGER.json

The script makes one record for each source line that has facts: numbers, dates, versions,
identifiers, names, and code. With --all-lines, it also makes a record for each text line without
such values (narrative facts, for example "Silco gave the names to Marcus."). Each record has the
status "used". Then:

1. Before you write, read each record. Keep "used" for each fact that the document needs.
   Change the status of each other fact to "omitted" and give the reason.
2. Write the document. For each value that you calculate, add a record with the status
   "calculated" and the basis.
3. Run check_facts.py with --ledger. A "used" record whose values are not in the document is a warning.

Do not set the statuses after the writing from the facts that the document cites. Then the ledger
lists only what you kept, and it cannot show a lost fact.

The format is in references/fact-ledger.md. Only the Python standard library is necessary.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ctw.config import find_config, load_config  # noqa: E402
from ctw.console import UsageError, read_text, use_utf8_output  # noqa: E402
from ctw.facts.text import Text  # noqa: E402
from ctw.facts.tokens import extract_tokens  # noqa: E402
from ctw.markdown import fenced_lines  # noqa: E402

KIND_ORDER = ["date", "version", "number", "identifier", "code", "url", "name"]
LEDGER_KIND = {"date": "date", "version": "version", "number": "number", "identifier": "other",
               "code": "other", "url": "other", "name": "name"}


MIN_WORDS_OF_TEXT_LINE = 4


def text_lines(lines: list[str]) -> set[int]:
    """Return the numbers (from 1) of the lines with running text: not headings, code, or table separators."""
    numbers = set()
    code = fenced_lines(lines)
    for number, line in enumerate(lines, start=1):
        stripped = line.strip()
        if number - 1 in code or not stripped or stripped.startswith("#") or set(stripped) <= set("|-: "):
            continue
        if len(re.findall(r"\w+", stripped)) >= MIN_WORDS_OF_TEXT_LINE:
            numbers.add(number)
    return numbers


def draft(sources: list[Path], identifier_pattern: str | None, all_lines: bool = False) -> dict:
    records = []
    without_values = 0
    for path in sources:
        raw = read_text(path)
        text = Text(raw)
        lines = text.raw.split("\n")
        by_line: dict[int, list] = {}
        for token in extract_tokens(text, identifier_pattern):
            if token.hidden:
                continue
            by_line.setdefault(token.line, []).append(token)
        narrative = text_lines(lines) - set(by_line)
        without_values += len(narrative)
        selected = set(by_line) | (narrative if all_lines else set())
        for line in sorted(selected):
            tokens = by_line.get(line, [])
            values = []
            for token in tokens:
                if token.text not in values:
                    values.append(token.text)
            kinds = {t.kind for t in tokens}
            kind = next((k for k in KIND_ORDER if k in kinds), None)
            sentence = " ".join(lines[line - 1].split())
            records.append({
                "id": f"F{len(records) + 1}",
                "text": sentence if len(sentence) <= 300 else sentence[:297] + "...",
                "kind": LEDGER_KIND[kind] if kind else "other",
                "values": values,
                "source": f"{path.name}:{line}",
                "status": "used",
            })
    return {"facts": records, "_lines_without_values": without_values}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Make a draft fact ledger from the source texts.")
    parser.add_argument("--source", nargs="+", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True, help="the ledger file to write (JSON)")
    parser.add_argument("--config", type=Path, help="project configuration (default: nearest .controlled-writing.json)")
    parser.add_argument("--all-lines", action="store_true",
                        help="also make a record for each text line without values (narrative facts)")
    args = parser.parse_args(argv)
    use_utf8_output()
    try:
        config = load_config(args.config or find_config(args.source[0].resolve()))
        ledger = draft(args.source, config.get("identifier_pattern"), args.all_lines)
    except UsageError as exc:
        print(f"make_ledger.py: {exc}", file=sys.stderr)
        return 2
    without_values = ledger.pop("_lines_without_values")
    try:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(ledger, indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        print(f"make_ledger.py: cannot write {args.output}: {exc}", file=sys.stderr)
        return 2
    values = sum(len(r["values"]) for r in ledger["facts"])
    print(f"{len(ledger['facts'])} records with {values} values written to {args.output}.")
    if not args.all_lines and without_values:
        print(f"{without_values} text lines have no values and have no record. "
              "If they hold facts (a narrative source), run again with --all-lines.")
    print("Before you write, decide the status of each record: used, or omitted with a reason.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
