"""Functions that more than one language uses."""

from __future__ import annotations

import re
import unicodedata
from typing import TYPE_CHECKING

from ctw.markdown import fences

if TYPE_CHECKING:
    from ctw.lint.page import Page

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
