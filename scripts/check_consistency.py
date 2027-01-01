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

Exit codes: 0 = the check ran, 2 = incorrect command or file.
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
from ctw.languages import LANGUAGES, document_language  # noqa: E402
from ctw.markdown import TABLE_SEPARATOR_RE, Document, parse_blocks  # noqa: E402

NUMBER_WORDS = {
    "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20,
}
COUNT_RE = re.compile(
    r"\b(" + "|".join(NUMBER_WORDS) + r"|\d{1,2})\s+(?:[\w-]+\s+){0,2}?([a-z][\w-]*s)\b", re.IGNORECASE
)
NUMBER_WORDS_ES = {
    "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "diez": 10,
    "once": 11, "doce": 12, "trece": 13, "catorce": 14, "quince": 15, "dieciséis": 16, "diecisiete": 17,
    "dieciocho": 18, "diecinueve": 19, "veinte": 20,
}
# In Spanish, the noun comes directly after the number: "cinco clústeres sin propietario".
COUNT_ES_RE = re.compile(r"\b(" + "|".join(NUMBER_WORDS_ES) + r"|\d{1,2})\s+(?:(?:nuevos|nuevas|siguientes|últimos|últimas|primeros|primeras)\s+)?([^\W\d_][\w-]*s)\b", re.IGNORECASE)
NUMBER_WORDS_DE = {
    "zwei": 2, "drei": 3, "vier": 4, "fünf": 5, "sechs": 6, "sieben": 7, "acht": 8, "neun": 9, "zehn": 10, "elf": 11, "zwölf": 12,
    "dreizehn": 13, "vierzehn": 14, "fünfzehn": 15, "sechzehn": 16, "siebzehn": 17, "achtzehn": 18, "neunzehn": 19, "zwanzig": 20,
}
# In German, each noun has a capital letter: "drei neue Dienste".
COUNT_DE_RE = re.compile(r"\b((?i:" + "|".join(NUMBER_WORDS_DE) + r")|\d{1,2})\s+(?:[a-zäöüß]+e[nr]?\s+){0,2}([A-ZÄÖÜ][\w-]*)\b")
# Plural nouns that do not name the items of a list or the rows of a table.
NOT_ITEMS = {
    "days", "weeks", "months", "years", "hours", "minutes", "seconds", "words", "views", "users", "people",
    "percent", "times", "measures", "slides", "sections", "steps", "lines", "fields", "versions",
}
NOT_ITEMS_ES = {
    "días", "semanas", "meses", "años", "horas", "minutos", "segundos", "palabras", "vistas", "usuarios", "personas",
    "veces", "medidas", "diapositivas", "secciones", "apartados", "pasos", "líneas", "campos", "versiones", "milisegundos",
}
NOT_ITEMS_DE = {
    "tage", "tagen", "wochen", "monate", "monaten", "jahre", "jahren", "stunden", "minuten", "sekunden", "millisekunden", "wörter",
    "wörtern", "ansichten", "benutzer", "benutzern", "nutzer", "nutzern", "personen", "prozent", "mal", "folien", "abschnitte",
    "abschnitten", "schritte", "schritten", "zeilen", "felder", "feldern", "versionen", "uhr", "euro", "kb", "mb", "gb", "tb",
    *(month.lower() for month in "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split()),
}
REFERENCE_BEFORE_DE = re.compile(r"\b(?:von|unter|zwischen|als|seit|nach|in)\s+(?:den\s+|allen\s+|diesen\s+)?$|\b(?:der|dieser|aller)\s+$", re.I)
REFERENCE_BEFORE_ES = re.compile(r"\b(?:de|entre|desde|en|que|con)\s+(?:los\s+|las\s+|estos\s+|estas\s+|todos\s+los\s+)?$", re.I)
LABEL_RE = re.compile(
    r"(?P<label>`[^`\n]{3,80}`|(?:[A-Z][\w&/\\-]*(?:\s+(?:-\s+)?[A-Z0-9][\w&/\\-]*){1,4}))"
    r"\s+(?P<number>\d{1,3}(?:,\d{3})*)(?![\d,:%/-]|\.\d|\s*(?:%|/|views|users|days|of\b|vistas|usuarios|días|de\b|Tage|Stunden|Minuten|Sekunden|Prozent|Benutzer|[KMGT]B\b|Uhr\b|von\b))"
)
SECTION_RE = re.compile(r"(?:§+\s*|\b(?:[Ss]ections?|[Ss]lides?|[Qq]uestions?|[Ss]teps?|[Ss]ecci(?:ón|ones)|[Aa]partados?|[Pp]asos?|[Aa]bschnitt(?:e|en|s)?|[Kk]apiteln?|[Ss]chritt(?:e|en|s)?|[Ss]eiten?|[Ff]olien?|[Ff]ragen?)\s+)\d+(?:[.–-]\d+)*")
REFERENCE_BEFORE = re.compile(r"\b(?:of|among|from|in|than|with)\s+(?:the\s+|these\s+|all\s+)?$", re.I)
SKIP_LABELS = re.compile(r"^(?:Section|Sections|Slide|Slides|Question|Questions|Step|Steps|Domain|Version|Window|Table|Figure|Q\d|Sección|Secciones|Apartado|Paso|Pasos|Versión|Tabla|Figura)\b"
                         r"|^(?:\S+\s+)?(?:Abschnitt|Schritt|Kapitel|Folie|Frage|Seite|Version|Tabelle|Abbildung|Phase|Stufe)$", re.I)


@dataclass
class Finding:
    file: str
    line: int
    check: str
    message: str
    match: str

    def as_dict(self) -> dict:
        return self.__dict__.copy()


def count_of(word: str) -> int:
    return {**NUMBER_WORDS, **NUMBER_WORDS_ES, **NUMBER_WORDS_DE}.get(word.lower()) or int(word)


def next_structure(blocks, index):
    """The list or table directly after block INDEX: (kind, count, first block)."""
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
    count_re, not_items, reference_before, table_words = {
        "es": (COUNT_ES_RE, NOT_ITEMS_ES, REFERENCE_BEFORE_ES, r"\b(tabla|siguientes?|a continuación)\b"),
        "de": (COUNT_DE_RE, NOT_ITEMS_DE, REFERENCE_BEFORE_DE, r"\b(Tabelle|folgende[nrs]?|unten)\b"),
    }.get(language, (COUNT_RE, NOT_ITEMS, REFERENCE_BEFORE, r"\b(below|table)\b"))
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
        if not (lead.rstrip("*_ ").endswith(":") or (kind == "table" and re.search(table_words, lead))):
            continue
        actual = table_rows(doc, target) if kind == "table" else list_items(blocks, target)
        counts = []
        clean = SECTION_RE.sub(" ", re.sub(r"`[^`]*`", "X", lead))
        for match in count_re.finditer(clean):
            noun = match.group(2).lower()
            if noun in not_items:
                continue
            # "Of the 20 reports", "among the 16 metrics": the count names another set, not the items.
            if reference_before.search(clean[: match.start()]):
                continue
            counts.append((count_of(match.group(1)), match.group(0)))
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
            if SKIP_LABELS.match(label) or len(label) < 4 or re.fullmatch(r"[\d\W]+", label):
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
