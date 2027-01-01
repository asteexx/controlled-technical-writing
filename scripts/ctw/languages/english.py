"""English: the default language."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from ctw.languages.base import CountProfile, FactProfile, Language, LintProfile
from ctw.languages.shared import (
    DATES,
    NUMBER_WORD_RE,
    NUMBER_WORDS,
    STEM_LENGTH,
    UNITS,
    has_title_case,
    report_late_condition,
    report_second_action,
    strip_conditions,
)

if TYPE_CHECKING:
    from ctw.lint.page import Page

FUNCTION_WORDS = frozenset(
    """the of and to is are in for with that this these on be it as at by from an or not if when can must you your
    which will has have was were each more but after before use""".split()
)

# Maximum words per sentence: (instruction or risk notice, information text or note).
LIMITS = {"standard": (25, 30), "strict": (20, 25)}
IMPERATIVE_VERBS = set(
    """add adjust allow apply assign attach back build calculate call cancel change check choose clean clear click
    close collect compare compile configure confirm connect contact continue copy correct create cut decrease
    define delete deploy describe detach disable disconnect divide do download drag drop edit enable enter
    examine export extract fill find follow generate get give go grant hold identify ignore import increase
    insert install keep kill launch let list load lock log make measure merge monitor mount move obey open
    paste pause plug point press prevent print pull push put read reboot record refresh register reload
    remove rename repeat replace request reset resize restart restore resume retry return revert review
    revoke rotate run save scroll search select send set share sign specify start stop store submit switch
    tag tap test tighten turn type uninstall unlock unmount update upgrade upload use validate verify view
    wait watch write zip""".split()
)
OBJECT_STARTERS = set(
    """the a an this these that those your all each every it them one both no any its their our my some
    another two three four five x p""".split()
)
CONDITION_STARTERS = re.compile(
    r"^(if|when|after|before|to|in|on|from|for|once|while|unless|during|at|with)\b", re.IGNORECASE
)
SECOND_ACTION_RE = re.compile(
    rf"(?:,\s+(?:and\s+)?(?:then\s+)?|\s+and\s+(?:then\s+)?)({'|'.join(sorted(IMPERATIVE_VERBS))})\s+(the|a|an|this|these|it|them|all|X)\b",
    re.IGNORECASE,
)
LATE_CONDITION_RE = re.compile(
    r"(?<!\bonly)\s(if|when|once|unless)\s(?!to\b)"
    r"|\s(before|after)\s+(you|they|we|the\s+\w+\s+(?:is|are|was|were|has|have))\b"
)
# AID-01: a terms section must not come before the answer or the key facts.
TERMS_HEADING = re.compile(r"^(?:\d+(?:\.\d+)*\.?\s+)?(?:terms|glossary|abbreviations|definitions)\b", re.IGNORECASE)
ANSWER_HEADING = re.compile(
    r"^\s*(?:\d+(?:\.\d+)*\.?\s+)?(?:answer|summary|key facts|result|results|findings|conclusion)\b", re.IGNORECASE
)
SMALL_WORDS = frozenset(
    "a an and as at but by for from if in into nor of on or per the to vs via with without".split()
)
UI_BEFORE = re.compile(
    r"(?:\b(?:click|double-click|right-click|select|tap|press|choose|open|enter|type|clear|check|uncheck|expand|"
    r"collapse|go\s+to|in|on|from|under|the|and|or|label|labeled|named|called)|>|,)\s*$",
    re.IGNORECASE,
)
UI_AFTER = re.compile(
    r"^\s*(?:button|tab|menu|field|option|page|dialog|box|window|link|icon|panel|pane|list|setting|column|"
    r"section|toggle|switch|check\s+box|key|area|view|screen)\b",
    re.IGNORECASE,
)


def inflect(term: str, kind: str | None) -> set[str]:
    words = term.split(" ")
    head, rest = words[0], words[1:]
    heads = {head}
    if kind == "verb":
        heads |= {head + "s", head + "ed", head + "ing"}
        if head.endswith("e"):
            heads |= {head + "d", head[:-1] + "ing"}
        if re.search(r"(s|x|z|ch|sh)$", head):
            heads.add(head + "es")
        if re.search(r"[^aeiou]y$", head):
            heads |= {head[:-1] + "ies", head[:-1] + "ied"}
        if re.fullmatch(r"[^aeiou]*[aeiou][bdgklmnprt]", head):
            heads |= {head + head[-1] + "ed", head + head[-1] + "ing"}
    elif kind == "noun":
        heads |= {head + "s", head + "es"}
        if re.search(r"[^aeiou]y$", head):
            heads.add(head[:-1] + "ies")
    return {" ".join([h, *rest]) for h in heads}


def is_instruction(sentence: str) -> bool:
    """True if the sentence starts with a verb in the imperative and an object."""
    text, _ = strip_conditions(sentence, CONDITION_STARTERS)
    words = text.split()
    if not words:
        return False
    first = words[0].strip(".,:;!?*").lower()
    if first not in IMPERATIVE_VERBS:
        return False
    if len(words) == 1:
        return True
    second = words[1].strip(".,:;!?\"'*")
    if not second:
        return True
    if first == "make" and second.lower() == "sure":
        return True
    return second.lower() in OBJECT_STARTERS or second[0].isupper() or second[0].isdigit() or second == "X"


def check_instruction(page: Page, sentence: str, start: int, end: int) -> None:
    """SEN-02 and PRO-02 for an English instruction."""
    body = sentence.strip()
    command, has_condition = strip_conditions(body, CONDITION_STARTERS)
    first_space = command.find(" ")
    rest = command[first_space:] if first_space > 0 else ""
    if SECOND_ACTION_RE.search(rest):
        report_second_action(page, start, end)
    late = None if has_condition else LATE_CONDITION_RE.search(body)
    if late and late.start() > 0:
        report_late_condition(page, start, end, late.group(1) or late.group(2))


def stem(word: str) -> str:
    word = word.lower().strip("'-")
    if word.endswith("ies") and len(word) > 4:
        word = word[:-3] + "y"
    elif word.endswith("ied") and len(word) > 4:
        word = word[:-3] + "y"
    elif word.endswith("s") and not word.endswith(("ss", "us", "is")) and len(word) > 3:
        word = word[:-1]
    return word[:STEM_LENGTH]


def content_words(text: str) -> set[str]:
    words = set()
    for word in re.findall(r"[A-Za-z][A-Za-z'-]*", text):
        lower = word.lower().strip("'-")
        if lower in UNITS and len(lower) > 1:
            words.add("unit:" + UNITS[lower])
            continue
        if len(lower) < 3 or lower in STOPWORDS:
            continue
        words.add(stem(lower))
    return words


STOPWORDS = frozenset(
    """a about above after again against all also am an and any are as at be because been before being
    below between both but by can cannot could did do does doing done down during each either else
    few for from further had has have having he her here hers him his how however i if in into is it its
    itself just me more most much my no nor not now of off on once only or other our ours out over own
    same she so some such than that the their theirs them then there these they this those through to
    too under until up upon us very was we were what when where whether which while who whom why will
    with within without would yes yet you your yours
    must should may might shall need needs needed use used uses using make makes made get gets
    following follow follows example examples step steps section sections table tables value values
    item items note notes see also see this one two three first second next last new old
    document documents text page way thing things part parts case cases type types time times
    run runs ran running do does""".split()
)
COUNT_WORDS = {
    "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20,
}
COUNT_RE = re.compile(
    r"\b(" + "|".join(COUNT_WORDS) + r"|\d{1,2})\s+(?:[\w-]+\s+){0,2}?([a-z][\w-]*s)\b", re.IGNORECASE
)
# Plural nouns that do not name the items of a list or the rows of a table.
NOT_ITEMS = frozenset({
    "days", "weeks", "months", "years", "hours", "minutes", "seconds", "words", "views", "users", "people",
    "percent", "times", "measures", "slides", "sections", "steps", "lines", "fields", "versions",
})
REFERENCE_BEFORE = re.compile(r"\b(?:of|among|from|in|than|with)\s+(?:the\s+|these\s+|all\s+)?$", re.I)

ENGLISH = Language(
    code="en",
    name="English",
    function_words=FUNCTION_WORDS,
    also_english=frozenset(),
    lint=LintProfile(
        limits=LIMITS,
        lexicon_folder="",
        spelling_variants=True,
        inflect=inflect,
        signal_words=frozenset({"WARNING", "CAUTION", "DANGER", "NOTE", "IMPORTANT", "NOTICE", "TIP"}),
        risk_words="WARNING|CAUTION|DANGER",
        note_words="NOTE|Note",
        faq_words=r"\bFAQ\b|frequently asked",
        terms_heading=TERMS_HEADING,
        answer_heading=ANSWER_HEADING,
        note_requirement=re.compile(r"\b(must|do not)\b"),
        definitions=None,
        capitals="A-Z",
        after_abbreviation=r"(?![\w&-])",
        enumeration=re.compile(r"(?:\b[\w-]+(?:\s+[\w-]+){0,3},\s+){3,}(?:and|or)\s+[\w-]+"),
        list_item_end=re.compile(r"(,|;|\band|\bor)$"),
        list_item_end_message="List item ends with a comma, a semicolon, \"and\", or \"or\"",
        ui_before=(UI_BEFORE,),
        ui_after=(UI_AFTER,),
        sentence_dash=None,
        closing_quote_after=None,
        quotation_advice="Use straight quotation marks.",
        mask_length=None,
        is_title_case=lambda text: has_title_case(text, SMALL_WORDS),
        is_instruction=is_instruction,
        check_instruction=check_instruction,
        check_document=None,
    ),
    facts=FactProfile(
        units=UNITS,
        number_words=NUMBER_WORDS,
        number_word_re=NUMBER_WORD_RE,
        dates=DATES,
        content_words=content_words,
        normalize_prose=None,
        currency_words={"usd": "USD", "eur": "EUR", "gbp": "GBP", "dollars": "USD", "euros": "EUR", "euro": "EUR"},
        condition_words="if|when|unless|in case",
        relative_dates=r"yesterday|today|tomorrow|tonight|this morning|last (?:night|week|month|year)|next (?:week|month|year)|"
        r"\d+ (?:days|weeks|months) ago",
        not_names=frozenset({
            "WARNING", "CAUTION", "DANGER", "NOTE", "NOTICE", "IMPORTANT", "TIP", "TODO",
            "MUST", "SHOULD", "MAY", "SHALL", "REQUIRED", "RECOMMENDED", "OPTIONAL", "NOT",
        }),
        section_words="[Ss]ections?",
        section_joiners="and|or|to",
        range_words="to",
    ),
    counts=CountProfile(
        number_words=COUNT_WORDS,
        count_re=COUNT_RE,
        not_items=NOT_ITEMS,
        reference_before=REFERENCE_BEFORE,
        table_words=re.compile(r"\b(below|table)\b"),
        section_words="[Ss]ections?|[Ss]lides?|[Qq]uestions?|[Ss]teps?",
        skip_label=re.compile(
            r"^(?:Section|Sections|Slide|Slides|Question|Questions|Step|Steps|Domain|Version|Window|Table|Figure|Q\d)\b", re.I
        ),
        after_label=r"views|users|days|of\b",
    ),
)
