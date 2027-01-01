"""The linter: it finds the language and the mode of a document, and runs all rules."""

from __future__ import annotations

import re
from pathlib import Path

from ctw.languages import ALL, by_code, document_language
from ctw.lint.diagrams import check_mermaid
from ctw.lint.lexicon import Lexicon
from ctw.lint.page import LintOptions, Page
from ctw.lint.report import Finding
from ctw.lint.sentences import check_sentences
from ctw.lint.structure import check_footnotes, check_headings, check_lists, check_tables
from ctw.lint.typography import check_bold, check_characters
from ctw.lint.words import check_abbreviations, check_identifiers, check_spelling, check_unclosed, check_word_lists
from ctw.markdown import Block, Document, parse_blocks

MODE_MARKER_RE = re.compile(r"<!--\s*ctw-mode:\s*(standard|specification)\s*-->")
FAQ_RE = re.compile("|".join(language.lint.faq_words for language in ALL), re.IGNORECASE)
SEVERITY_RANK = {"error": 2, "warning": 1}


def check_language(page: Page) -> None:
    """The rules that only the language of the document has."""
    if page.language.lint.check_document:
        page.language.lint.check_document(page)


# The order decides the order of two findings with the same line, column, and rule.
RULES = (
    check_unclosed,
    check_word_lists,
    check_spelling,
    check_abbreviations,
    check_identifiers,
    check_sentences,
    check_headings,
    check_lists,
    check_footnotes,
    check_bold,
    check_tables,
    check_characters,
    check_language,
    check_mermaid,
)


class Linter:
    """Checks documents with the same configuration. After run(), "language" is the language of the last document."""

    language: str = "en"

    def __init__(self, lexicon: Lexicon, config: dict, mode: str, options: LintOptions = LintOptions()) -> None:
        self.lexicon = lexicon
        self.config = config
        self.mode = mode
        self.options = options

    def run(self, path: Path | str, text: str) -> list[Finding]:
        page = self.read(path, text)
        for rule in RULES:
            rule(page)
        self.language = page.language.code
        return sorted_findings(page.findings)

    def read(self, path: Path | str, text: str) -> Page:
        doc = Document(text.replace("\r\n", "\n").replace("\r", "\n"))
        marker = None if self.options.mode_is_fixed else MODE_MARKER_RE.search(doc.text)
        language = by_code(document_language(doc.text, self.options.language, self.config.get("language")))
        if language.lint.mask_length:
            doc.length = language.lint.mask_length(doc.length)
        blocks = parse_blocks(doc)
        return Page(
            path=str(path),
            doc=doc,
            blocks=blocks,
            config=self.config,
            options=self.options,
            mode=marker.group(1) if marker else self.mode,
            language=language,
            words=self.lexicon.for_language(language.code),
            faq_offset=faq_offset(doc, blocks),
        )


def faq_offset(doc: Document, blocks: list[Block]) -> int:
    for block in blocks:
        if block.kind == "heading":
            if FAQ_RE.search(doc.text[block.content_start : block.end]):
                return block.start
    return len(doc.text) + 1


def sorted_findings(findings: list[Finding]) -> list[Finding]:
    """The findings in the order of the document, without repeated findings and covered matches of the word lists."""
    words = [f for f in findings if f.word_list]
    kept: list[Finding] = []
    # A match is dropped only if a kept match contains it fully and has the same or a higher severity.
    for finding in sorted(words, key=lambda f: (-(f.end - f.start), -SEVERITY_RANK[f.severity])):
        covered = any(
            k.start <= finding.start and finding.end <= k.end and SEVERITY_RANK[k.severity] >= SEVERITY_RANK[finding.severity]
            for k in kept
        )
        if not covered:
            kept.append(finding)
    result = kept + [f for f in findings if not f.word_list]
    result.sort(key=lambda f: (f.line, f.column, f.rule))
    unique = []
    seen = set()
    for finding in result:
        key = (finding.line, finding.column, finding.rule, finding.message)
        if key not in seen:
            seen.add(key)
            unique.append(finding)
    return unique
