#!/usr/bin/env python3
"""Validate the lexicon files and generate the reference tables for the agent.

Usage:
    python scripts/build_references.py          Validate, then write the reference files.
    python scripts/build_references.py --check  Validate, then make sure that the reference files are current.

Exit code 0: no errors. Exit code 1: validation errors, or (with --check) old reference files.
Only the Python standard library is necessary.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ctw.console import use_utf8_output  # noqa: E402
from ctw.languages import LANGUAGE_NAMES, LANGUAGES  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LEXICON_DIR = ROOT / "lexicons"
REFERENCE_DIR = ROOT / "references"

SEVERITIES = {"error", "warning", "review", "allow"}
ACTIONS = {"replace", "delete", "rewrite", "quantify"}
INFLECTIONS = {"verb", "noun"}
OTHER_INFLECTIONS = {"verb", "noun", "adj"}  # Spanish and German
MODES = {"standard", "specification"}
PROFILES = {"standard", "strict"}
SOURCES = {"FPL", "GOV", "GDS", "MSG", "RHS", "GLD", "RFC", "KBK", "RSH", "WAI", "UPG", "GST", "UNS", "OWN", "ASL", "MSE", "BVA", "MGE"}
LIST_TYPES = {"spelling_pairs"}
LEVEL = {"error": "E", "warning": "W", "review": "R", "allow": "-"}
ACTION_TEXT = {
    "delete": "(delete)",
    "rewrite": "(rewrite)",
    "quantify": "(give the value)",
    "replace": "(rewrite)",
}

OUTPUTS = [
    {
        "file": "word-replacements.md",
        "title": "Word replacements",
        "sources": ["words.json", "grammar.json", "spelling.json", "abbreviations.json"],
        "intro": (
            "Use these tables when you write or review a document. "
            "If a replacement does not fit the sentence, rewrite the sentence and keep the meaning."
        ),
    },
    {
        "file": "slop-lexicon.md",
        "title": "Slop lexicon",
        "sources": ["slop.json"],
        "intro": (
            "Words and patterns that add no fact. The categories are described in `anti-slop.md`. "
            "A word in its literal or technical meaning is correct."
        ),
    },
]
for _code in LANGUAGES[1:]:
    _name = LANGUAGE_NAMES[_code]
    OUTPUTS += [
        {
            "file": f"{_code}/word-replacements.md",
            "title": f"Word replacements for {_name}",
            "sources": [f"{_code}/words.json", f"{_code}/grammar.json", f"{_code}/abbreviations.json"],
            "intro": (
                f"Use these tables when you write or review a {_name} document. The rules are in `rules.md`. "
                "If a replacement does not fit the sentence, rewrite the sentence and keep the meaning."
            ),
        },
        {
            "file": f"{_code}/slop-lexicon.md",
            "title": f"Slop lexicon for {_name}",
            "sources": [f"{_code}/slop.json"],
            "intro": (
                f"{_name} words and patterns that add no fact. The categories are described in `../anti-slop.md`. "
                "A word in its literal or technical meaning is correct."
            ),
        },
    ]


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, where: str, message: str) -> None:
        self.errors.append(f"{where}: {message}")

    def warning(self, where: str, message: str) -> None:
        self.warnings.append(f"{where}: {message}")


def load_lexicon(name: str, report: Report) -> dict | None:
    path = LEXICON_DIR / name
    try:
        with path.open(encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        report.error(name, "file not found")
    except json.JSONDecodeError as exc:
        report.error(name, f"JSON error at line {exc.lineno}, column {exc.colno}: {exc.msg}")
    return None


def check_sources(where: str, entry: dict, report: Report) -> None:
    sources = entry.get("source")
    if not isinstance(sources, list) or not sources:
        report.error(where, "\"source\" must be a list with one or more codes")
        return
    unknown = [code for code in sources if code not in SOURCES]
    if unknown:
        report.error(where, f"unknown source codes: {', '.join(unknown)}")


def check_spelling_entry(where: str, entry: dict, report: Report) -> None:
    for field in ("us", "uk"):
        if not isinstance(entry.get(field), str) or not entry[field]:
            report.error(where, f"\"{field}\" is necessary")
    has_inflect = "inflect" in entry
    has_forms = "us_forms" in entry or "uk_forms" in entry
    if has_inflect == has_forms:
        report.error(where, "use \"inflect\" or the two form lists, not both and not neither")
    if has_inflect and entry["inflect"] not in INFLECTIONS:
        report.error(where, f"\"inflect\" must be one of {sorted(INFLECTIONS)}")
    if has_forms:
        for field in ("us_forms", "uk_forms"):
            if not isinstance(entry.get(field), list):
                report.error(where, f"\"{field}\" must be a list")
        if not entry.get("uk_forms") and not entry.get("us_forms"):
            report.error(where, "at least one form list must contain a form")
    check_sources(where, entry, report)


def check_entry(where: str, entry: dict, lst: dict, report: Report, inflections: set[str] = INFLECTIONS) -> str | None:
    """Validate one entry. Return the normalized term for the duplicate check, or None."""
    has_term = "term" in entry
    has_pattern = "pattern" in entry
    if has_term == has_pattern:
        report.error(where, "use \"term\" or \"pattern\", not both and not neither")
        return None

    case_sensitive = lst.get("case_sensitive", False)
    if has_pattern:
        if not isinstance(entry.get("display"), str) or not entry["display"]:
            report.error(where, "\"display\" is necessary with \"pattern\"")
        flags = 0 if case_sensitive else re.IGNORECASE
        try:
            re.compile(entry["pattern"], flags)
        except re.error as exc:
            report.error(where, f"pattern does not compile: {exc}")
    else:
        term = entry["term"]
        if not isinstance(term, str) or not term.strip():
            report.error(where, "\"term\" must be a string that is not empty")
            return None
        if not case_sensitive and term != term.lower():
            report.error(where, f"\"term\" must be lowercase: {term!r}")

    if "inflect" in entry and entry["inflect"] not in inflections:
        report.error(where, f"\"inflect\" must be one of {sorted(inflections)}")
    for field in ("forms", "exclude_forms"):
        forms = entry.get(field, [])
        if not isinstance(forms, list) or not all(isinstance(form, str) for form in forms) or (forms and not has_term):
            report.error(where, f"\"{field}\" must be a list of strings, together with \"term\"")
    if "action" in entry and entry["action"] not in ACTIONS:
        report.error(where, f"\"action\" must be one of {sorted(ACTIONS)}")
    if "severity" in entry and entry["severity"] not in SEVERITIES:
        report.error(where, f"\"severity\" must be one of {sorted(SEVERITIES)}")
    if "strict_severity" in entry and entry["strict_severity"] not in SEVERITIES:
        report.error(where, f"\"strict_severity\" must be one of {sorted(SEVERITIES)}")
    if "profiles" in entry and (not isinstance(entry["profiles"], list) or not set(entry["profiles"]) <= PROFILES):
        report.error(where, f"\"profiles\" must be a subset of {sorted(PROFILES)}")
    replace = entry.get("replace", [])
    if not isinstance(replace, list) or not all(isinstance(item, str) for item in replace):
        report.error(where, "\"replace\" must be a list of strings")
        replace = []
    if "except" in entry and not isinstance(entry["except"], list):
        report.error(where, "\"except\" must be a list")

    severity = entry.get("severity", lst.get("severity"))
    if severity not in ("allow", "review") and not replace and not entry.get("note"):
        report.error(where, "the entry has no replacement and no note")
    if severity == "allow" and not entry.get("note") and lst.get("severity") != "allow":
        report.warning(where, "an allowed entry in a list that is not an allow list has no note")
    check_sources(where, entry, report)

    if has_term and severity != "allow":
        return entry["term"].lower()
    return None


def validate(lexicons: dict[str, dict], report: Report) -> None:
    list_ids: dict[str, str] = {}
    terms: dict[str, str] = {}
    for name, data in lexicons.items():
        if data.get("schema_version") != 1:
            report.error(name, "\"schema_version\" must be 1")
        lists = data.get("lists")
        if not isinstance(lists, list) or not lists:
            report.error(name, "\"lists\" must be a list that is not empty")
            continue
        for index, lst in enumerate(lists):
            where = f"{name} list {index}"
            for field in ("id", "title", "rule", "description", "severity"):
                if not isinstance(lst.get(field), str) or not lst[field]:
                    report.error(where, f"\"{field}\" is necessary")
            list_id = lst.get("id", f"#{index}")
            where = f"{name}:{list_id}"
            if list_id in list_ids:
                report.error(where, f"list ID is also used in {list_ids[list_id]}")
            list_ids[list_id] = name
            if lst.get("severity") not in SEVERITIES:
                report.error(where, f"\"severity\" must be one of {sorted(SEVERITIES)}")
            if "type" in lst and lst["type"] not in LIST_TYPES:
                report.error(where, f"\"type\" must be one of {sorted(LIST_TYPES)}")
            modes = lst.get("modes", list(MODES))
            if not isinstance(modes, list) or not set(modes) <= MODES:
                report.error(where, f"\"modes\" must be a subset of {sorted(MODES)}")
            profiles = lst.get("profiles", list(PROFILES))
            if not isinstance(profiles, list) or not set(profiles) <= PROFILES:
                report.error(where, f"\"profiles\" must be a subset of {sorted(PROFILES)}")
            entries = lst.get("entries")
            if not isinstance(entries, list) or not entries:
                report.error(where, "\"entries\" must be a list that is not empty")
                continue
            for number, entry in enumerate(entries, start=1):
                entry_where = f"{where} entry {number}"
                if not isinstance(entry, dict):
                    report.error(entry_where, "an entry must be an object")
                    continue
                if lst.get("type") == "spelling_pairs":
                    check_spelling_entry(entry_where, entry, report)
                    continue
                language = name.split("/")[0] if "/" in name else ""
                term = check_entry(entry_where, entry, lst, report, OTHER_INFLECTIONS if language else INFLECTIONS)
                if term is None:
                    continue
                term = f"{language}:{term}" if language else term  # The same word can be in the lists of two languages.
                if term in terms and terms[term] != f"{name}:{list_id}":
                    report.warning(entry_where, f"term {term!r} is also in {terms[term]}")
                terms.setdefault(term, f"{name}:{list_id}")


def cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def replacement_text(entry: dict) -> str:
    replace = entry.get("replace", [])
    if replace:
        return " / ".join(replace)
    return ACTION_TEXT.get(entry.get("action", "rewrite"), "(rewrite)")


def note_text(entry: dict) -> str:
    parts = []
    if entry.get("note"):
        parts.append(entry["note"])
    if entry.get("except"):
        parts.append("Correct in: " + ", ".join(entry["except"]) + ".")
    return " ".join(parts)


def level_text(entry: dict, lst: dict) -> str:
    severity = entry.get("severity", lst["severity"])
    text = LEVEL[severity]
    strict = entry.get("strict_severity")
    if strict and strict != severity:
        text += f" (strict: {LEVEL[strict]})"
    if entry.get("profiles") == ["strict"] and lst.get("profiles") != ["strict"]:
        text = f"strict only: {text}"
    return text


def render_list(lst: dict) -> list[str]:
    lines = [f"## {lst['title']}", ""]
    modes = lst.get("modes")
    mode_text = f" Mode: {', '.join(modes)}." if modes and set(modes) != MODES else ""
    profiles = lst.get("profiles")
    profile_text = " Profile: strict only." if profiles == ["strict"] else ""
    lines += [f"Rule: {lst['rule']}.{mode_text}{profile_text} {lst['description']}", ""]

    if lst.get("type") == "spelling_pairs":
        lines += ["| US | UK |", "|---|---|"]
        for entry in lst["entries"]:
            lines.append(f"| {cell(entry['us'])} | {cell(entry['uk'])} |")
    elif lst["severity"] == "allow":
        lines += ["| Term | Note |", "|---|---|"]
        for entry in lst["entries"]:
            lines.append(f"| {cell(entry['term'])} | {cell(note_text(entry))} |")
    else:
        lines += ["| Avoid | Use instead | Level | Note |", "|---|---|---|---|"]
        for entry in lst["entries"]:
            avoid = entry.get("term") or entry.get("display", "")
            lines.append(
                f"| {cell(avoid)} | {cell(replacement_text(entry))} | {level_text(entry, lst)} | {cell(note_text(entry))} |"
            )
    lines.append("")
    return lines


def render_output(spec: dict, lexicons: dict[str, dict]) -> str:
    lines = [
        f"# {spec['title']}",
        "",
        "Generated from `lexicons/` by `scripts/build_references.py`. Do not edit this file. "
        "Edit the JSON files, then run the script again.",
        "",
        spec["intro"],
        "",
        "Level: E = error (the linter fails), W = warning (examine and decide), "
        "R = review only (no linter check). The level applies to the standard profile. "
        "\"(strict: E)\" gives a different level for the strict profile. "
        "\"strict only\" means that the linter checks the entry only in the strict profile. "
        "\"<...>\" means: insert the correct word.",
        "",
    ]
    for name in spec["sources"]:
        for lst in lexicons[name]["lists"]:
            lines += render_list(lst)
    return "\n".join(lines).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="do not write files; fail if the references are not current")
    args = parser.parse_args(argv)
    use_utf8_output()

    report = Report()
    names = sorted({name for spec in OUTPUTS for name in spec["sources"]})
    lexicons = {}
    for name in names:
        data = load_lexicon(name, report)
        if data is not None:
            lexicons[name] = data
    if not report.errors:
        validate(lexicons, report)

    for message in report.warnings:
        print(f"WARNING {message}")
    for message in report.errors:
        print(f"ERROR {message}")
    if report.errors:
        print(f"{len(report.errors)} error(s). No files written.")
        return 1

    outdated = []
    for spec in OUTPUTS:
        text = render_output(spec, lexicons)
        target = REFERENCE_DIR / spec["file"]
        if args.check:
            current = target.read_text(encoding="utf-8") if target.exists() else None
            if current != text:
                outdated.append(spec["file"])
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            with open(target, "w", encoding="utf-8", newline="\n") as file:  # write_text has no "newline" in Python 3.9.
                file.write(text)
            print(f"Wrote references/{spec['file']}")

    entry_count = sum(len(lst["entries"]) for data in lexicons.values() for lst in data["lists"])
    list_count = sum(len(data["lists"]) for data in lexicons.values())
    print(f"{len(lexicons)} files, {list_count} lists, {entry_count} entries, {len(report.warnings)} warning(s).")
    if outdated:
        print("Not current: " + ", ".join(outdated) + ". Run the script without --check.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
