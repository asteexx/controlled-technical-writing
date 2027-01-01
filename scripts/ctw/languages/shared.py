"""Functions that more than one language uses."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from typing import TYPE_CHECKING

from ctw.markdown import fences

if TYPE_CHECKING:
    from ctw.lint.page import Page

STEM_LENGTH = 6  # The words of two texts are equal if their stems have the same first letters.

# The fact check reads English and Spanish dates, number words, and units in each text.
MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}
MONTH_NAME = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?"
MONTHS_ES = {
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
    "jul": 7, "ago": 8, "sep": 9, "set": 9, "oct": 10, "nov": 11, "dic": 12,
}
MONTH_NAME_ES = r"(?:ene|feb|mar|abr|may|jun|jul|ago|sep|set|oct|nov|dic)[a-z]*\.?"
NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30,
    "forty": 40, "fifty": 50, "sixty": 60, "ninety": 90, "hundred": 100,
}
# Spanish number words and units. They count only together with a unit, so the two languages do not collide.
# "Un" is not in the list: "un segundo servidor" is not a time.
NUMBER_WORDS.update({
    "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8,
    "nueve": 9, "diez": 10, "once": 11, "doce": 12, "quince": 15, "veinte": 20, "treinta": 30,
    "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "noventa": 90, "cien": 100,
})
NUMBER_WORD_RE = re.compile(r"\b(" + "|".join(NUMBER_WORDS) + r")[ -]([^\W\d_]+)\b", re.IGNORECASE)
UNITS = {
    "ms": "ms", "millisecond": "ms", "milliseconds": "ms",
    "s": "s", "sec": "s", "secs": "s", "second": "s", "seconds": "s",
    "min": "min", "mins": "min", "minute": "min", "minutes": "min",
    "h": "h", "hr": "h", "hrs": "h", "hour": "h", "hours": "h",
    "d": "d", "day": "d", "days": "d",
    "week": "week", "weeks": "week", "month": "month", "months": "month",
    "year": "year", "years": "year", "yr": "year", "yrs": "year",
    "%": "%", "percent": "%",
    "b": "B", "kb": "KB", "mb": "MB", "gb": "GB", "tb": "TB", "pb": "PB",
    "kib": "KiB", "mib": "MiB", "gib": "GiB", "tib": "TiB",
    "times": "x", "x": "x",
    "ghz": "GHz", "mhz": "MHz", "khz": "kHz", "hz": "Hz",
    "rps": "rps", "qps": "qps", "rpm": "rpm",
    "kbps": "kbps", "mbps": "Mbps", "gbps": "Gbps",
}
UNITS.update({
    "milisegundo": "ms", "milisegundos": "ms", "segundo": "s", "segundos": "s", "seg": "s",
    "minuto": "min", "minutos": "min", "hora": "h", "horas": "h", "día": "d", "días": "d",
    "semana": "week", "semanas": "week", "mes": "month", "meses": "month", "año": "year", "años": "year",
    "veces": "x",
})

_SPACE = "[ \u00a0\u202f\u2009]"  # Space, no-break space, narrow no-break space, thin space
_THOUSANDS_RE = re.compile(rf"(?<![\w.,-])([1-9]\d{{0,2}})((?:\.\d{{3}})+|(?:{_SPACE}\d{{3}})+)(,\d+)?(?![\w]|[.,]\d)")
_DECIMAL_RE = re.compile(r"(?<![\w.,-])(\d+),(\d{1,2}|\d{4,}|(?<=0,)\d{3})(?![\w]|[.,]\d)")


def strip_accents(text: str) -> str:
    """Remove the accents of vowels and keep the letter ñ."""
    marked = text.replace("ñ", "\0").replace("Ñ", "\1")
    plain = "".join(c for c in unicodedata.normalize("NFD", marked) if not unicodedata.combining(c))
    return plain.replace("\0", "ñ").replace("\1", "Ñ")


def outside_code(change, text: str) -> str:
    """Apply a function to the text outside code. Code blocks and inline code stay as they are."""

    def prose(lines: list[str]) -> str:
        parts = re.split(r"(`[^`\n]+`)", "\n".join(lines))
        return "".join(part if index % 2 else change(part) for index, part in enumerate(parts))

    lines = text.split("\n")
    result, position = [], 0
    for fence in fences(lines):
        if fence.last is not None:
            result += [prose(lines[position : fence.first])] if fence.first > position else []
            result += lines[fence.first : fence.last + 1]
            position = fence.last + 1
    result += [prose(lines[position:])] if position < len(lines) else []
    return "\n".join(result)


def _join_thousands(match: re.Match) -> str:
    first, groups, decimals = match.groups()
    if groups.count(".") == 3:
        return match.group(0)  # An IP address, for example 192.168.100.100
    number = first + re.sub(r"\D", "", groups)
    return number + ("." + decimals[1:] if decimals else "")


def normalize_numbers(text: str) -> str:
    """Spanish numbers in the form of the fact check: "1.800" and "1 800" give "1800", and "99,9 %" gives "99.9 %".

    A point before three digits is a separator of thousands. "1,800" stays as it is: in Mexico and in a part of
    Central America, the comma separates the thousands. The number of lines does not change."""
    text = re.sub("(?<=\\d)[\u00a0\u202f\u2009](?=[^\\W\\d_]|%)", " ", text)
    text = _THOUSANDS_RE.sub(_join_thousands, text)
    return _DECIMAL_RE.sub(r"\1.\2", text)


def strip_conditions(sentence: str, starters: re.Pattern) -> tuple[str, bool]:
    """Remove leading condition, location, and purpose phrases that end with a comma."""
    text = sentence.strip()
    stripped = False
    while starters.match(text) and "," in text[:150]:
        text = text[text.index(",") + 1 :].strip()
        stripped = True
    return text, stripped


def without_lead_code(sentence: str) -> str:
    """The sentence without a label or a code span at its start. The linter shows them as the word "X"."""
    return re.sub(r"^\s*X\s+", "", sentence)


def has_title_case(text: str, small_words: frozenset[str]) -> bool:
    """True if all words of a heading have a capital letter, without articles and prepositions."""
    words = [w.strip(".,:;!?\"'*") for w in heading_words(text).split()]
    words = [w for w in words if w and w[0].isalpha()]
    significant = [w for w in words[1:] if w.lower() not in small_words and not w.isupper()]
    if len(significant) < 2:
        return False
    return all(w[0].isupper() for w in significant)


def heading_words(text: str) -> str:
    """The heading without code, links, and text in parentheses."""
    return re.sub(r"`[^`]*`|\[[^\]]*\]\([^)]*\)|\([^)]*\)", " ", text)


def report_second_action(page: Page, start: int, end: int) -> None:
    page.add(
        "warning", "SEN-02", start, end, "Instruction with more than one action",
        "Write one step for each action, unless the actions occur at the same time.",
    )


def report_late_condition(page: Page, start: int, end: int, word: str) -> None:
    page.add(
        "warning", "PRO-02", start, end, f"Condition after the command (\"{word} ...\")",
        "Put the condition first, then a comma, then the command.",
    )


def report_forms_of_address(page: Page, rule: str, found: dict[str, list[tuple[int, int]]], suggestion: str) -> None:
    """One finding for each form that is not the most frequent form. FOUND: the spans of the sentences with each form."""
    if len(found) < 2:
        return
    main = max(found, key=lambda name: len(found[name]))
    for address, spans in found.items():
        if address != main:
            page.add(
                "warning", rule, *spans[0],
                f"Instructions with two forms: \"{main}\" ({len(found[main])}) and \"{address}\" ({len(spans)})", suggestion,
            )


def iso_date(year: str, month: str, day: str, months: dict[str, int] = MONTHS) -> str:
    number = months.get(month[:3].lower())
    if number is None:
        return ""
    return f"{int(year):04d}-{number:02d}-{int(day):02d}"


DATES = (
    (
        re.compile(rf"\b({MONTH_NAME})\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})\b"),
        lambda m: iso_date(m.group(3), m.group(1), m.group(2)),
    ),
    (
        re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({MONTH_NAME})\s+(\d{{4}})\b"),
        lambda m: iso_date(m.group(3), m.group(2), m.group(1)),
    ),
    (
        re.compile(rf"\b(\d{{1,2}})(?:\.?º)?\s+de\s+({MONTH_NAME_ES})\s+(?:de\s+|del\s+)?(\d{{4}})\b", re.IGNORECASE),
        lambda m: iso_date(m.group(3), m.group(2), m.group(1), MONTHS_ES),
    ),
)


def stems(text: str, stopwords: frozenset[str], stem: Callable[[str], str], units: dict[str, str]) -> set[str]:
    """The content words of a text in a language with letters that are not ASCII. The stop words have no accents."""
    words = set()
    for word in re.findall(r"[^\W\d_]+", text):
        lower = word.lower()
        if lower in units and len(lower) > 1:
            words.add("unit:" + units[lower])
        elif len(lower) >= 3 and strip_accents(lower) not in stopwords:
            words.add(stem(lower))
    return words
