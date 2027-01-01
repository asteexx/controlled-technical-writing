#!/usr/bin/env python3
"""Check English, Spanish, and German documents against the rules of the controlled-technical-writing skill.

Usage:
    python scripts/lint_text.py [PATH ...] [--changed-since REF] [--mode standard|specification]
                                [--profile standard|strict] [--config PATH] [--format text|json|github]
                                [--language auto|en|es|de] [--errors-only] [--mermaid simple|mmdc]
                                [--baseline FILE] [--write-baseline FILE]

PATH is a file or a directory. For a directory, the linter checks all .md, .markdown, .mdx, and .txt
files in it, except files in hidden directories. --changed-since REF checks only the text files that
changed since the merge base of REF and HEAD, with uncommitted and untracked files. Then PATH limits the
files to these paths. The "exclude" key of the configuration removes files from the check.

--write-baseline FILE writes the current findings. --baseline FILE hides these findings in later runs.
A finding matches by file, rule ID, matched text, and the text of its line, not by line number.

Exit codes:
    0  No errors (warnings are possible).
    1  One or more errors.
    2  The command, a file, or the configuration is not correct.

The linter reads Markdown and plain text. It does not check fenced code, inline code,
URLs, HTML comments, front matter, and text between <!-- ctw-ignore-start --> and
<!-- ctw-ignore-end -->. Word lists do not apply to text in double quotation marks or
in bold, because such text is quoted text or a UI label. VOC-12 does not report a pronoun ("he", "her")
that refers to a named person: a name comes before it in the same line, in the 300 characters before it, or
in the heading of the section, and no role ("the user") comes before it. A code fence or a ctw-ignore-start marker
that is not closed is an error (GEN-02), because the linter does not check the text after it. An HTML
comment that is not closed is a warning: a Markdown viewer does not show the text after it. A marker
in inline code is not a marker.

Fenced blocks with the language "mermaid" get a diagram check (AID-08): the diagram type, brackets,
labels that must be in quotation marks, "subgraph" and "end", not more than 15 nodes in a flowchart, not more
than 1.2 links for each node (from 8 links), not more than 4 words in an edge label, and not more than 4 boxes
in a chain of a flowchart LR or RL. A reference such as
"(F189)" in an edge label or a box label gives a warning: the reader does not know what it is.
With --mermaid mmdc, the Mermaid CLI (mmdc) also parses each block.

A file can set its mode with the comment <!-- ctw-mode: specification -->.
The linter finds the language of each file (English, Spanish, or German) from its function words. A file can set it
with the comment <!-- ctw-language: es -->, and a project with the key "language". The word lists are in lexicons/es/
and lexicons/de/, and the word forms are in scripts/languages.py. The rules ESP-01 to ESP-03 are for Spanish only, and
the rules DEU-01 to DEU-03 are for German only.
Project settings: .controlled-writing.json in the directory of the file or in a parent directory.
Only the Python standard library is necessary.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ctw.config import CONFIG_NAME, DEFAULT_CONFIG, PROFILES, find_config, load_config  # noqa: E402, F401
from ctw.console import UsageError, use_utf8_output  # noqa: E402
from ctw.files import changed_files, display_path, exclude_rules, expand, inside, is_excluded  # noqa: E402
from ctw.languages import LANGUAGE_NAMES, LANGUAGES, by_code  # noqa: E402
from ctw.languages.english import LIMITS as PROFILE_LIMITS  # noqa: E402, F401
from ctw.languages.spanish import LIMITS as PROFILE_LIMITS_ES  # noqa: E402, F401
from ctw.lint.diagrams import (  # noqa: E402, F401
    MAX_BOXES_IN_ROW,
    MAX_DIAGRAM_NODES,
    MAX_EDGE_LABEL_WORDS,
    MAX_LINKS_PER_NODE,
    MAX_SEQUENCE_PARTICIPANTS,
)
from ctw.lint.engine import Linter  # noqa: E402
from ctw.lint.lexicon import Lexicon  # noqa: E402
from ctw.lint.page import LintOptions  # noqa: E402
from ctw.lint.report import (  # noqa: E402, F401
    Finding,
    apply_baseline,
    format_github,
    format_text,
    github_escape,
    read_baseline,
    write_baseline,
)
from ctw.markdown import Document  # noqa: E402, F401
from ctw.mermaid import count_links, link_pairs, longest_chain, sequence_participants  # noqa: E402, F401


def limits(profile: str, language: str) -> tuple[int, int]:
    return by_code(language).lint.limits[profile]


@dataclass
class LintRun:
    """The result of one command."""

    findings: list[Finding] = field(default_factory=list)
    languages: dict[str, str] = field(default_factory=dict)  # The language of each file that was checked
    checked: int = 0
    excluded: int = 0  # Files that the configuration excludes
    hidden: int = 0  # Findings that the baseline hides


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Check English, Spanish, and German documents against the controlled-technical-writing rules.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Exit codes: 0 = no errors, 1 = errors, 2 = incorrect command, file, or configuration.",
    )
    parser.add_argument("files", nargs="*", type=Path, help="Markdown or text files, or directories")
    parser.add_argument("--mode", choices=["standard", "specification"], help="default: standard")
    parser.add_argument(
        "--profile",
        choices=sorted(PROFILES),
        help="standard (default): 25/30 words, relaxed grammar rules; strict: 20/25 words, all rules. "
        "For Spanish: 28/33 and 22/28 words. German has the English limits",
    )
    parser.add_argument(
        "--language", choices=["auto", *LANGUAGES], default="auto",
        help="auto (default): the marker of the file, the configuration, or the words of the file",
    )
    parser.add_argument("--config", type=Path, help=f"project configuration (default: nearest {CONFIG_NAME})")
    parser.add_argument(
        "--format", choices=["text", "json", "github"], default="text", help="github: annotations for GitHub Actions"
    )
    parser.add_argument("--errors-only", action="store_true", help="do not show warnings")
    parser.add_argument(
        "--mermaid",
        choices=["simple", "mmdc"],
        default="simple",
        help="simple (default): built-in check of Mermaid blocks; mmdc: also parse each block with the Mermaid CLI",
    )
    parser.add_argument(
        "--changed-since", metavar="REF", help="check only the text files that changed since the git reference REF"
    )
    parser.add_argument("--baseline", type=Path, metavar="FILE", help="hide the findings that are in this baseline file")
    parser.add_argument("--write-baseline", type=Path, metavar="FILE", help="write the current findings to this file")
    return parser


def select_files(args: argparse.Namespace) -> list[Path]:
    if not args.files and not args.changed_since:
        raise UsageError("give a file, a directory, or --changed-since REF")
    if args.config and not args.config.is_file():
        raise UsageError(f"configuration not found: {args.config}")
    if not args.changed_since:
        return expand(args.files)
    for limit in args.files:
        if not limit.exists():
            raise UsageError(f"file not found: {limit}")
    files = changed_files(args.changed_since)
    return [path for path in files if inside(path, args.files)] if args.files else files


def file_is_excluded(path: Path, config: dict, config_path: Path | None) -> bool:
    rules = exclude_rules(config)
    if not rules or config_path is None:
        return False
    try:
        relative = path.resolve().relative_to(config_path.resolve().parent).as_posix()
    except ValueError:
        return False  # The file is outside the folder of the configuration.
    return is_excluded(relative, rules)


def lint_files(files: list[Path], args: argparse.Namespace) -> LintRun:
    """Check each file with its nearest configuration. Files with the same configuration share the word lists."""
    options = LintOptions(
        mode_is_fixed=args.mode is not None,
        language=None if args.language == "auto" else args.language,
        mermaid_cli=args.mermaid == "mmdc",
    )
    run = LintRun()
    linters: dict[Path | None, Linter] = {}
    for path in files:
        config_path = args.config if args.config else find_config(path.resolve())
        if config_path not in linters:
            config = load_config(config_path)
            if args.profile:
                config["profile"] = args.profile
            linters[config_path] = Linter(Lexicon(config), config, args.mode or config.get("mode") or "standard", options)
        linter = linters[config_path]
        if file_is_excluded(path, linter.config, config_path):
            run.excluded += 1
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            text = path.read_text(encoding="utf-8", errors="replace")
        run.findings += linter.run(display_path(path), text)
        run.languages[display_path(path)] = linter.language
        run.checked += 1
    return run


def print_report(run: LintRun, output_format: str) -> None:
    errors = sum(1 for f in run.findings if f.severity == "error")
    warnings = sum(1 for f in run.findings if f.severity == "warning")
    if output_format == "json":
        report = {
            "errors": errors,
            "warnings": warnings,
            "files": run.checked,
            "excluded_files": run.excluded,
            "languages": run.languages,
            "hidden_by_baseline": run.hidden,
            "findings": [f.as_dict() for f in run.findings],
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return
    notes = []
    for code in LANGUAGES[1:]:
        count = sum(language == code for language in run.languages.values())
        if count:
            notes.append(f"{count} in {LANGUAGE_NAMES[code]}")
    if run.hidden:
        notes.append(f"{run.hidden} hidden by the baseline")
    if run.excluded:
        notes.append(f"{run.excluded} file(s) excluded")
    output = format_github(run.findings) if output_format == "github" else format_text(run.findings)
    if output:
        print(output)
    summary = f"{errors} error(s), {warnings} warning(s) in {run.checked} file(s)"
    print(summary + (f" ({', '.join(notes)})." if notes else "."))


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    use_utf8_output()
    try:
        files = select_files(args)
        counts = read_baseline(args.baseline) if args.baseline else {}
        run = lint_files(files, args)
    except UsageError as exc:
        print(f"lint_text.py: {exc}", file=sys.stderr)
        return 2
    except re.error as exc:
        print(f"lint_text.py: a word-list pattern does not compile: {exc}", file=sys.stderr)
        return 2

    if args.write_baseline:
        try:
            write_baseline(args.write_baseline, run.findings)
        except OSError as exc:
            print(f"lint_text.py: cannot write baseline {args.write_baseline}: {exc}", file=sys.stderr)
            return 2
        print(f"Wrote {len(run.findings)} finding(s) of {run.checked} file(s) to {args.write_baseline}.")
        return 0
    if args.baseline:
        run.findings, run.hidden = apply_baseline(run.findings, counts)
    if args.errors_only:
        run.findings = [f for f in run.findings if f.severity == "error"]
    print_report(run, args.format)
    return 1 if any(f.severity == "error" for f in run.findings) else 0


if __name__ == "__main__":
    sys.exit(main())
