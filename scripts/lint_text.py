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
import bisect
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import languages  # noqa: E402
from ctw.config import CONFIG_NAME, DEFAULT_CONFIG, PROFILE_LIMITS, find_config, load_config  # noqa: E402, F401
from ctw.console import UsageError, use_utf8_output  # noqa: E402
from ctw.files import changed_files, display_path, exclude_rules, expand, inside, is_excluded  # noqa: E402
from ctw.lint.lexicon import Lexicon  # noqa: E402
from ctw.lint.report import (  # noqa: E402, F401
    Finding,
    apply_baseline,
    format_github,
    format_text,
    github_escape,
    read_baseline,
    write_baseline,
)
from ctw.markdown import (  # noqa: E402
    FOOTNOTE_DEFINITION,
    QUOTE_PREFIX_RE,
    TABLE_SEPARATOR_RE,
    Block,
    Document,
    parse_blocks,
    sentence_spans,
)
from ctw.mermaid import (  # noqa: E402
    EDGE_TEXT_RE,
    FLOW_DIRECTIONS,
    FLOW_KEYWORDS,
    MERMAID_TYPES,
    NODE_CLOSE,
    NODE_OPEN_RE,
    count_links,
    link_pairs,
    longest_chain,
    mermaid_blocks,
    sequence_participants,
)
from ctw.wordcount import count_words, has_label_reference, split_parentheses, strip_references  # noqa: E402

SKILL_DIR = Path(__file__).resolve().parent.parent
# Spanish needs more words for the same content. On six pages of the Kubernetes and MDN documentation, the mean
# sentence has 18.1 words in Spanish and 16.4 in English (factor 1.1). These limits stop the same share of sentences.
PROFILE_LIMITS_ES = {"standard": (28, 33), "strict": (22, 28)}
# German uses the English limits. On 15 pages of the Kubernetes documentation, the mean sentence has 14.9 words in German
# and 15.0 in English, and 9 % and 11 % of the sentences have more than 25 words.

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
SIGNAL_WORDS = {"WARNING", "CAUTION", "DANGER", "NOTE", "IMPORTANT", "NOTICE", "TIP"} | languages.SIGNAL_WORDS_ES | languages.SIGNAL_WORDS_DE
RISK_RE = re.compile(rf"\**(WARNING|CAUTION|DANGER|{languages.RISK_ES}|{languages.RISK_DE})\b")
NOTE_WORDS = r"(?:NOTE|Note|NOTA|Nota|HINWEIS|Hinweis)\b"
NOTE_RE = re.compile(rf"\**{NOTE_WORDS}\**\s*:?")
# AID-01: a terms section must not come before the answer or the key facts.
TERMS_HEADING = re.compile(r"^(?:\d+(?:\.\d+)*\.?\s+)?(?:terms|glossary|abbreviations|definitions)\b", re.IGNORECASE)
ANSWER_HEADING = re.compile(
    r"^\s*(?:\d+(?:\.\d+)*\.?\s+)?(?:answer|summary|key facts|result|results|findings|conclusion)\b", re.IGNORECASE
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
SMALL_WORDS = set(
    "a an and as at but by for from if in into nor of on or per the to vs via with without".split()
)
ROMAN = re.compile(r"^[IVXLCDM]+$")


MAX_DIAGRAM_NODES = 15
MAX_EDGE_LABEL_WORDS = 4
MAX_LINKS_PER_NODE = 1.2
MIN_LINKS_FOR_DENSITY = 8  # A small diagram can have more links for each box.
MAX_SEQUENCE_PARTICIPANTS = 6  # Each participant is a column of about 200 px.
MAX_BOXES_IN_ROW = 4  # A chain in a flowchart LR or RL: each box is about 200 px wide, and a page is about 900 px.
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


# --------------------------------------------------------------------------------------------
# Configuration and word lists
# --------------------------------------------------------------------------------------------


def limits(profile: str, language: str) -> tuple[int, int]:
    return (PROFILE_LIMITS_ES if language == "es" else PROFILE_LIMITS)[profile]


# --------------------------------------------------------------------------------------------
# Block structure
# --------------------------------------------------------------------------------------------


def strip_conditions(sentence: str, starters: re.Pattern = CONDITION_STARTERS) -> tuple[str, bool]:
    """Remove leading condition, location, and purpose phrases that end with a comma."""
    text = sentence.strip()
    stripped = False
    while starters.match(text) and "," in text[:150]:
        text = text[text.index(",") + 1 :].strip()
        stripped = True
    return text, stripped


def spanish_address(sentence: str) -> str | None:
    """The form of the instruction verb at the start of a Spanish sentence: "usted", "tú", "infinitive", or None."""
    text, _ = strip_conditions(sentence, languages.CONDITION_STARTERS_ES)
    words = [word.strip(".,:;!?¿¡\"'*()") for word in text.split()[:2]]
    if words and words[0].lower() == "no":
        words = words[1:]
    return languages.verb_address(words[0]) if words else None


def is_instruction(sentence: str, language: str = "en") -> bool:
    if language == "es":
        # "Abre" is also "it opens", and "Abrir" can be a noun. Only the form for "usted" shows an instruction.
        # The steps of a numbered list are instructions in each form.
        return spanish_address(sentence) == "usted"
    if language == "de":
        # "Datei öffnen" can be a heading, and "Starte" can be the first person. Only the form with "Sie" shows an instruction.
        return languages.german_address(sentence) == "Sie"
    text, _ = strip_conditions(sentence)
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


# --------------------------------------------------------------------------------------------
# Checks
# --------------------------------------------------------------------------------------------


class Linter:
    def __init__(self, lexicon: Lexicon, config: dict, mode: str) -> None:
        self.lexicon = lexicon
        self.config = config
        self.mode = mode
        self.disabled = set(config.get("disable", []))

    def run(self, path: Path | str, text: str) -> list[Finding]:
        doc = Document(text.replace("\r\n", "\n").replace("\r", "\n"))
        mode = self.mode
        marker = re.search(r"<!--\s*ctw-mode:\s*(standard|specification)\s*-->", doc.text)
        if marker and not self.config.get("_mode_from_cli"):
            mode = marker.group(1)
        language = self.config.get("_language_from_cli")
        if not language:
            language = (
                languages.language_marker(doc.text) or self.config.get("language") or languages.detect_language(doc.text)
            )
        self.language = language
        if language == "de":
            doc.length = languages.mask_periods(doc.length)
        self.words_of_language = self.lexicon.for_language(language)
        self.findings: list[Finding] = []
        self.doc = doc
        self._names: set[str] | None = None
        self._headings: list[tuple[int, str]] | None = None
        self.path = str(path)
        blocks = parse_blocks(doc)
        faq_offset = self._faq_offset(blocks)
        self._check_unclosed()
        self._check_word_lists(mode)
        self._check_spelling()
        self._check_abbreviations()
        self._check_identifiers()
        self._check_sentences(blocks)
        self._check_headings(blocks, faq_offset)
        self._check_lists(blocks)
        self._check_footnotes()
        self._check_bold(blocks)
        self._check_tables(blocks)
        self._check_characters(blocks, faq_offset)
        if language == "es":
            self._check_spanish(blocks)
        elif language == "de":
            self._check_german(blocks)
        self._check_mermaid()
        return self._finish()

    # ---- helpers -------------------------------------------------------------------------

    def add(self, severity: str, rule: str, start: int, end: int, message: str, suggestion: str = "") -> None:
        if rule in self.disabled or severity == "off":
            return
        self.findings.append(
            Finding(
                file=self.path,
                line=self.doc.line_of(start),
                column=self.doc.column_of(start),
                severity=severity,
                rule=rule,
                message=message,
                match=self.doc.snippet(start, end),
                suggestion=suggestion,
                start=start,
                end=end,
                context=self.doc.line_text(start),
            )
        )

    def _finish(self) -> list[Finding]:
        word_findings = [f for f in self.findings if f.message.startswith("Word list:")]
        others = [f for f in self.findings if not f.message.startswith("Word list:")]
        kept: list[Finding] = []
        rank = {"error": 2, "warning": 1}
        # A match is dropped only if a kept match contains it fully and has the same or a higher severity.
        for finding in sorted(word_findings, key=lambda f: (-(f.end - f.start), -rank[f.severity])):
            covered = any(
                k.start <= finding.start and finding.end <= k.end and rank[k.severity] >= rank[finding.severity]
                for k in kept
            )
            if not covered:
                kept.append(finding)
        result = kept + others
        result.sort(key=lambda f: (f.line, f.column, f.rule))
        unique = []
        seen = set()
        for finding in result:
            key = (finding.line, finding.column, finding.rule, finding.message)
            if key not in seen:
                seen.add(key)
                unique.append(finding)
        return unique

    def _faq_offset(self, blocks: list[Block]) -> int:
        for block in blocks:
            if block.kind == "heading":
                text = self.doc.text[block.content_start : block.end]
                if re.search(r"\bFAQ\b|frequently asked|preguntas frecuentes|häufig(?:e|\s+gestellte)\s+fragen", text, re.IGNORECASE):
                    return block.start
        return len(self.doc.text) + 1

    # ---- word lists ----------------------------------------------------------------------

    def _check_unclosed(self) -> None:
        """GEN-02: a block that is not closed hides the rest of the file from the linter or from the reader."""
        for kind, offset in self.doc.unclosed:
            line = self.doc.line_of(offset)
            end = offset + len(self.doc.line_text(offset))
            if kind == "fence":
                self.add(
                    "error", "GEN-02", offset, end,
                    f"The code fence on line {line} is not closed. The linter did not check the text after it.",
                    "Close the code fence.",
                )
            elif kind == "ignore":
                self.add(
                    "error", "GEN-02", offset, end,
                    f"The marker ctw-ignore-start on line {line} has no ctw-ignore-end. "
                    "The linter did not check the text after it.",
                    "Add <!-- ctw-ignore-end --> after the example.",
                )
            else:
                self.add(
                    "warning", "GEN-02", offset, end,
                    f"The HTML comment on line {line} is not closed. A Markdown viewer does not show the text after it.",
                    "Add --> at the end of the comment.",
                )

    def _check_word_lists(self, mode: str) -> None:
        text = self.doc.words
        lower = text.lower()
        for matcher in self.words_of_language.matchers:
            if mode not in matcher.modes:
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
                if matcher.rule == "VOC-12" and lower[start:end] in PERSONAL_PRONOUNS and self._refers_to_named_person(start):
                    continue
                self.add(
                    matcher.severity,
                    matcher.rule,
                    start,
                    end,
                    f"Word list: {matcher.label}",
                    matcher.suggestion,
                )

    def _person_names(self) -> set[str]:
        """VOC-12: words that are names, for example "Leonard". A name has a capital letter at least once
        in the middle of a sentence and never a small letter in the document."""
        if self._names is None:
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
            self._names = names
        return self._names

    def _refers_to_named_person(self, start: int) -> bool:
        """VOC-12: a pronoun refers to a specific person if no role ("the user", "an engineer") comes before it
        in the same line or in the 300 characters before it, and a name is in that text or in the heading
        of the section."""
        text = self.doc.words
        line_start = text.rfind("\n", 0, start) + 1
        window = text[min(line_start, max(0, start - PERSON_WINDOW)) : start]
        if ROLE_RE.search(window):
            return False
        if self._headings is None:
            # The heading marks are masked in the words, so the headings come from the text.
            self._headings = [(m.start(), m.group(1)) for m in re.finditer(r"^[ \t]{0,3}#{1,6}[ \t]+(.+)$", self.doc.text, re.M)]
        index = bisect.bisect_right(self._headings, (start, "￿")) - 1
        if index >= 0:
            window += "\n" + self._headings[index][1]
        names = self._person_names()
        return any(match.group(0) in names for match in NAME_RE.finditer(window))

    def _check_spelling(self) -> None:
        variant = "US" if self.config["variant"] == "en-US" else "UK"
        for regex, right in self.words_of_language.spelling:
            for match in regex.finditer(self.doc.words):
                self.add("warning", "VOC-09", match.start(), match.end(), f"Spelling is not {variant}", right)

    def _check_abbreviations(self) -> None:
        text = self.doc.words
        defined: dict[str, int] = {}
        for match in re.finditer(r"\(([A-Z][A-Za-z0-9&-]*[A-Z0-9])s?\)", text):
            defined.setdefault(match.group(1), match.start())
        for match in re.finditer(r"(?<![\w-])([A-Z]{2,}[A-Z0-9&]*)s?\s+\((?=[a-z])", text):
            defined.setdefault(match.group(1), match.start())
        for match in re.finditer(r"(?<![\w&-])([A-Z][A-Z0-9&]*[A-Z0-9])\s+(?:means|stands for|is short for)\b", text):
            defined.setdefault(match.group(1), match.start())
        if self.language == "es":
            # "acuerdo de nivel de servicio (SLA, por sus siglas en inglés)", "SLA significa ..."
            for match in re.finditer(
                r"\(([A-ZÁÉÍÓÚÑ][\w&-]*[A-ZÁÉÍÓÚÑ0-9]),|(?<![\w&-])([A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ0-9&]*[A-ZÁÉÍÓÚÑ0-9])\s+"
                r"(?:significa|quiere decir|es la sigla de|\((?=[a-záéíóúñ]))", text
            ):
                defined.setdefault(match.group(1) or match.group(2), match.start())
        elif self.language == "de":
            # "Dienstgütevereinbarung (SLA, englisch für ...)", "SLA (Service-Level-Agreement)", "SLA steht für ..."
            for match in re.finditer(
                r"\(([A-ZÄÖÜ][\w&-]*[A-ZÄÖÜ0-9]),|(?<![\w&-])([A-ZÄÖÜ][A-ZÄÖÜ0-9&]*[A-ZÄÖÜ0-9])\s+"
                r"(?:bedeutet|steht für|ist die Abkürzung|\((?=[A-ZÄÖÜ]?[a-zäöüß]))", text
            ):
                defined.setdefault(match.group(1) or match.group(2), match.start())
        # A glossary table: the first cell of a row is the abbreviation, and the next cell starts with a word.
        for match in re.finditer(r"^\s*\|\s*[`*]*([A-Z][A-Za-z0-9&-]*[A-Z0-9])[`*]*\s*\|\s*[A-Za-z]", self.doc.text, re.M):
            defined.setdefault(match.group(1), match.start(1))
        reported: set[str] = set()
        capital = {"es": "A-ZÁÉÍÓÚÑÜ", "de": "A-ZÄÖÜ"}.get(self.language, "A-Z")
        # In German, an abbreviation is often the first part of a compound: "SLO-Wert".
        after = r"(?![\w&]|-(?![A-ZÄÖÜ][a-zäöüß]))" if self.language == "de" else r"(?![\w&-])"
        token_re = re.compile(
            rf"(?<![\w&-])([{capital}](?:[{capital}0-9&]|-(?=[{capital}0-9]))*[{capital}0-9])(?:s|'s)?{after}(?!\.[a-z]{{1,5}}\b)"
        )
        for match in token_re.finditer(text):
            token = match.group(1)
            if token in reported or sum(c.isupper() for c in token) < 2 or any(c.isdigit() for c in token):
                continue
            if token in self.words_of_language.not_abbreviations or ROMAN.match(token):
                continue
            reported.add(token)
            if self.words_of_language.strict_abbreviations:
                if token not in self.words_of_language.known:
                    self.add(
                        "error",
                        "VOC-10",
                        match.start(),
                        match.end(),
                        "Abbreviation is not in the project list of permitted abbreviations",
                        "Write the full term, or add the abbreviation to the project list.",
                    )
                continue
            if token in self.words_of_language.known:
                continue
            definition = defined.get(token)
            if definition is None or definition > match.end():
                self.add(
                    "warning",
                    "VOC-10",
                    match.start(),
                    match.end(),
                    "Abbreviation is not defined at first use, or the word is in uppercase for emphasis",
                    "Write the full term, then the abbreviation in parentheses. For a project term, add it to "
                    "\"extra_abbreviations\" in .controlled-writing.json. Do not use uppercase for emphasis.",
                )

    def _check_identifiers(self) -> None:
        pattern = self.config.get("identifier_pattern")
        if not pattern:
            return
        for match in re.finditer(pattern, self.doc.words):
            line_start = self.doc.line_starts[self.doc.line_of(match.start()) - 1]
            before = self.doc.words[line_start : match.start()]
            if before.count("(") > before.count(")"):
                continue
            self.add(
                "warning",
                "VOC-15",
                match.start(),
                match.end(),
                "Internal identifier in the text",
                "Say in words what it is. Put the identifier in a footnote or in parentheses.",
            )

    # ---- sentences and paragraphs ---------------------------------------------------------

    def _check_sentences(self, blocks: list[Block]) -> None:
        for block in blocks:
            if block.kind not in ("paragraph", "item"):
                continue
            original = self.doc.text[block.content_start : block.end].strip()
            plain = re.sub(r"^[*_]+|[*_]+$", "", original)
            risk = bool(RISK_RE.match(original))
            note = bool(NOTE_RE.match(original))
            spans = sentence_spans(self.doc, block)
            if block.kind == "paragraph" and len(spans) > 6:
                self.add(
                    "error",
                    "PAR-03",
                    spans[0][0],
                    spans[0][1],
                    f"Paragraph has {len(spans)} sentences (maximum 6)",
                    "Divide the paragraph at a change of subtopic, or make a list.",
                )
            for index, (start, end) in enumerate(spans):
                sentence = self.doc.length[start:end]
                analysis = re.sub(r"^\s*X\s+", "", sentence)
                instruction = (block.kind == "item" and block.ordered) or is_instruction(analysis, self.language)
                if note:
                    instruction = False
                short_limit, long_limit = limits(self.config.get("profile", "standard"), self.language)
                limit = short_limit if (instruction or risk) else long_limit
                kind = "an instruction" if instruction else ("a risk notice" if risk else "information text")
                outer, inner = split_parentheses(sentence)
                count = count_words(outer)
                if count > limit:
                    self.add(
                        "error",
                        "SEN-01",
                        start,
                        end,
                        f"Sentence has {count} words (maximum {limit} in {kind})",
                        "Divide the sentence. One fact or one action per sentence.",
                    )
                for part in inner:
                    if count_words(part) > limit:
                        self.add(
                            "error",
                            "SEN-01",
                            start,
                            end,
                            f"Text in parentheses has {count_words(part)} words (maximum {limit})",
                            "Write the text as a separate sentence.",
                        )
                if instruction:
                    self._check_instruction(analysis, start, end)
                if note and index == 0:
                    body = re.sub(rf"^\W*{NOTE_WORDS}\W*", "", plain)
                    required = {
                        "es": r"\b(debe|deben|tiene que|tienen que)\b", "de": r"\b(muss|müssen|musst|darf nicht|dürfen nicht)\b",
                    }.get(self.language, r"\b(must|do not)\b")
                    if is_instruction(body, self.language) or re.search(required, body):
                        self.add(
                            "warning",
                            "PRO-05",
                            start,
                            end,
                            "A note contains an instruction, a requirement, or a limit",
                            "Move it to a step, or use a risk notice.",
                        )
                if block.kind == "paragraph":
                    self._check_enumeration(sentence, start)

    def _check_instruction(self, sentence: str, start: int, end: int) -> None:
        if self.language == "es":
            self._check_spanish_instruction(sentence, start, end)
            return
        if self.language == "de":
            self._check_german_instruction(sentence, start, end)
            return
        verbs = "|".join(sorted(IMPERATIVE_VERBS))
        body = sentence.strip()
        command, has_condition = strip_conditions(body)
        first_space = command.find(" ")
        rest = command[first_space:] if first_space > 0 else ""
        second = re.search(
            rf"(?:,\s+(?:and\s+)?(?:then\s+)?|\s+and\s+(?:then\s+)?)({verbs})\s+(the|a|an|this|these|it|them|all|X)\b",
            rest,
            re.IGNORECASE,
        )
        if second:
            self.add(
                "warning",
                "SEN-02",
                start,
                end,
                "Instruction with more than one action",
                "Write one step for each action, unless the actions occur at the same time.",
            )
        if not has_condition:
            late = re.search(
                r"(?<!\bonly)\s(if|when|once|unless)\s(?!to\b)"
                r"|\s(before|after)\s+(you|they|we|the\s+\w+\s+(?:is|are|was|were|has|have))\b",
                body,
            )
            if late and late.start() > 0:
                self.add(
                    "warning",
                    "PRO-02",
                    start,
                    end,
                    f"Condition after the command (\"{late.group(1) or late.group(2)} ...\")",
                    "Put the condition first, then a comma, then the command.",
                )

    def _check_spanish_instruction(self, sentence: str, start: int, end: int) -> None:
        """SEN-02 and PRO-02 for a Spanish instruction."""
        body = sentence.strip()
        command, has_condition = strip_conditions(body, languages.CONDITION_STARTERS_ES)
        address = spanish_address(command)
        rest = command[command.find(" "):] if " " in command else ""
        for match in re.finditer(
            r"(?:,\s+(?:y\s+)?(?:después\s+|luego\s+)?|\s+y\s+(?:después\s+|luego\s+|a\s+continuación,?\s+)?)([^\W\d_]+)"
            r"\s+(?:el|la|los|las|un|una|su|sus|este|esta|estos|estas|todos|todas|X)\b",
            rest,
        ):
            if address and languages.verb_address(match.group(1)) == address:
                self.add(
                    "warning", "SEN-02", start, end, "Instruction with more than one action",
                    "Write one step for each action, unless the actions occur at the same time.",
                )
                break
        late = None if has_condition else languages.LATE_CONDITION_ES.search(body)
        if late and late.start() > 0:
            self.add(
                "warning", "PRO-02", start, end,
                f"Condition after the command (\"{late.group(1) or late.group(2)} ...\")",
                "Put the condition first, then a comma, then the command.",
            )

    def _check_spanish(self, blocks: list[Block]) -> None:
        """ESP-01: one form of address. ESP-02: opening question marks. ESP-03: separators in numbers."""
        found: dict[str, list[tuple[int, int]]] = {}
        for block in blocks:
            if block.kind not in ("paragraph", "item"):
                continue
            for start, end in sentence_spans(self.doc, block)[:1] if block.ordered else sentence_spans(self.doc, block):
                address = spanish_address(re.sub(r"^\s*X\s+", "", self.doc.length[start:end]))
                if address == "usted" or (address and block.kind == "item" and block.ordered):
                    found.setdefault(address, []).append((start, end))
        if len(found) > 1:
            main = max(found, key=lambda name: len(found[name]))
            for address, spans in found.items():
                if address != main:
                    self.add(
                        "warning", "ESP-01", *spans[0],
                        f"Instructions with two forms: \"{main}\" ({len(found[main])}) and \"{address}\" ({len(spans)})",
                        "Use one form in the full document. Default: the imperative for \"usted\" (\"Abra\").",
                    )
        text = self.doc.length
        for match in re.finditer(r"(?<=[\w)])\?", text):
            before = max(text.rfind(mark, 0, match.start()) for mark in ".!?\n")
            if "¿" not in text[before + 1 : match.start()]:
                self.add("error", "ESP-02", match.start(), match.end(), "Question without the opening mark \"¿\"", "Add \"¿\".")
        for match in re.finditer(r"(?<![\w.,-])(?<!versión )[1-9]\d{0,2}(?:(?:\.\d{3})+|(?:,\d{3})+)(?![\w]|[.,]\d)", self.doc.words):
            self.add(
                "warning", "ESP-03", match.start(), match.end(), "Point or comma between the thousands",
                "Write a space: \"30 000\". For four digits, write no space: \"1800\". If it is a decimal number, keep it.",
            )

    def _check_german_instruction(self, sentence: str, start: int, end: int) -> None:
        """SEN-02 and PRO-02 for a German instruction."""
        command, has_condition = languages.german_command(sentence)
        address = languages.german_address(command)
        if address is None:
            return  # A statement in a numbered list
        if languages.has_second_action(command, address):
            self.add(
                "warning", "SEN-02", start, end, "Instruction with more than one action",
                "Write one step for each action, unless the actions occur at the same time.",
            )
        late = None if has_condition else languages.LATE_CONDITION_DE.search(sentence)
        if late:
            self.add(
                "warning", "PRO-02", start, end, f"Condition after the command (\"{late.group(1)} ...\")",
                "Put the condition first, then a comma, then the command.",
            )

    def _check_german(self, blocks: list[Block]) -> None:
        """DEU-01: one form of address. DEU-03: separators in numbers. The word lists check DEU-02."""
        found: dict[str, list[tuple[int, int]]] = {}
        for block in blocks:
            if block.kind not in ("paragraph", "item"):
                continue
            for index, (start, end) in enumerate(sentence_spans(self.doc, block)):
                address = languages.german_address(re.sub(r"^\s*X\s+", "", self.doc.length[start:end]))
                if address == "Sie" or (address and block.ordered and index == 0):
                    found.setdefault(address, []).append((start, end))
                elif languages.DU_PRONOUN_RE.search(self.doc.words[start:end]):
                    found.setdefault("du", []).append((start, end))
        if len(found) > 1:
            main = max(found, key=lambda name: len(found[name]))
            for address, spans in found.items():
                if address != main:
                    self.add(
                        "warning", "DEU-01", *spans[0],
                        f"Instructions with two forms: \"{main}\" ({len(found[main])}) and \"{address}\" ({len(spans)})",
                        "Use one form in the full document. Default: the imperative with \"Sie\" (\"Öffnen Sie\").",
                    )
        text = self.doc.words
        for match in re.finditer(r"(?<![\w.,-])[1-9]\d{0,2}(?:,\d{3})+(?![\w]|[.,]\d)", text):
            self.add(
                "warning", "DEU-03", match.start(), match.end(), "Comma before three digits",
                "In German, the comma is the decimal sign. Write a space for the thousands: \"30 000\". If it is a decimal number, keep it.",
            )
        unit = r"\s?(?:%|(?:Prozent|[KMGT]i?B|[KMG]?Hz|ms|s|min|h|mm|cm|m|km|kg|g|Euro|EUR|Sekunden|Minuten|Stunden|Tage|Mal)\b|°C|€)"
        for match in re.finditer(rf"(?<![\w.,-])\d+\.(?:\d{{1,2}}|\d{{4,}}|(?<=\b0\.)\d{{3}})(?={unit})", text):
            self.add(
                "warning", "DEU-03", match.start(), match.end(), "Point as the decimal sign",
                "Write a comma: \"99,9 %\". For readers in Switzerland, the point is correct.",
            )
        points = list(re.finditer(r"(?<![\w.,-])(?<!Version )[1-9]\d{0,2}(?:\.\d{3})+(?![\w]|\.\d)", text))
        spaces = list(re.finditer("(?<![\\w.,-])[1-9]\\d{0,2}(?:[ \u00a0\u202f]\\d{3})+(?![\\w]|[.]\\d)", text))
        if points and spaces:
            fewer, more = sorted((points, spaces), key=len)
            self.add(
                "warning", "DEU-03", fewer[0].start(), fewer[0].end(),
                f"Two separators of thousands: \"{more[0].group(0)}\" and \"{fewer[0].group(0)}\"",
                "Use one separator in the full document. Default: a space.",
            )

    def _check_enumeration(self, sentence: str, start: int) -> None:
        # The rule starts at three items. The linter reports four or more items to limit noise.
        if self.language == "es":  # No comma before "y": "a, b, c y d"
            item = r"[\w-]+(?:\s+[\w-]+){0,3}"
            match = re.search(rf"(?:\b{item},\s+){{2,}}{item}\s+(?:y|e|o|u)\s+[\w-]+", sentence)
        elif self.language == "de":  # An item is a noun with an optional article and adjective. A comma also separates clauses.
            item = r"(?:(?:der|die|das|den|dem|eine?[nmr]?|[a-zäöüß]+e[nmrs]?)\s+){0,2}[A-ZÄÖÜ][\w-]+"
            match = re.search(rf"(?:\b{item},\s+){{2,}}{item}\s+(?:und|oder|sowie)\s+{item}", sentence)
        else:
            match = re.search(r"(?:\b[\w-]+(?:\s+[\w-]+){0,3},\s+){3,}(?:and|or)\s+[\w-]+", sentence)
        if match and "X" not in match.group(0).split():
            self.add(
                "warning",
                "LST-01",
                start + match.start(),
                start + match.end(),
                "Series of four or more items in a sentence",
                "Use a vertical list.",
            )

    # ---- headings, lists, footnotes, formatting ---------------------------------------------

    def _check_headings(self, blocks: list[Block], faq_offset: int) -> None:
        headings = [b for b in blocks if b.kind == "heading" and not b.quoted]
        level_one = [h for h in headings if h.level == 1]
        terms_heading = {"es": languages.TERMS_HEADING_ES, "de": languages.TERMS_HEADING_DE}.get(self.language, TERMS_HEADING)
        answer_heading = {"es": languages.ANSWER_HEADING_ES, "de": languages.ANSWER_HEADING_DE}.get(self.language, ANSWER_HEADING)
        for heading in level_one[1:]:
            self.add("warning", "SLP-20", heading.start, heading.end, "More than one level-1 heading", "Use one title.")
        previous = 0
        for heading in headings:
            text = self.doc.text[heading.content_start : heading.end].strip().rstrip("#").strip()
            if previous and heading.level > previous + 1:
                self.add(
                    "warning",
                    "SLP-20",
                    heading.start,
                    heading.end,
                    f"Heading level {heading.level} after level {previous}",
                    "Do not skip heading levels.",
                )
            previous = heading.level
            if (
                heading.level >= 2
                and terms_heading.search(text)
                and any(answer_heading.search(self.doc.text[h.content_start : h.end]) for h in headings if h.start > heading.start)
            ):
                self.add(
                    "warning",
                    "AID-01",
                    heading.start,
                    heading.end,
                    "Terms section before the answer or the key facts",
                    "Put the answer or the key facts first. Move the terms after them, or to the end.",
                )
            if text.endswith(":"):
                self.add("warning", "SLP-20", heading.start, heading.end, "Heading ends with a colon", "Remove the colon.")
            if text.endswith("?") and heading.start < faq_offset:
                self.add(
                    "warning",
                    "SLP-20",
                    heading.start,
                    heading.end,
                    "Question as a heading outside an FAQ",
                    "Use a noun phrase or a verb phrase.",
                )
            if self.config.get("heading_case") == "sentence" and self._is_title_case(text, self.language):
                self.add(
                    "warning",
                    "SLP-19",
                    heading.start,
                    heading.end,
                    "Heading in title case",
                    "Use sentence case, unless the project uses title case.",
                )

    @staticmethod
    def _is_title_case(text: str, language: str = "en") -> bool:
        clean = re.sub(r"`[^`]*`|\[[^\]]*\]\([^)]*\)|\([^)]*\)", " ", text)
        if language == "de":  # All nouns have a capital letter. A capital article or preposition in the heading shows title case.
            return any(
                word[:1].isupper() and not word.isupper() and word.lower() in languages.SMALL_WORDS_DE
                for word in re.findall(r"(?<=[^\W\d_]\s)[^\W\d_]+", clean)
            )
        small_words = languages.SMALL_WORDS_ES if language == "es" else SMALL_WORDS
        words = [w.strip(".,:;!?\"'*") for w in clean.split()]
        words = [w for w in words if w and w[0].isalpha()]
        significant = [w for w in words[1:] if w.lower() not in small_words and not w.isupper()]
        if len(significant) < 2:
            return False
        return all(w[0].isupper() for w in significant)

    def _check_lists(self, blocks: list[Block]) -> None:
        groups: dict[int, list[Block]] = {}
        for block in blocks:
            if block.kind == "item":
                groups.setdefault(block.group, []).append(block)
        for group_id, items in groups.items():
            indents = sorted({item.indent for item in items})
            top = indents[0]
            levels = {indent: level for level, indent in enumerate(indents)}
            if len(indents) > 2:
                deep = next(item for item in items if levels[item.indent] >= 2)
                self.add("warning", "LST-05", deep.start, deep.end, "List with more than one sub-level", "Divide the list or use a table.")
            top_items = [item for item in items if item.indent == top]
            first = items[0]
            # A numbered list that starts after 1 continues a list that a notice or a code block interrupted.
            continuation = first.ordered and first.number > 1
            if len(top_items) == 1 and len(items) == 1 and not continuation:
                self.add("warning", "SLP-20", items[0].start, items[0].end, "List with one item", "Write a sentence.")
            first = items[0]
            index = blocks.index(first)
            previous = blocks[index - 1] if index > 0 else None
            # The linter reports a list with no introduction, or with a broken one. The review checks the colon.
            lead_ok = False
            if previous is not None:
                previous_text = self.doc.text[previous.content_start : previous.end].strip()
                ending = self.doc.text[previous.start : previous.end].rstrip().rstrip("*_`")
                if previous.kind in ("heading", "item"):
                    lead_ok = True
                elif RISK_RE.match(previous_text):
                    lead_ok = True
                elif previous.kind == "paragraph":
                    lead_ok = bool(re.search(r"[.:!?)\"]$", ending))
            if not lead_ok and first.indent == top and not continuation:
                self.add(
                    "warning",
                    "LST-02",
                    first.start,
                    first.end,
                    "List without a lead-in sentence",
                    "Write a complete lead-in sentence that ends with a colon.",
                )
            for item in items:
                content = self.doc.text[item.content_start : item.end]
                # The length view replaces inline code with "X", so an item that ends with code is not reported.
                stripped = self.doc.length[item.content_start : item.end].rstrip()
                bad_end = {"es": r"(,|;|\by|\bo)$", "de": r"(,|;|\bund|\boder)$"}.get(self.language, r"(,|;|\band|\bor)$")
                if re.search(bad_end, stripped):
                    self.add(
                        "warning",
                        "LST-03",
                        item.start,
                        item.end,
                        "List item ends with a comma, a semicolon, or a conjunction" if self.language != "en"
                        else "List item ends with a comma, a semicolon, \"and\", or \"or\"",
                        "Remove it. End an item with a period only if it is a full sentence.",
                    )
                if re.match(r"\*\*[^*\n]+?:\*\*|\*\*[^*\n]+?\*\*\s*:", content.strip()):
                    self.add(
                        "warning",
                        "SLP-20",
                        item.start,
                        item.end,
                        "List item starts with a bold label",
                        "Use a paragraph for reasoning or a table for comparison. Definitions are permitted.",
                    )

    def _check_footnotes(self) -> None:
        text = self.doc.base
        definitions = {m.group(1): m.start() for m in re.finditer(FOOTNOTE_DEFINITION, text, re.M)}
        markers: dict[str, int] = {}
        for match in re.finditer(r"\[\^([^\]\s]+)\](?!:)", text):
            if self.doc.in_quote(match.start()):
                continue
            markers.setdefault(match.group(1), match.start())
        for name, offset in markers.items():
            if name not in definitions:
                self.add("error", "REF-02", offset, offset + len(name) + 3, f"Footnote [^{name}] has no definition", "Add the footnote.")
        for name, offset in definitions.items():
            if name not in markers:
                self.add("error", "REF-02", offset, offset + len(name) + 4, f"Footnote [^{name}] has no marker in the text", "Add the marker or remove the footnote.")

    def _check_bold(self, blocks: list[Block]) -> None:
        severity = self.config.get("bold_in_sentence", "warning")
        if severity == "off":
            return
        for block in blocks:
            if block.kind not in ("paragraph", "item"):
                continue
            segment = self.doc.base[block.content_start : block.end]
            for match in re.finditer(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1", segment):
                if not segment[: match.start()].strip(" >"):
                    continue
                if self.doc.in_quote(block.content_start + match.start()):
                    continue
                label = match.group(2).strip().rstrip(":")
                if label.upper() in SIGNAL_WORDS:
                    continue
                before = segment[max(0, match.start() - 30) : match.start()]
                after = segment[match.end() : match.end() + 20]
                if self.language == "es" and languages.UI_BEFORE_ES.search(before):
                    continue
                if self.language == "de" and (languages.UI_BEFORE_DE.search(before) or languages.UI_AFTER_DE.match(after)):
                    continue
                if UI_BEFORE.search(before) or UI_AFTER.match(after):
                    continue
                start = block.content_start + match.start()
                self.add(
                    severity,
                    "SLP-19",
                    start,
                    start + len(match.group(0)),
                    "Bold text inside a sentence",
                    "Use bold only for UI labels and signal words. Not for emphasis.",
                )

    def _check_tables(self, blocks: list[Block]) -> None:
        """TBL-01: long table cells. SLP-19: more than one bold value in a table row."""
        limit = limits(self.config.get("profile", "standard"), self.language)[1]
        for block in blocks:
            if block.kind != "table":
                continue
            first = self.doc.line_of(block.start) - 1
            last = self.doc.line_of(block.end) - 1
            for number in range(first, last + 1):
                start = self.doc.line_starts[number]
                end = self.doc.line_starts[number + 1] - 1 if number + 1 < len(self.doc.line_starts) else len(self.doc.text)
                base_line = self.doc.base[start:end]
                rest = QUOTE_PREFIX_RE.sub("", base_line)
                if TABLE_SEPARATOR_RE.match(rest) and "-" in rest:
                    continue
                pipes = [start + i for i, char in enumerate(base_line) if char == "|" and (i == 0 or base_line[i - 1] != "\\")]
                for left, right in zip(pipes, pipes[1:]):
                    words = count_words(strip_references(self.doc.length[left + 1 : right]))
                    if words > limit:
                        self.add(
                            "warning",
                            "TBL-01",
                            left + 1,
                            right,
                            f"Table cell has {words} words (maximum {limit})",
                            "Keep a short value in the cell. Move a long list or an explanation under the table, "
                            "to a footnote, or to more rows.",
                        )
                bold = list(re.finditer(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1", base_line))
                if len(bold) > 1:
                    self.add(
                        "warning",
                        "SLP-19",
                        start + bold[1].start(),
                        start + bold[1].end(),
                        f"Table row has {len(bold)} bold values",
                        "Bold only the key value of a row in a key-facts table (AID-01).",
                    )

    def _check_characters(self, blocks: list[Block], faq_offset: int) -> None:
        text = self.doc.length
        headings = [(b.start, b.end) for b in blocks if b.kind == "heading"]

        def in_heading(offset: int) -> bool:
            return any(start <= offset < end for start, end in headings)

        for match in re.finditer(r"!", text):
            before = text[match.start() - 1] if match.start() else ""
            if before.isalpha() and ord(before) > 0x024F:
                continue  # Text in another script, for example the page title "С Днем Прогресса!", stays as it is.
            self.add("error", "SLP-11", match.start(), match.end(), "Exclamation mark", "Use a period.")
        for match in re.finditer(r";", text):
            self.add("error", "PUN-01", match.start(), match.end(), "Semicolon", "Write two sentences or a list.")
        for match in re.finditer(r"\?", text):
            if match.start() >= faq_offset or in_heading(match.start()):
                continue
            self.add("warning", "SLP-07", match.start(), match.end(), "Question in the text", "Write the answer as a statement.")
        for match in re.finditer("—|(?<=\\s)--(?=\\s)", text):
            self.add("warning", "SLP-11", match.start(), match.end(), "Em dash", "Use a period, a colon, or parentheses.")
        if self.language == "de":  # "10–20" is a range. A dash with spaces divides a sentence.
            for match in re.finditer(r"(?<=[^\s|])\s–\s(?=[^\s|])", text):
                self.add("warning", "SLP-11", match.start(), match.end(), "Dash in a sentence", "Use a period, a colon, or parentheses.")
        for match in re.finditer("\\.\\.\\.|…", text):
            self.add("warning", "SLP-11", match.start(), match.end(), "Ellipsis", "Delete it. Give the full information.")
        emoji = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿️]")
        for match in emoji.finditer(self.doc.base):
            self.add("error", "SLP-19", match.start(), match.end(), "Emoji or decorative symbol", "Delete it.")
        for match in re.finditer("[←-⇿]", self.doc.base):
            self.add("warning", "SLP-19", match.start(), match.end(), "Arrow symbol", "Use words, or \">\" in a menu path.")
        lines_with_curly: set[int] = set()
        for match in re.finditer("[“”‘’]", self.doc.base):
            line = self.doc.line_of(match.start())
            if self.language == "de" and "„" in self.doc.base[self.doc.line_starts[line - 1] : match.start()] and match.group(0) == "“":
                continue  # „A“ is correct in German.
            if line in lines_with_curly:
                continue
            lines_with_curly.add(line)
            self.add("warning", "SLP-19", match.start(), match.end(), "Curly quotation mark or apostrophe",
                     {"es": "Use « » or straight quotation marks.", "de": "Use „ “ or straight quotation marks."}.get(
                         self.language, "Use straight quotation marks."))

    # ---- Mermaid diagrams -------------------------------------------------------------------

    def _check_mermaid(self) -> None:
        for block in mermaid_blocks(self.doc.text):
            start = self.doc.line_starts[block.line - 1]
            if any(a <= start < b for a, b in self.doc.ignore_spans):
                continue
            body = [
                (self.doc.line_starts[line.number - 1] + line.column, line.text)
                for line in block.diagram
                if line.text.strip() and not line.text.strip().startswith("%%")
            ]
            if not body:
                self.add("error", "AID-08", start, start + 3, "Empty Mermaid block", "Add the diagram or remove the block.")
                continue
            offset, first = body[0]
            words = first.split()
            kind = words[0] if words else ""
            if kind not in MERMAID_TYPES:
                self.add(
                    "error",
                    "AID-08",
                    offset,
                    offset + len(first),
                    f"Unknown Mermaid diagram type \"{kind}\"",
                    "Start with a diagram type, for example \"flowchart LR\" or \"sequenceDiagram\".",
                )
                continue
            errors_before = sum(1 for f in self.findings if f.severity == "error")
            if kind in ("flowchart", "graph"):
                if len(words) > 1 and words[1] not in FLOW_DIRECTIONS:
                    self.add("error", "AID-08", offset, offset + len(first), f"Unknown flowchart direction \"{words[1]}\"", "Use TB, TD, BT, RL, or LR.")
                self._check_flowchart(start, body[1:], words[1] if len(words) > 1 else "TD")
            elif kind == "sequenceDiagram":
                participants = sequence_participants([line for _, line in body[1:]])
                if len(participants) > MAX_SEQUENCE_PARTICIPANTS:
                    self.add(
                        "warning",
                        "AID-08",
                        start,
                        start + 3,
                        f"Sequence diagram has {len(participants)} participants (maximum {MAX_SEQUENCE_PARTICIPANTS})",
                        "Each participant is a column, and the diagram gets wide. Divide the events into two diagrams.",
                    )
            elif kind in ("classDiagram", "stateDiagram", "stateDiagram-v2"):
                text = "\n".join(re.sub(r"\"[^\"\n]*\"", "", line) for _, line in body)
                if text.count("{") != text.count("}"):
                    self.add("error", "AID-08", offset, offset + len(first), "Braces { } are not balanced in the diagram", "Close each block with \"}\".")
            errors_now = sum(1 for f in self.findings if f.severity == "error")
            if self.config.get("_mermaid") == "mmdc" and errors_now == errors_before:
                self._check_mermaid_cli(start, [line.text for line in block.lines])

    def _check_flowchart(self, start: int, lines: list[tuple[int, str]], direction: str = "TD") -> None:
        nodes: set[str] = set()
        links = 0
        pairs: list[tuple[str, str]] = []
        referenced: list[str] = []  # Labels with a reference, for example "mother of (F189)"
        open_subgraphs: list[int] = []
        for offset, raw in lines:
            line = raw.rstrip()
            stripped = line.strip()
            first = stripped.split()[0] if stripped else ""
            if first == "end" and stripped == "end":
                if open_subgraphs:
                    open_subgraphs.pop()
                else:
                    self.add("error", "AID-08", offset, offset + len(line), "\"end\" without \"subgraph\"", "Remove the line or add the subgraph.")
                continue
            if first == "subgraph":
                open_subgraphs.append(offset)
            if first in ("classDef", "class", "style", "linkStyle", "click", "direction"):
                continue
            referenced.extend(self._check_edge_labels(offset, line))
            # Edge labels between pipes are not node labels.
            line = re.sub(r"\|[^|\n]*\|", lambda m: " " * len(m.group(0)), line)
            problem, spans, ids = self._flowchart_labels(line)
            if problem:
                severity, message, suggestion = problem
                self.add(severity, "AID-08", offset, offset + len(raw.rstrip()), message, suggestion)
                if severity == "error":
                    continue
            referenced.extend(line[a:b].strip() for a, b in spans if has_label_reference(line[a:b], bare=False))
            if first == "subgraph":
                continue
            rest = list(line)
            for a, b in spans:
                for index in range(a, b):
                    rest[index] = " "
            remainder = re.sub(r":::[\w-]+", " ", "".join(rest))
            remainder = EDGE_TEXT_RE.sub(" --> ", remainder)
            remainder = re.sub(r"\"[^\"]*\"", " ", remainder)
            links += count_links(remainder)
            pairs += link_pairs(remainder)
            for word in re.findall(r"(?<![\w-])[A-Za-z0-9_]+(?![\w])", remainder):
                if word not in FLOW_KEYWORDS and word not in FLOW_DIRECTIONS:
                    nodes.add(word)
            nodes.update(ids)
        for offset in open_subgraphs:
            self.add("error", "AID-08", offset, offset + 8, "\"subgraph\" without \"end\"", "Add a line \"end\" after the nodes of the subgraph.")
        if len(nodes) > MAX_DIAGRAM_NODES:
            self.add(
                "warning",
                "AID-08",
                start,
                start + 3,
                f"Flowchart has {len(nodes)} nodes (maximum {MAX_DIAGRAM_NODES})",
                "Divide the diagram by the question that it answers. Do not delete or merge items only to meet the limit.",
            )
        chain = longest_chain(pairs) if direction in ("LR", "RL") else 0
        if chain > MAX_BOXES_IN_ROW:
            self.add(
                "warning",
                "AID-08",
                start,
                start + 3,
                f"Flowchart {direction} has a chain of {chain} boxes in one row (maximum {MAX_BOXES_IN_ROW})",
                "Each box is about 200 px wide. The diagram is wider than the page, and the reader sees small text. "
                "Draw the chain top-down (flowchart TD). For events in time, use a timeline.",
            )
        if referenced:
            self.add(
                "warning",
                "AID-08",
                start,
                start + 3,
                f"Diagram has {len(referenced)} labels with a reference, for example \"{referenced[0]}\"",
                "The reader does not know what the reference is. Remove the references from the diagram. "
                "Give them in the text before the diagram or in a line \"Facts:\" under the diagram.",
            )
        if nodes and links >= MIN_LINKS_FOR_DENSITY and links > MAX_LINKS_PER_NODE * len(nodes):
            self.add(
                "warning",
                "AID-08",
                start,
                start + 3,
                f"Flowchart has {links} links for {len(nodes)} nodes (maximum {MAX_LINKS_PER_NODE} for each node)",
                "The lines will cross. For relations, use one star diagram for each main person and a table for the other relations. "
                "For a process, divide it into stages.",
            )

    def _check_edge_labels(self, offset: int, line: str) -> list[str]:
        """AID-08: long edge labels make a diagram wide. Return the labels that have a reference such as "F189"."""
        labels = [match.group(1) for match in re.finditer(r"\|([^|\n]*)\|", line)]
        for match in EDGE_TEXT_RE.finditer(re.sub(r"\|[^|\n]*\|", " ", line)):
            labels.append(re.sub(r"^(?:--|==|-\.)\s*|\s*(?:-->|---|==>|===|\.->|-\.-|--[ox]|==[ox])$", "", match.group(0)))
        referenced = []
        for label in labels:
            text = label.strip().strip('"')
            if has_label_reference(text):
                referenced.append(text)
            words = count_words(strip_references(text))
            if words > MAX_EDGE_LABEL_WORDS:
                self.add(
                    "warning",
                    "AID-08",
                    offset,
                    offset + len(line),
                    f"Edge label has {words} words (maximum {MAX_EDGE_LABEL_WORDS})",
                    "Shorten the label. Put the details in the text or in a table under the diagram.",
                )
        return referenced

    @staticmethod
    def _flowchart_labels(line: str) -> tuple[tuple[str, str, str] | None, list[tuple[int, int]], set[str]]:
        """Parse the node labels of one flowchart line. Return the first problem, the label spans, and the node IDs."""
        spans: list[tuple[int, int]] = []
        ids: set[str] = set()
        warning = None
        position = 0
        while True:
            match = NODE_OPEN_RE.search(line, position)
            if not match:
                break
            opener = match.group(2)
            closers = NODE_CLOSE[opener]
            inner = match.end()
            ids.add(match.group(1))
            if inner < len(line) and line[inner] == '"':
                end_quote = line.find('"', inner + 1)
                if end_quote < 0:
                    return ("error", "Quotation mark in a label is not closed", "Close the label with a quotation mark."), spans, ids
                after = line[end_quote + 1 :].lstrip(" ")
                closer = next((c for c in closers if after.startswith(c)), None)
                if closer is None:
                    return (
                        ("error", "Text after the quoted label, or the bracket of the node is not closed",
                         f"Write the full label in quotation marks, then \"{closers[0]}\"."),
                        spans,
                        ids,
                    )
                end = line.index(closer, end_quote + 1) + len(closer)
                spans.append((match.start(2), end))
                position = end
                continue
            found = [(line.find(c, inner), c) for c in closers if line.find(c, inner) >= 0]
            if not found:
                return ("error", f"Bracket \"{opener}\" of the node is not closed", f"Close the label with \"{closers[0]}\"."), spans, ids
            close_at, closer = min(found)
            content = line[inner:close_at]
            if re.search(r"[()\"\[\]{}]", content):
                return (
                    ("error", "Label with brackets or quotation marks is not in quotation marks",
                     "Put the label in quotation marks: A[\"Start (step 1)\"]. Use #quot; for a quotation mark."),
                    spans,
                    ids,
                )
            if ":" in content and warning is None:
                warning = ("warning", "Label with a colon is not in quotation marks", "Put the label in quotation marks: A[\"Note: text\"].")
            spans.append((match.start(2), close_at + len(closer)))
            position = close_at + len(closer)
        stack = []
        pairs = {")": "(", "]": "[", "}": "{"}
        rest = list(line)
        for a, b in spans:
            for index in range(a, b):
                rest[index] = " "
        for char in re.sub(r"\"[^\"]*\"", "", "".join(rest)):
            if char in "([{":
                stack.append(char)
            elif char in ")]}":
                if not stack or stack.pop() != pairs[char]:
                    return ("error", "Brackets are not balanced in the line", "Close each bracket, or put the label in quotation marks."), spans, ids
        if stack:
            return ("error", "Brackets are not balanced in the line", "Close each bracket, or put the label in quotation marks."), spans, ids
        return warning, spans, ids

    def _check_mermaid_cli(self, start: int, lines: list[str]) -> None:
        executable = shutil.which("mmdc")
        if executable is None:
            raise UsageError("--mermaid mmdc: the Mermaid CLI (mmdc) is not on the PATH")
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "diagram.mmd"
            source.write_text("\n".join(lines) + "\n", encoding="utf-8")
            try:
                result = subprocess.run(
                    [executable, "-i", str(source), "-o", str(Path(directory) / "diagram.svg"), "-q"],
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise UsageError(f"--mermaid mmdc: the Mermaid CLI did not run: {exc}") from exc
        if result.returncode != 0:
            detail = next((line.strip() for line in (result.stderr or result.stdout).splitlines() if line.strip()), "parse error")
            self.add("error", "AID-08", start, start + 3, f"Mermaid CLI cannot parse the diagram: {detail[:120]}", "Correct the diagram syntax.")


# --------------------------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------------------------




def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check English, Spanish, and German documents against the controlled-technical-writing rules.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Exit codes: 0 = no errors, 1 = errors, 2 = incorrect command, file, or configuration.",
    )
    parser.add_argument("files", nargs="*", type=Path, help="Markdown or text files, or directories")
    parser.add_argument("--mode", choices=["standard", "specification"], help="default: standard")
    parser.add_argument(
        "--profile",
        choices=sorted(PROFILE_LIMITS),
        help="standard (default): 25/30 words, relaxed grammar rules; strict: 20/25 words, all rules. "
        "For Spanish: 28/33 and 22/28 words. German has the English limits",
    )
    parser.add_argument(
        "--language", choices=["auto", *languages.LANGUAGES], default="auto",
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
    args = parser.parse_args(argv)

    use_utf8_output()

    all_findings: list[Finding] = []
    configs: dict[Path | None, tuple[dict, Lexicon]] = {}
    checked = 0
    excluded = 0
    found_languages: dict[str, str] = {}
    try:
        if not args.files and not args.changed_since:
            raise UsageError("give a file, a directory, or --changed-since REF")
        if args.config and not args.config.is_file():
            raise UsageError(f"configuration not found: {args.config}")
        if args.changed_since:
            for limit in args.files:
                if not limit.exists():
                    raise UsageError(f"file not found: {limit}")
            files = changed_files(args.changed_since)
            if args.files:
                files = [path for path in files if inside(path, args.files)]
        else:
            files = expand(args.files)
        counts = read_baseline(args.baseline) if args.baseline else {}
        for path in files:
            config_path = args.config if args.config else find_config(path.resolve())
            if config_path not in configs:
                config = load_config(config_path)
                if args.profile:
                    config["profile"] = args.profile
                configs[config_path] = (config, Lexicon(config))
            config, lexicon = configs[config_path]
            rules = exclude_rules(config)
            if rules and config_path is not None:
                try:
                    relative = path.resolve().relative_to(config_path.resolve().parent).as_posix()
                except ValueError:
                    relative = None
                if relative is not None and is_excluded(relative, rules):
                    excluded += 1
                    continue
            run_config = dict(config)
            run_config["_mode_from_cli"] = args.mode is not None
            run_config["_mermaid"] = args.mermaid
            run_config["_language_from_cli"] = None if args.language == "auto" else args.language
            mode = args.mode or config.get("mode") or "standard"
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                text = path.read_text(encoding="utf-8", errors="replace")
            linter = Linter(lexicon, run_config, mode)
            all_findings += linter.run(display_path(path), text)
            found_languages[display_path(path)] = linter.language
            checked += 1
    except UsageError as exc:
        print(f"lint_text.py: {exc}", file=sys.stderr)
        return 2
    except re.error as exc:
        print(f"lint_text.py: a word-list pattern does not compile: {exc}", file=sys.stderr)
        return 2

    if args.write_baseline:
        try:
            write_baseline(args.write_baseline, all_findings)
        except OSError as exc:
            print(f"lint_text.py: cannot write baseline {args.write_baseline}: {exc}", file=sys.stderr)
            return 2
        print(f"Wrote {len(all_findings)} finding(s) of {checked} file(s) to {args.write_baseline}.")
        return 0

    hidden = 0
    if args.baseline:
        all_findings, hidden = apply_baseline(all_findings, counts)
    if args.errors_only:
        all_findings = [f for f in all_findings if f.severity == "error"]
    errors = sum(1 for f in all_findings if f.severity == "error")
    warnings = sum(1 for f in all_findings if f.severity == "warning")
    notes = []
    for code in languages.LANGUAGES[1:]:
        count = sum(language == code for language in found_languages.values())
        if count:
            notes.append(f"{count} in {languages.LANGUAGE_NAMES[code]}")
    if hidden:
        notes.append(f"{hidden} hidden by the baseline")
    if excluded:
        notes.append(f"{excluded} file(s) excluded")
    summary = f"{errors} error(s), {warnings} warning(s) in {checked} file(s)."
    if notes:
        summary = summary[:-1] + f" ({', '.join(notes)})."
    if args.format == "json":
        print(
            json.dumps(
                {
                    "errors": errors,
                    "warnings": warnings,
                    "files": checked,
                    "excluded_files": excluded,
                    "languages": found_languages,
                    "hidden_by_baseline": hidden,
                    "findings": [f.as_dict() for f in all_findings],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        output = format_github(all_findings) if args.format == "github" else format_text(all_findings)
        if output:
            print(output)
        print(summary)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
