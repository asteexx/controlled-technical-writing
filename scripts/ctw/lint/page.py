"""The document that the rules of the linter check, and its findings."""

from __future__ import annotations

from dataclasses import dataclass, field

from ctw.languages.base import Language
from ctw.lint.lexicon import Lexicon
from ctw.lint.report import Finding
from ctw.markdown import Block, Document


@dataclass(frozen=True)
class LintOptions:
    """The options of the command that decide before the document and the configuration."""

    mode_is_fixed: bool = False  # --mode is given: the marker of the document does not change it.
    language: str | None = None  # --language. None: the marker, the configuration, or the words of the document.
    mermaid_cli: bool = False  # Parse each diagram with the Mermaid CLI too.


@dataclass
class Page:
    """What a rule gets. A rule is a function with a Page, and it adds its findings."""

    path: str
    doc: Document
    blocks: list[Block]
    config: dict
    options: LintOptions
    mode: str
    language: Language
    words: Lexicon  # The word lists of the language
    faq_offset: int  # The start of the heading "FAQ", or a number after the end of the text
    findings: list[Finding] = field(default_factory=list)

    @property
    def limits(self) -> tuple[int, int]:
        """Maximum words: in an instruction or a risk notice, and in other text."""
        return self.language.lint.limits[self.config.get("profile", "standard")]

    def add(
        self, severity: str, rule: str, start: int, end: int, message: str, suggestion: str = "", word_list: bool = False
    ) -> None:
        """Add a finding for the text from START to END, unless the project turned the rule off."""
        if rule in self.config.get("disable", []) or severity == "off":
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
                word_list=word_list,
            )
        )
