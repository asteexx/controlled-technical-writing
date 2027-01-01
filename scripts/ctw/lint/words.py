"""The rules for words: word lists, spelling, abbreviations, identifiers, and blocks that hide words from the linter."""

from __future__ import annotations

import bisect
import re
from functools import cached_property

from ctw.lint.page import Page
from ctw.markdown import Document

ROMAN = re.compile(r"^[IVXLCDM]+$")
# VOC-12: a pronoun is correct for a specific person. A name or a role before the pronoun shows what it refers to.
PERSONAL_PRONOUNS = {"he", "she", "him", "his", "her", "hers", "himself", "herself"}
PERSON_WINDOW = 300  # Characters before the pronoun
NAME_RE = re.compile(r"(?<![\w'-])[A-Z][a-z]+(?:-[A-Z][a-z]+)?(?=(?:'s)?(?![\w'-]))")  # "Leonard", "Leonard's"
ROLE_RE = re.compile(
    r"\b(?:(?:the|a|an|each|every|any|one|this|that|your|our)\s+(?:[a-z-]+\s+)?"
    r"(?:user|operator|developer|engineer|administrator|admin|customer|client|reader|writer|author|owner|person|"
    r"member|employee|manager|reviewer|tester|maintainer|contributor|caller|requester|assignee|analyst|student|"
    r"visitor|buyer|driver|worker|technician|player|candidate|applicant|participant|subscriber|consumer)"
    r"|someone|somebody|anyone|anybody|everyone|everybody|nobody)\b",
    re.IGNORECASE,
)


def check_unclosed(page: Page) -> None:
    """GEN-02: a block that is not closed hides the rest of the file from the linter or from the reader."""
    for kind, offset in page.doc.unclosed:
        line = page.doc.line_of(offset)
        end = offset + len(page.doc.line_text(offset))
        if kind == "fence":
            page.add(
                "error", "GEN-02", offset, end,
                f"The code fence on line {line} is not closed. The linter did not check the text after it.",
                "Close the code fence.",
            )
        elif kind == "ignore":
            page.add(
                "error", "GEN-02", offset, end,
                f"The marker ctw-ignore-start on line {line} has no ctw-ignore-end. "
                "The linter did not check the text after it.",
                "Add <!-- ctw-ignore-end --> after the example.",
            )
        else:
            page.add(
                "warning", "GEN-02", offset, end,
                f"The HTML comment on line {line} is not closed. A Markdown viewer does not show the text after it.",
                "Add --> at the end of the comment.",
            )


def check_word_lists(page: Page) -> None:
    text = page.doc.words
    lower = text.lower()
    people = People(page.doc)
    for matcher in page.words.matchers:
        if page.mode not in matcher.modes:
            continue
        for match in matcher.regex.finditer(text):
            start, end = match.span()
            while start < end and (text[start].isspace() or text[start] in ".!?;:"):
                start += 1
            if start >= end:
                continue
            if matcher.exceptions:
                window = lower[max(0, start - 40) : end + 40]
                if any(phrase in window for phrase in matcher.exceptions):
                    continue
            if matcher.rule == "VOC-12" and lower[start:end] in PERSONAL_PRONOUNS and people.pronoun_is_correct(start):
                continue
            page.add(
                matcher.severity,
                matcher.rule,
                start,
                end,
                f"Word list: {matcher.label}",
                matcher.suggestion,
                word_list=True,
            )


class People:
    """VOC-12: the persons of a document. A pronoun is correct for a specific person."""

    def __init__(self, doc: Document) -> None:
        self.doc = doc

    @cached_property
    def names(self) -> set[str]:
        """Words that are names, for example "Leonard". A name has a capital letter at least once
        in the middle of a sentence and never a small letter in the document."""
        text = self.doc.words
        small = set(re.findall(r"(?<![\w'-])[a-z][a-z'-]*", text))
        names = set()
        for match in NAME_RE.finditer(text):
            word = match.group(0)
            if word.lower() in small or word in names:
                continue
            before = text[: match.start()].rstrip(" \t*_`\"'(")
            if before and before[-1] not in ".!?:;|#>-\n" and not re.search(r"(?:^|\s)\d+[.)]$", before[-6:]):
                names.add(word)
        return names

    @cached_property
    def headings(self) -> list[tuple[int, str]]:
        """The offset and the text of each heading. The heading marks are masked in the words, so they come from the text."""
        return [(m.start(), m.group(1)) for m in re.finditer(r"^[ \t]{0,3}#{1,6}[ \t]+(.+)$", self.doc.text, re.M)]

    def pronoun_is_correct(self, start: int) -> bool:
        """A pronoun refers to a specific person if no role ("the user", "an engineer") comes before it
        in the same line or in the 300 characters before it, and a name is in that text or in the heading
        of the section."""
        text = self.doc.words
        line_start = text.rfind("\n", 0, start) + 1
        window = text[min(line_start, max(0, start - PERSON_WINDOW)) : start]
        if ROLE_RE.search(window):
            return False
        index = bisect.bisect_right(self.headings, (start, "￿")) - 1
        if index >= 0:
            window += "\n" + self.headings[index][1]
        return any(match.group(0) in self.names for match in NAME_RE.finditer(window))


def check_spelling(page: Page) -> None:
    variant = "US" if page.config["variant"] == "en-US" else "UK"
    for regex, right in page.words.spelling:
        for match in regex.finditer(page.doc.words):
            page.add("warning", "VOC-09", match.start(), match.end(), f"Spelling is not {variant}", right)


def check_abbreviations(page: Page) -> None:
    text = page.doc.words
    defined: dict[str, int] = {}
    for match in re.finditer(r"\(([A-Z][A-Za-z0-9&-]*[A-Z0-9])s?\)", text):
        defined.setdefault(match.group(1), match.start())
    for match in re.finditer(r"(?<![\w-])([A-Z]{2,}[A-Z0-9&]*)s?\s+\((?=[a-z])", text):
        defined.setdefault(match.group(1), match.start())
    for match in re.finditer(r"(?<![\w&-])([A-Z][A-Z0-9&]*[A-Z0-9])\s+(?:means|stands for|is short for)\b", text):
        defined.setdefault(match.group(1), match.start())
    if page.language == "es":
        # "acuerdo de nivel de servicio (SLA, por sus siglas en inglés)", "SLA significa ..."
        for match in re.finditer(
            r"\(([A-ZÁÉÍÓÚÑ][\w&-]*[A-ZÁÉÍÓÚÑ0-9]),|(?<![\w&-])([A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ0-9&]*[A-ZÁÉÍÓÚÑ0-9])\s+"
            r"(?:significa|quiere decir|es la sigla de|\((?=[a-záéíóúñ]))", text
        ):
            defined.setdefault(match.group(1) or match.group(2), match.start())
    elif page.language == "de":
        # "Dienstgütevereinbarung (SLA, englisch für ...)", "SLA (Service-Level-Agreement)", "SLA steht für ..."
        for match in re.finditer(
            r"\(([A-ZÄÖÜ][\w&-]*[A-ZÄÖÜ0-9]),|(?<![\w&-])([A-ZÄÖÜ][A-ZÄÖÜ0-9&]*[A-ZÄÖÜ0-9])\s+"
            r"(?:bedeutet|steht für|ist die Abkürzung|\((?=[A-ZÄÖÜ]?[a-zäöüß]))", text
        ):
            defined.setdefault(match.group(1) or match.group(2), match.start())
    # A glossary table: the first cell of a row is the abbreviation, and the next cell starts with a word.
    for match in re.finditer(r"^\s*\|\s*[`*]*([A-Z][A-Za-z0-9&-]*[A-Z0-9])[`*]*\s*\|\s*[A-Za-z]", page.doc.text, re.M):
        defined.setdefault(match.group(1), match.start(1))
    reported: set[str] = set()
    capital = {"es": "A-ZÁÉÍÓÚÑÜ", "de": "A-ZÄÖÜ"}.get(page.language, "A-Z")
    # In German, an abbreviation is often the first part of a compound: "SLO-Wert".
    after = r"(?![\w&]|-(?![A-ZÄÖÜ][a-zäöüß]))" if page.language == "de" else r"(?![\w&-])"
    token_re = re.compile(
        rf"(?<![\w&-])([{capital}](?:[{capital}0-9&]|-(?=[{capital}0-9]))*[{capital}0-9])(?:s|'s)?{after}(?!\.[a-z]{{1,5}}\b)"
    )
    for match in token_re.finditer(text):
        token = match.group(1)
        if token in reported or sum(c.isupper() for c in token) < 2 or any(c.isdigit() for c in token):
            continue
        if token in page.words.not_abbreviations or ROMAN.match(token):
            continue
        reported.add(token)
        if page.words.strict_abbreviations:
            if token not in page.words.known:
                page.add(
                    "error",
                    "VOC-10",
                    match.start(),
                    match.end(),
                    "Abbreviation is not in the project list of permitted abbreviations",
                    "Write the full term, or add the abbreviation to the project list.",
                )
            continue
        if token in page.words.known:
            continue
        definition = defined.get(token)
        if definition is None or definition > match.end():
            page.add(
                "warning",
                "VOC-10",
                match.start(),
                match.end(),
                "Abbreviation is not defined at first use, or the word is in uppercase for emphasis",
                "Write the full term, then the abbreviation in parentheses. For a project term, add it to "
                "\"extra_abbreviations\" in .controlled-writing.json. Do not use uppercase for emphasis.",
            )


def check_identifiers(page: Page) -> None:
    pattern = page.config.get("identifier_pattern")
    if not pattern:
        return
    for match in re.finditer(pattern, page.doc.words):
        line_start = page.doc.line_starts[page.doc.line_of(match.start()) - 1]
        before = page.doc.words[line_start : match.start()]
        if before.count("(") > before.count(")"):
            continue
        page.add(
            "warning",
            "VOC-15",
            match.start(),
            match.end(),
            "Internal identifier in the text",
            "Say in words what it is. Put the identifier in a footnote or in parentheses.",
        )
