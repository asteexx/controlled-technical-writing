#!/usr/bin/env python3
"""Run all checks of a document with one command, and print a short report (workflow steps 9 and 10).

Usage:
    python scripts/check.py DOCUMENT [DOCUMENT ...] [--source SOURCE ...] [--ledger LEDGER]
                            [--max-growth PERCENT] [--profile standard|strict] [--mode standard|specification]
                            [--language auto|en|es|de] [--goal-node ID] [--format text|json]

For each document, the script runs:
    lint_text.py           always
    check_consistency.py   always
    check_facts.py         with --source (and --ledger and --max-growth, if given)
    check_graph.py         if the document has a diagram with the line "%% dependencies" and --goal-node is given

--source, --ledger, and --max-growth apply to each document of the command. For documents with different
sources, run one command for each document. You can put the commands in one shell call.

The report gives each error with its line. It groups the warnings: one line for each rule and text,
with all its lines. A finding in a source or in the ledger has the name of the file before the line: "notes.md:5".
For the ledger, the number is the number of the record. The last line names the checks that ran and the checks that did not run.

Exit codes: 0 = no errors, 1 = errors, 2 = incorrect command or file.
Only the Python standard library is necessary.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_consistency  # noqa: E402
import check_facts  # noqa: E402
import check_graph  # noqa: E402
import lint_text  # noqa: E402
from ctw.console import UsageError, use_utf8_output  # noqa: E402
from ctw.languages import LANGUAGE_NAMES, LANGUAGES  # noqa: E402


def run(module, argv: list[str]) -> tuple[int, dict]:
    """Run the main function of a check script with --format json. Return the exit code and the report."""
    output, errors = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
        code = module.main(argv + ["--format", "json"])
    if code == 2:
        raise UsageError(errors.getvalue().strip() or f"{module.__name__}: incorrect command")
    try:
        return code, json.loads(output.getvalue())
    except json.JSONDecodeError as exc:
        raise UsageError(f"{module.__name__}: no JSON output") from exc


def check_document(path: Path, args: argparse.Namespace) -> dict:
    result = {"document": str(path), "errors": [], "warnings": [], "ran": [], "not_ran": [], "length": None}

    def add(source: str, finding: dict, rule_key: str) -> None:
        # The linter shortens the path of the document. Only the fact check has findings in other files.
        item = {
            "check": source,
            "rule": finding.get(rule_key, ""),
            "file": finding["file"] if source == "facts" else str(path),
            "line": finding.get("line", 0),
            "message": finding.get("message", ""),
            "match": finding.get("match", ""),
            "suggestion": finding.get("suggestion", ""),
        }
        (result["errors"] if finding.get("severity") == "error" else result["warnings"]).append(item)

    lint_args = [str(path)] + (["--profile", args.profile] if args.profile else []) + (["--mode", args.mode] if args.mode else [])
    language = ["--language", args.language] if args.language != "auto" else []
    _, report = run(lint_text, lint_args + language)
    result["language"] = next(iter(report["languages"].values()), "en")
    for finding in report["findings"]:
        add("lint", finding, "rule")
    result["ran"].append("lint")
    _, report = run(check_consistency, [str(path), *language])
    for finding in report["findings"]:
        add("consistency", dict(finding, severity="warning"), "check")
    result["ran"].append("consistency")
    if args.source:
        facts_args = ["--source", *args.source, "--output", str(path), *language]
        if args.ledger:
            facts_args += ["--ledger", args.ledger]
        if args.max_growth is not None:
            facts_args += ["--max-growth", str(args.max_growth)]
        _, report = run(check_facts, facts_args)
        for finding in report["findings"]:
            add("facts", finding, "check")
        result["length"] = report.get("length")
        result["ran"].append("facts" + (" with ledger" if args.ledger else " without ledger"))
        if not report["same_language"]:
            result["not_ran"].append("sentences and length (the sources have another language)")
    else:
        result["not_ran"].append("facts (no --source)")
    text = path.read_text(encoding="utf-8", errors="replace")
    if "%% dependencies" in text:
        if args.goal_node:
            _, report = run(check_graph, ["--document", str(path), "--goal-node", args.goal_node])
            for finding in report["findings"]:
                add("graph", finding, "check")
            result["ran"].append("graph")
        else:
            result["not_ran"].append("graph (give --goal-node)")
    return result


def grouped(warnings: list[dict]) -> list[dict]:
    groups: dict[tuple, list[int]] = defaultdict(list)
    for item in warnings:
        key = (item["check"], item["rule"], item["file"], item["message"], item["match"].lower(), item["suggestion"])
        groups[key].append(item["line"])
    return [
        {"check": c, "rule": r, "file": f, "message": m, "match": t, "suggestion": s, "lines": sorted(set(lines))}
        for (c, r, f, m, t, s), lines in groups.items()
    ]


def file_labels(result: dict) -> dict[str, str]:
    """The text before a line: nothing for the document, and the name of another file. If two files have the same name,
    for example the document and its old version, the text is the path."""
    files = {result["document"], *(item["file"] for item in result["errors"] + result["warnings"])}
    names = Counter(Path(file).name for file in files)
    labels = {file: f"{Path(file).name if names[Path(file).name] == 1 else file}:" for file in files}
    return {**labels, result["document"]: ""}


def places(item: dict, labels: dict[str, str], lines: list[int]) -> str:
    """The lines of the document: "3, 4". The lines of another file: "notes.md:3, notes.md:4"."""
    return ", ".join(f"{labels[item['file']]}{line}" for line in lines)


def text_report(results: list[dict]) -> str:
    out = []
    for result in results:
        document, labels = result["document"], file_labels(result)
        out.append(f"== {Path(document).name}")
        for item in sorted(result["errors"], key=lambda i: (i["file"] != document, i["file"], i["line"])):
            place = places(item, labels, [item["line"]])
            out.append(f"  E {place}: {item['rule']} {item['message']} | \"{item['match']}\" -> {item['suggestion']}")
        for item in grouped(result["warnings"]):
            lines = ("lines " if item["file"] == document else "") + places(item, labels, item["lines"])
            out.append(f"  W {item['rule']} {item['message']} | \"{item['match']}\" -> {item['suggestion']} ({lines})")
        if result["length"]:
            length = result["length"]
            out.append(f"  Length: {length.get('source_words')} words in the sources, {length.get('output_words')} in the document.")
        state = f"  {len(result['errors'])} error(s), {len(result['warnings'])} warning(s). Ran: {', '.join(result['ran'])}."
        if result["language"] != "en":
            state += f" Language: {LANGUAGE_NAMES[result['language']]}."
        if result["not_ran"]:
            state += f" Not run: {', '.join(result['not_ran'])}."
        out.append(state)
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run all checks of a document with one command.",
        epilog="Exit codes: 0 = no errors, 1 = errors, 2 = incorrect command or file.",
    )
    parser.add_argument("documents", nargs="+", type=Path)
    parser.add_argument("--source", nargs="+", metavar="SOURCE", help="source texts: run the fact check")
    parser.add_argument("--ledger", help="fact ledger (references/fact-ledger.md)")
    parser.add_argument("--max-growth", type=float, metavar="PERCENT", help="for a rewrite: maximum growth in words")
    parser.add_argument("--profile", choices=["standard", "strict"])
    parser.add_argument("--mode", choices=["standard", "specification"])
    parser.add_argument("--language", choices=["auto", *LANGUAGES], default="auto",
                        help="language of the documents (default: auto)")
    parser.add_argument("--goal-node", metavar="ID", help="node ID of the goal in a diagram of dependencies")
    parser.add_argument("--format", choices=["text", "json"], default="text")
    args = parser.parse_args(argv)
    use_utf8_output()
    try:
        for path in args.documents:
            if not path.is_file():
                raise UsageError(f"file not found: {path}")
        results = [check_document(path, args) for path in args.documents]
    except UsageError as exc:
        print(f"check.py: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        for result in results:
            result["warnings"] = grouped(result["warnings"])
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        print(text_report(results))
    return 1 if any(result["errors"] for result in results) else 0


if __name__ == "__main__":
    sys.exit(main())
