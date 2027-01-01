#!/usr/bin/env python3
"""Find internal inconsistencies in one or more related documents.

Usage:
    python scripts/check_consistency.py FILE [FILE ...] [--language auto|en|es|de] [--format text|json]

Checks:
    CON-01  A lead-in sentence states a count ("Five clusters have no owner:", "for three rows:"),
            and the list or the table after it has a different number of items or rows.
    CON-02  The same label has different numbers in different places, for example
            "Storage - Archive 12" in one file and "Storage - Archive 13" in another.

The files can be in English, in Spanish ("Cinco clústeres no tienen propietario:"), or in German ("Fünf Cluster haben kein
Team:").

All findings are warnings. The writer examines each finding and reports a real inconsistency to the
author. Do not correct a number of the source without a source for the correct number.

Exit codes: 0 = the check ran, 2 = incorrect command, file, or configuration.
Only the Python standard library is necessary.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ctw.config import find_config, load_config  # noqa: E402
from ctw.console import UsageError, use_utf8_output  # noqa: E402
from ctw.languages import ALL, LANGUAGES, by_code, document_language  # noqa: E402
from ctw.markdown import TABLE_SEPARATOR_RE, Document, parse_blocks  # noqa: E402

# The text after a number that shows that it is not the value of a label: "Archive 120 users".
AFTER_LABEL = "|".join(language.counts.after_label for language in ALL)
LABEL_RE = re.compile(
    r"(?P<label>`[^`\n]{3,80}`|(?:[A-Z][\w&/\\-]*(?:\s+(?:-\s+)?[A-Z0-9][\w&/\\-]*){1,4}))"
    rf"\s+(?P<number>\d{{1,3}}(?:,\d{{3}})*)(?![\d,:%/-]|\.\d|\s*(?:%|/|[KMGT]B\b|{AFTER_LABEL}))"
)
SECTION_RE = re.compile(rf"(?:§+\s*|\b(?:{'|'.join(language.counts.section_words for language in ALL)})\s+)\d+(?:[.–-]\d+)*")


@dataclass
class Finding:
    file: str
    line: int
    check: str
    message: str
    match: str

    def as_dict(self) -> dict:
        return self.__dict__.copy()


def next_structure(blocks, index):
    """The list or table directly after block INDEX: (kind, first block)."""
    if index + 1 >= len(blocks):
        return None
    following = blocks[index + 1]
    if following.kind == "table":
        return ("table", following)
    if following.kind == "item":
        return ("list", following)
    return None


def table_rows(doc: Document, block) -> int:
    lines = doc.text[block.start : block.end].split("\n")
    body = [line for line in lines if line.strip() and not (TABLE_SEPARATOR_RE.match(line) and "-" in line)]
    has_separator = any(TABLE_SEPARATOR_RE.match(line) and "-" in line for line in lines)
    return len(body) - (1 if has_separator else 0)


def list_items(blocks, first) -> int:
    items = [b for b in blocks if b.kind == "item" and b.group == first.group]
    top = min(item.indent for item in items)
    return sum(1 for item in items if item.indent == top)


def check_counts(name: str, doc: Document, language: str = "en") -> list[Finding]:
    findings = []
    words = by_code(language).counts
    blocks = parse_blocks(doc)
    for index, block in enumerate(blocks):
        if block.kind not in ("paragraph", "item"):
            continue
        text = doc.text[block.content_start : block.end].strip()
        structure = next_structure(blocks, index)
        if structure is None:
            continue
        kind, target = structure
        if kind == "list" and block.kind == "item":
            continue  # A sub-list of an item.
        sentences = re.split(r"(?<=[.!?])\s+", text)
        lead = sentences[-1]
        if not (lead.rstrip("*_ ").endswith(":") or (kind == "table" and words.table_words.search(lead))):
            continue
        actual = table_rows(doc, target) if kind == "table" else list_items(blocks, target)
        counts = []
        clean = SECTION_RE.sub(" ", re.sub(r"`[^`]*`", "X", lead))
        for match in words.count_re.finditer(clean):
            noun = match.group(2).lower()
            if noun in words.not_items:
                continue
            # "Of the 20 reports", "among the 16 metrics": the count names another set, not the items.
            if words.reference_before.search(clean[: match.start()]):
                continue
            counts.append((words.number_words.get(match.group(1).lower()) or int(match.group(1)), match.group(0)))
        if counts and all(value != actual for value, _ in counts):
            value, phrase = counts[0]
            findings.append(
                Finding(name, doc.line_of(block.start), "CON-01",
                        f"The lead-in says {value}, but the {kind} after it has {actual} "
                        f"{'rows' if kind == 'table' else 'items'}", phrase)
            )
    return findings


def check_values(files: list[tuple[str, Document]], same_file: bool = False) -> list[Finding]:
    seen: dict[str, dict[str, list[tuple[str, int, str]]]] = defaultdict(lambda: defaultdict(list))
    for name, doc in files:
        text = doc.base
        for match in LABEL_RE.finditer(text):
            label = " ".join(match.group("label").strip("`").split())
            if any(language.counts.skip_label.match(label) for language in ALL) or len(label) < 4 or re.fullmatch(r"[\d\W]+", label):
                continue
            number = match.group("number").replace(",", "")
            seen[label.lower()][number].append((name, doc.line_of(match.start()), match.group(0)))
    findings = []
    for label, values in seen.items():
        if len(values) < 2:
            continue
        # In one file, the same label often names different things (a folder of two systems).
        # By default, report only labels whose values differ between files.
        files_of = {number: {w[0] for w in where} for number, where in values.items()}
        if not same_file and all(a == b for a in files_of.values() for b in files_of.values()):
            continue
        places = "; ".join(
            f"{number} ({Path(where[0][0]).name}:{where[0][1]})" for number, where in sorted(values.items())
        )
        first = min((w for ws in values.values() for w in ws), key=lambda w: (w[0], w[1]))
        findings.append(
            Finding(first[0], first[1], "CON-02", f"The label has different numbers: {places}", first[2])
        )
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Find counts and repeated values that do not agree.")
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--format", choices=["text", "json"], default="text")
    parser.add_argument("--language", choices=["auto", *LANGUAGES], default="auto",
                        help="language of the files (default: the marker, the configuration, or the words of each file)")
    parser.add_argument("--same-file", action="store_true",
                        help="CON-02: also report a label with different numbers inside one file (more noise)")
    args = parser.parse_args(argv)
    use_utf8_output()
    files = []
    language_of = {}
    for path in args.files:
        if not path.is_file():
            print(f"check_consistency.py: file not found: {path}", file=sys.stderr)
            return 2
        text = path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
        files.append((str(path), Document(text)))
        try:
            configured = load_config(find_config(path.resolve()))["language"]
        except UsageError as exc:
            print(f"check_consistency.py: {exc}", file=sys.stderr)
            return 2
        language_of[str(path)] = document_language(text, None if args.language == "auto" else args.language, configured)
    findings = [f for name, doc in files for f in check_counts(name, doc, language_of[name])] + check_values(files, args.same_file)
    findings.sort(key=lambda f: (f.file, f.line, f.check))
    if args.format == "json":
        checks: dict[str, int] = {}
        for f in findings:
            checks[f.check] = checks.get(f.check, 0) + 1
        print(json.dumps({"checks": checks, "findings": [f.as_dict() for f in findings]}, ensure_ascii=False, indent=2))
    else:
        for f in findings:
            print(f"{f.file}:{f.line}: W {f.check} {f.message} | \"{f.match}\"")
        print(f"{len(findings)} finding(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
