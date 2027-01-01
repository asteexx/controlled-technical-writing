#!/usr/bin/env python3
"""Print the sections of the reference files that a task needs (workflow step 4).

Usage:
    python scripts/brief.py --type TYPE [TYPE ...] [--procedure] [--risk] [--description]
                            [--diagram process|relations|change|dependencies ...] [--ledger] [--causal] [--review]
                            [--language en|es|de]

The script reads only the files of the skill and prints the selected sections. Read the output before
you write. Read a full reference file only if the output does not answer a question.

TYPE is one of: readme, tutorial, howto, runbook, concept, adr, decision-request, api, incident,
release-notes, pull-request, status, experiment, meeting, proposal, investigation, other. Give the types of all documents of the request in one command, with spaces or
commas between them.

Options:
    --procedure     the document has steps
    --risk          the document has a warning or a caution
    --description   the document describes a system, a report, or evidence
    --diagram KIND  the document has a diagram: process, relations, change (over time), or dependencies.
                    Give all kinds in one option: --diagram relations change
    --ledger        the task needs a fact ledger: it is not small (workflow step 6)
    --causal        the user asks for the causes of an event, and the sources have causal links
    --review        a Review task: the review method, the report format, and the full checklist
    --language es   the document is in Spanish (es) or German (de): the rules for the language come first

The brief has not more than 24,000 characters, because the shell tool of a host can cut a longer output.
If the sections are longer, the brief leaves out the sections of the lowest priority, the largest
first, and names them at the end.

Exit codes: 0 = done, 2 = incorrect command, or a section of a reference file is missing.
Only the Python standard library is necessary.
"""

from __future__ import annotations

import argparse
import functools
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ctw.markdown import fenced_lines  # noqa: E402

SKILL_DIR = Path(__file__).resolve().parent.parent
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
LIMIT = 24_000

TYPES = {
    "readme": "README",
    "tutorial": "Tutorial",
    "howto": "How-to guide and runbook",
    "runbook": "How-to guide and runbook",
    "concept": "Concept explanation",
    "adr": "Architecture decision record (ADR)",
    "decision-request": "Decision request",
    "api": "API and component reference",
    "incident": "Incident report",
    "release-notes": "Release notes",
    "pull-request": "Pull request description and commit message",
    "status": "Status report",
    "experiment": "Experiment report",
    "meeting": "Meeting summary",
    "proposal": "Process proposal",
    "investigation": "Investigation report",
    "other": None,
}
# Priority of a section. A brief that is too long leaves out the sections of priority 1 first.
ALWAYS, TOP, HIGH, MEDIUM, LOW = 5, 4, 3, 2, 1
CHECKLIST_WRITE = ["Requirements of the user", "Facts", "Consistency", "Structure", "Output"]
CHECKLIST_REVIEW = ["Review method", "Review report format", "Requirements of the user", "Facts", "Consistency", "Structure"]
CHECKLIST_DETAIL = ["Words", "Sentences and grammar", "Instructions", "Risk notices", "Tables", "Reader aids", "Output"]

DOCS, LEDGER, AIDS, CHECKLIST = (
    "references/document-types.md", "references/fact-ledger.md", "references/reader-aids.md", "assets/review-checklist.md",
)
LANGUAGE_RULES = {
    "es": ("references/es/rules.md", "Rules for Spanish documents"),
    "de": ("references/de/rules.md", "Rules for German documents"),
}


class UsageError(Exception):
    """The command or a reference file cannot be used."""


@functools.lru_cache(maxsize=None)
def file_lines(relative: str) -> tuple[str, ...]:
    return tuple((SKILL_DIR / relative).read_text(encoding="utf-8").splitlines())


@functools.lru_cache(maxsize=None)
def sections(relative: str) -> tuple[tuple[int, str, int, int], ...]:
    """Each heading of a file: (level, text, first line, end line). Headings in code fences do not count."""
    lines = file_lines(relative)
    found, code = [], fenced_lines(lines)
    for number, line in enumerate(lines):
        match = None if number in code else HEADING_RE.match(line)
        if match:
            found.append([len(match.group(1)), match.group(2), number, len(lines)])
    for index, item in enumerate(found):
        for later in found[index + 1 :]:
            if later[0] <= item[0]:
                item[3] = later[2]
                break
    return tuple(tuple(item) for item in found)


def extract(relative: str, heading: str, intro_only: bool = False) -> str:
    """The text of one section with its subsections. intro_only: the text before the first subsection."""
    lines, heads = file_lines(relative), sections(relative)
    matches = [item for item in heads if item[1] == heading or item[1].startswith(heading + " ")]
    if len(matches) != 1:
        raise UsageError(f"{relative}: {len(matches)} sections \"{heading}\". The brief needs exactly one.")
    level, _, start, end = matches[0]
    if intro_only:
        children = [item for item in heads if start < item[2] < end and item[0] > level]
        if children:
            end = children[0][2]
    return "\n".join(lines[start:end]).strip()


def task_types(args: argparse.Namespace) -> list[str]:
    types = [name.strip() for item in args.type for name in item.split(",") if name.strip()]
    for name in types:
        if name not in TYPES:
            raise UsageError(f"unknown type {name}. Types: {', '.join(TYPES)}")
    return types


def selection(args: argparse.Namespace) -> list[tuple[str, str, bool, int]]:
    """The sections for the task: (file, heading, intro only, priority)."""
    types = task_types(args)
    chosen: list[tuple[str, str, bool, int]] = []
    if args.language in LANGUAGE_RULES:
        chosen.append((*LANGUAGE_RULES[args.language], False, ALWAYS))
    for heading in dict.fromkeys(TYPES[name] for name in types if TYPES[name]):
        chosen.append((DOCS, heading, False, TOP))
    if args.ledger:
        chosen += [(LEDGER, "Fact ledger and fact check", True, TOP), (LEDGER, "Format", False, TOP)]
    chosen.append((LEDGER, "Certainty of a fact", False, HIGH))
    if args.causal:
        chosen.append((LEDGER, "Sources with causal links", False, LOW))
    chosen += [(AIDS, "AID-01", False, MEDIUM), (AIDS, "AID-04", False, MEDIUM)]
    if {"readme", "api"} & set(types):
        chosen += [(AIDS, "AID-02", False, LOW), (AIDS, "AID-03", False, LOW)]
    if {"adr", "decision-request", "proposal", "investigation", "concept"} & set(types):
        chosen += [(AIDS, "AID-07", False, LOW), (AIDS, "AID-09", False, LOW)]
    if {"proposal", "decision-request"} & set(types):
        chosen.append((AIDS, "AID-10", False, LOW))
    if "runbook" in types:
        chosen.append((AIDS, "AID-06", False, LOW))
    if "pull-request" in types:
        chosen.append((AIDS, "AID-05", False, LOW))
    if args.procedure or {"tutorial", "howto", "runbook"} & set(types):
        chosen += [
            ("references/procedural-writing.md", "Structure of a procedure", False, HIGH),
            ("references/procedural-writing.md", "PRO-02", False, HIGH),
            ("references/procedural-writing.md", "PRO-05", False, HIGH),
            ("references/procedural-writing.md", "PRO-07", False, HIGH),
            (AIDS, "AID-05", False, HIGH),
        ]
    if args.risk:
        chosen += [
            ("references/safety-instructions.md", "SAF-01", False, HIGH),
            ("references/safety-instructions.md", "SAF-04", False, HIGH),
            ("references/safety-instructions.md", "Examples", False, HIGH),
        ]
    if args.description:
        chosen += [
            ("references/descriptive-writing.md", "PAR-04", False, MEDIUM),
            ("references/descriptive-writing.md", "REF-01", False, MEDIUM),
            ("references/descriptive-writing.md", "REF-03", False, MEDIUM),
        ]
    if args.diagram:
        chosen.append((AIDS, "AID-08", True, MEDIUM))
        sections = {"process": "Diagrams of a process", "relations": "Diagrams of relations", "change": "Diagrams of change", "dependencies": "Diagrams of dependencies"}
        chosen += [(AIDS, sections[kind], False, MEDIUM) for kind in args.diagram if kind in sections]
    chosen += [(CHECKLIST, heading, False, TOP) for heading in (CHECKLIST_REVIEW if args.review else CHECKLIST_WRITE)]
    if args.review:
        chosen += [(CHECKLIST, heading, False, HIGH) for heading in CHECKLIST_DETAIL]
        chosen.append((CHECKLIST, "Review and correct", False, MEDIUM))
    else:
        chosen.append((CHECKLIST, "Cold read", False, MEDIUM))
    if args.diagram and not args.review:
        chosen.append((CHECKLIST, "Reader aids", False, MEDIUM))
    best: dict[tuple[str, str, bool], int] = {}
    for relative, heading, intro_only, priority in chosen:
        key = (relative, heading, intro_only)
        best[key] = max(priority, best.get(key, 0))
    return [(*key, priority) for key, priority in best.items()]


def render(parts: list[tuple[str, str]], omitted: list[tuple[str, str]]) -> str:
    lines = [
        "# Brief for this task",
        "",
        "These sections of the reference files apply to the task. Read them now. The rules of SKILL.md also apply.",
    ]
    current = None
    for relative, text in parts:
        if relative != current:
            lines += ["", f"<!-- From {relative} -->", ""]
            current = relative
        lines += [text, ""]
    if omitted:
        lines += [
            "",
            f"Not printed, because a brief has not more than {LIMIT:,} characters. "
            "If the task needs one of these sections, read it in the file:",
            "",
        ]
        lines += [f"- `{relative}`, section \"{heading}\"" for relative, heading in omitted]
        lines.append("")
    lines.append("Read a full file of references/ only if this brief does not answer a question.")
    return "\n".join(lines).rstrip() + "\n"


def brief(args: argparse.Namespace) -> str:
    chosen = selection(args)
    texts = [extract(relative, heading, intro_only) for relative, heading, intro_only, _ in chosen]
    kept = list(range(len(chosen)))
    # Leave out the sections of the lowest priority, the largest first, until the brief is short enough.
    order = sorted(kept, key=lambda index: (chosen[index][3], -len(texts[index])))
    dropped: set[int] = set()
    for index in order:
        result = render(
            [(chosen[i][0], texts[i]) for i in kept if i not in dropped],
            [(chosen[i][0], chosen[i][1]) for i in kept if i in dropped],
        )
        if len(result) <= LIMIT:
            return result
        dropped.add(index)
    raise UsageError(f"the brief cannot have not more than {LIMIT:,} characters")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Print the sections of the reference files that a task needs.",
        epilog="Exit codes: 0 = done, 2 = incorrect command or a missing section.",
    )
    parser.add_argument("--type", nargs="+", required=True, help=f"one or more of: {', '.join(TYPES)}")
    parser.add_argument("--procedure", action="store_true", help="the document has steps")
    parser.add_argument("--risk", action="store_true", help="the document has a warning or a caution")
    parser.add_argument("--description", action="store_true", help="the document describes a system or a report")
    parser.add_argument(
        "--diagram", nargs="+", choices=["process", "relations", "change", "dependencies"],
        help="the document has a diagram: one or more kinds",
    )
    parser.add_argument("--ledger", action="store_true", help="the task needs a fact ledger (workflow step 6)")
    parser.add_argument("--causal", action="store_true", help="the user asks for causes, and the sources have causal links")
    parser.add_argument("--review", action="store_true", help="a Review task")
    parser.add_argument("--language", choices=["en", *LANGUAGE_RULES], default="en", help="language of the document")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    try:
        print(brief(args), end="")
    except (UsageError, OSError) as exc:
        print(f"brief.py: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
