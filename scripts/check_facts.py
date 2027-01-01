#!/usr/bin/env python3
"""Compare the facts of the source texts with the facts of an output document.

Usage:
    python scripts/check_facts.py --source SOURCE [SOURCE ...] --output DOCUMENT
                                  [--ledger FILE] [--config PATH] [--format text|json]
                                  [--tokens-only] [--language auto|en|es|de]

Exit codes:
    0  No errors (warnings are possible).
    1  One or more errors in the fact ledger.
    2  The command, a file, the ledger, or the configuration is not correct.

Checks:
    1. Tokens: numbers with units, versions, dates, times, identifiers, names with two or more
       capital letters, URLs, and code. The script finds them in the sources and in the output.
    2. A token in the output that is not in the sources is a possible invented fact (warning),
       unless a ledger record with the status "calculated", or with the source "user" or
       "general", has the value.
    3. A token in the sources that is not in the output is a possible lost fact (warning),
       unless a ledger record with the status "omitted" has the value.
    4. Sentences: an output sentence whose content words are mostly not in the sources is a
       possible unsupported statement. A source sentence whose content words are mostly not in
       the output is a possible lost statement. Both are warnings. --tokens-only turns this off.
    5. Ledger: a "calculated" record without a basis and an "omitted" record without a reason
       are errors. A "used" record whose values are not in the output is a warning.

The script finds the language of each text (English, Spanish, or German). It reads Spanish and German dates
("12 de noviembre de 2026", "12. November 2026"), units, and numbers ("1.800", "1 800", "99,9 %"). In German, it also
reads the parts of a compound: "API-Schlüssel" has the name "API". If a source and the output have different
languages, the script compares only the tokens. It does not compare the sentences and the length.

The findings are possible problems, not proof. The writer examines each finding.
The ledger format is in references/fact-ledger.md. Only the Python standard library is necessary.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ctw.config import find_config, load_config  # noqa: E402
from ctw.console import UsageError, read_text, use_utf8_output  # noqa: E402
from ctw.facts.compare import Finding, check, length_of, same_language  # noqa: E402
from ctw.facts.ledger import load_ledger  # noqa: E402
from ctw.facts.text import Text  # noqa: E402, F401
from ctw.facts.tokens import extract_tokens  # noqa: E402, F401
from ctw.languages import LANGUAGES, document_language  # noqa: E402
from ctw.languages.german import stem_german  # noqa: E402, F401


def format_text(findings: list[Finding]) -> str:
    lines = []
    for f in findings:
        letter = "E" if f.severity == "error" else "W"
        line = f"{f.file}:{f.line}: {letter} {f.check} {f.message}"
        if f.match:
            line += f" | \"{f.match}\""
        if f.suggestion:
            line += f" -> {f.suggestion}"
        lines.append(line)
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Compare the facts of the sources with the facts of an output document.",
        epilog="Exit codes: 0 = no errors, 1 = errors in the ledger, 2 = incorrect command, file, ledger, or configuration.",
    )
    parser.add_argument("--source", nargs="+", type=Path, required=True, help="source texts: notes, a request, an old document")
    parser.add_argument("--output", type=Path, required=True, help="the document that you wrote")
    parser.add_argument("--ledger", type=Path, help="fact ledger (JSON), see references/fact-ledger.md")
    parser.add_argument("--config", type=Path, help="project configuration (default: nearest .controlled-writing.json)")
    parser.add_argument("--format", choices=["text", "json"], default="text")
    parser.add_argument("--tokens-only", action="store_true", help="do not compare sentences")
    parser.add_argument("--language", choices=["auto", *LANGUAGES], default="auto",
                        help="language of the output (default: the configuration, or the words of the text)")
    parser.add_argument("--max-growth", type=float, metavar="PERCENT",
                        help="rewrite: report when the output has more than PERCENT %% more words than the sources")
    args = parser.parse_args(argv)

    use_utf8_output()

    try:
        if args.config and not args.config.is_file():
            raise UsageError(f"configuration not found: {args.config}")
        config = load_config(args.config or find_config(args.output.resolve()))
        pattern = config.get("identifier_pattern")
        sources = [(str(path), read_text(path)) for path in args.source]
        output = (str(args.output), read_text(args.output))
        records = load_ledger(args.ledger, pattern) if args.ledger else []
        language = document_language(output[1], None if args.language == "auto" else args.language, config["language"])
        comparable = same_language(sources, output, language)
        findings = check(sources, output, records, pattern, sentences=not args.tokens_only, max_growth=args.max_growth,
                         language=language)
        source_words, output_words = length_of(sources, output)
    except UsageError as exc:
        print(f"check_facts.py: {exc}", file=sys.stderr)
        return 2

    errors = sum(1 for f in findings if f.severity == "error")
    warnings = len(findings) - errors
    growth = round(100 * (output_words - source_words) / source_words, 1) if source_words else None
    if not comparable:
        growth = None
    if args.format == "json":
        counts: dict[str, int] = {}
        for finding in findings:
            counts[finding.check] = counts.get(finding.check, 0) + 1
        print(json.dumps({"errors": errors, "warnings": warnings, "checks": counts,
                          "length": {"source_words": source_words, "output_words": output_words, "growth_percent": growth},
                          "same_language": comparable,
                          "findings": [f.as_dict() for f in findings]}, ensure_ascii=False, indent=2))
    else:
        if findings:
            print(format_text(findings))
        if growth is not None:
            print(f"Length: {source_words} words in the sources, {output_words} words in the output ({growth:+g} %).")
        if not comparable:
            print("The sources and the output have different languages. Compared: values only. "
                  "Not compared: sentences and length.")
        print(f"{errors} error(s), {warnings} warning(s).")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
