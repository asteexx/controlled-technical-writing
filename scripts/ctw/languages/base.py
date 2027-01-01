"""What the scripts must know about a language.

No field has a default value. If the module of a new language forgets a field, Python stops at the import.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ctw.lint.page import Page


@dataclass(frozen=True)
class LintProfile:
    """The data and the functions of a language for the linter."""

    limits: dict[str, tuple[int, int]]  # Profile: maximum words in an instruction or a risk notice, and in other text
    lexicon_folder: str  # The folder of the word lists in lexicons/: "" or "es/"
    spelling_variants: bool  # The word lists have US and UK spelling.
    inflect: Callable[[str, str | None], set[str]]  # The forms of a term of a word list
    signal_words: frozenset[str]  # Bold words that are not an emphasis
    # Alternatives of a regular expression. The linter joins the words of all languages.
    risk_words: str
    note_words: str
    faq_words: str
    terms_heading: re.Pattern  # AID-01: a terms section must not come before the answer or the key facts.
    answer_heading: re.Pattern
    note_requirement: re.Pattern  # PRO-05: "must" in a note
    definitions: re.Pattern | None  # VOC-10: more ways to define an abbreviation (group 1 or 2)
    capitals: str  # The capital letters of an abbreviation, for a character class
    after_abbreviation: str  # The pattern after an abbreviation
    enumeration: re.Pattern  # LST-01: a series in a sentence
    list_item_end: re.Pattern  # LST-03
    list_item_end_message: str
    ui_before: tuple[re.Pattern, ...]  # SLP-19: the text before a bold UI label
    ui_after: tuple[re.Pattern, ...]
    sentence_dash: re.Pattern | None  # SLP-11: a short dash that divides a sentence
    closing_quote_after: tuple[str, str] | None  # The opening mark, and the curly mark that is correct after it
    quotation_advice: str
    mask_length: Callable[[str], str] | None  # Remove periods that do not end a sentence. The length does not change.
    is_title_case: Callable[[str], bool]
    is_instruction: Callable[[str], bool]
    check_instruction: Callable[[Page, str, int, int], None]  # SEN-02 and PRO-02
    check_document: Callable[[Page], None] | None  # The rules of this language only


@dataclass(frozen=True)
class FactProfile:
    """The data and the functions of a language for the fact check."""

    units: dict[str, str]  # Word: unit
    number_words: dict[str, int]
    number_word_re: re.Pattern  # A number word (group 1) and its unit (group 2 or 3)
    dates: tuple[tuple[re.Pattern, Callable[[re.Match], str]], ...]  # Patterns, and a function that gives YYYY-MM-DD
    content_words: Callable[[str], set[str]]  # The stems of the words that carry the meaning
    normalize_prose: Callable[[str], str] | None  # Write the numbers in the English form. The number of lines does not change.
    currency_words: dict[str, str]
    # The fact check joins the next fields for all languages. A string has alternatives of a regular expression.
    condition_words: str  # "if", "si", "wenn" at the start of a sentence
    relative_dates: str  # "yesterday"
    not_names: frozenset[str]  # Words in capital letters that are not names
    section_words: str  # "Section 4.2" is not a fact
    section_joiners: str  # "Sections 1 and 2"
    range_words: str  # "2026-03-10 to 12"


@dataclass(frozen=True)
class CountProfile:
    """The data of a language for the consistency check."""

    number_words: dict[str, int]
    count_re: re.Pattern  # A number (group 1) and the noun that it counts (group 2)
    not_items: frozenset[str]  # Nouns that do not name the items of a list or the rows of a table
    reference_before: re.Pattern  # "of the 20 reports": the number names another set
    table_words: re.Pattern  # A sentence with such a word introduces a table
    # The consistency check uses the next fields for all languages.
    section_words: str  # Alternatives of a regular expression: "Step 3" is not a count
    skip_label: re.Pattern  # "Table 3" is not a label with a value
    after_label: str  # "120 users" is not the value of a label


@dataclass(frozen=True)
class Language:
    code: str
    name: str
    function_words: frozenset[str]  # Frequent words that exist only in this language. They show the language of a text.
    also_english: frozenset[str]  # English function words that are also frequent in this language
    lint: LintProfile
    facts: FactProfile
    counts: CountProfile
