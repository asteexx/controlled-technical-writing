"""Compare the sources with the document: invented, lost, and changed facts."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cached_property

from ctw.facts.ledger import Record, record_has
from ctw.facts.sentences import Sentence, split_sentences, support
from ctw.facts.text import Text, contains, line_of
from ctw.facts.tokens import Token, alternatives, extract_tokens, token_in
from ctw.languages import by_code, detect_language

SUPPORT_THRESHOLD = 0.5
# A condition and its action are one fact. They must have more support in one place of the sources.
CONDITION_THRESHOLD = 0.75
MIN_CONTENT_WORDS = 3
WINDOW = 1  # Number of source sentences before and after a sentence that give its context.
CONDITION_RE = re.compile(rf"^\W*({alternatives('condition_words')})\b", re.IGNORECASE)
RELATIVE_DATES = re.compile(rf"\b({alternatives('relative_dates')})\b", re.IGNORECASE)


@dataclass
class Finding:
    file: str
    line: int
    severity: str
    check: str
    message: str
    match: str = ""
    suggestion: str = ""

    def as_dict(self) -> dict:
        return {
            "file": self.file,
            "line": self.line,
            "severity": self.severity,
            "check": self.check,
            "message": self.message,
            "match": self.match,
            "suggestion": self.suggestion,
        }


@dataclass
class Comparison:
    """The texts and their values. Each check gets them and returns its findings."""

    output_name: str
    output: Text
    output_tokens: list[Token]
    sources: list[tuple[str, Text]]
    source_tokens: list[tuple[str, Token]]
    source_search: str
    records: list[Record]
    identifier_pattern: str | None

    @property
    def added(self) -> list[Record]:
        """Facts that are not in the sources: calculated, or from the user, or general knowledge."""
        return [r for r in self.records if r.status == "calculated" or r.source.lower() in ("user", "general")]

    @property
    def omitted(self) -> list[Record]:
        return [r for r in self.records if r.status == "omitted"]

    @cached_property
    def output_sentences(self) -> list[Sentence]:
        return split_sentences(self.output)

    @cached_property
    def source_sentences(self) -> list[tuple[str, list[Sentence]]]:
        return [(name, split_sentences(text)) for name, text in self.sources]

    def pool(self, sentences: list[Sentence], texts: list[Text]) -> set[str]:
        """All content words of the sentences, and of the code in the texts."""
        code = " ".join(line for text in texts for _, line in text.code_lines)
        return set().union(*(s.words for s in sentences), by_code(self.output.language).facts.content_words(code))


def check(
    sources: list[tuple[str, str]],
    output: tuple[str, str],
    records: list[Record] | None = None,
    identifier_pattern: str | None = None,
    sentences: bool = True,
    max_growth: float | None = None,
    language: str | None = None,
) -> list[Finding]:
    """Compare the texts. SOURCES and OUTPUT have the name and the text of a file."""
    comparable = same_language(sources, output, language)  # Else the words and the length are not comparable.
    source_texts = [(name, Text(raw)) for name, raw in sources]
    output_text = Text(output[1], language)
    comparison = Comparison(
        output_name=output[0],
        output=output_text,
        output_tokens=extract_tokens(output_text, identifier_pattern),
        sources=source_texts,
        source_tokens=[(name, token) for name, text in source_texts for token in extract_tokens(text, identifier_pattern)],
        source_search=" ".join(text.search for _, text in source_texts),
        records=records or [],
        identifier_pattern=identifier_pattern,
    )
    findings = length_findings(sources, output, max_growth) if comparable and max_growth is not None else []
    findings += ledger_findings(comparison) + invented_findings(comparison) + lost_findings(comparison)
    if comparable and sentences:
        findings += unsupported_findings(comparison) + lost_statement_findings(comparison)
    findings.sort(key=lambda f: (f.file, f.line, f.check))
    return findings


def length_findings(sources: list[tuple[str, str]], output: tuple[str, str], max_growth: float) -> list[Finding]:
    source_words, output_words = length_of(sources, output)
    if not source_words or output_words <= source_words * (1 + max_growth / 100):
        return []
    growth = 100 * (output_words - source_words) / source_words
    return [
        Finding(output[0], 1, "warning", "length",
                f"The output has {growth:+.0f} % words compared with the sources (maximum +{max_growth:g} %)",
                f"{source_words} words -> {output_words} words",
                "Make the text shorter: use a table for parallel facts, delete repeated labels and repeated "
                "summaries. Reader aids that add facts are permitted.")
    ]


def ledger_findings(c: Comparison) -> list[Finding]:
    """Records without a necessary field, and values of used facts that are not in the document."""
    findings = []
    for record in c.records:
        where = record.file or "ledger"
        if record.status == "calculated" and not record.basis:
            findings.append(
                Finding(where, record.index, "error", "ledger", f"Record {record.id} is calculated but has no basis",
                        record.text, "Add the field \"basis\": the facts and the calculation.")
            )
        if record.status == "omitted" and not record.reason:
            findings.append(
                Finding(where, record.index, "error", "ledger", f"Record {record.id} is omitted but has no reason",
                        record.text, "Add the field \"reason\".")
            )
        for value in record.values if record.status == "used" else []:
            if not value_in_output(c, value, record.language):
                findings.append(
                    Finding(where, record.index, "warning", "ledger", f"Record {record.id} is used, but its value is not in the output",
                            value, "Add the value to the document, or change the status to \"omitted\" with a reason.")
                )
    return findings


def value_in_output(c: Comparison, value: str, language: str) -> bool:
    if contains(c.output.search, value):
        return True
    tokens = [t for t in extract_tokens(Text(value, language), c.identifier_pattern) if not t.hidden]
    return bool(tokens) and all(token_in(t, c.output_tokens, c.output.search) for t in tokens)


def invented_findings(c: Comparison) -> list[Finding]:
    """Values of the document that are not in the sources."""
    findings = []
    all_source_tokens = [token for _, token in c.source_tokens]
    relative = [
        f"\"{match.group(0)}\" ({name}:{line_of(text.raw, match.start())})"
        for name, text in c.sources for match in RELATIVE_DATES.finditer(text.raw)
    ]
    reported: set[str] = set()
    for token in c.output_tokens:
        identity = f"{token.kind}:{token.key}"
        if token.hidden or identity in reported:
            continue
        if token_in(token, all_source_tokens, c.source_search) or any(record_has(record, token) for record in c.added):
            continue
        reported.add(identity)
        suggestion = "If you calculated the value, add a \"calculated\" record with the basis. Else, remove the value or give its source."
        if token.kind == "date" and relative:
            suggestion = f"The source has a relative date: {', '.join(relative[:3])}. Make sure that the date is correct. " + suggestion
        findings.append(
            Finding(c.output_name, token.line, "warning", "invented", f"{token.kind.capitalize()} is not in the sources",
                    token.text, suggestion)
        )
    return findings


def lost_findings(c: Comparison) -> list[Finding]:
    """Values of the sources that are not in the document."""
    findings = []
    reported: set[str] = set()
    for name, token in c.source_tokens:
        identity = f"{token.kind}:{token.key}"
        if token.hidden or identity in reported:
            continue
        if token_in(token, c.output_tokens, c.output.search) or any(record_has(record, token) for record in c.omitted):
            continue
        reported.add(identity)
        findings.append(
            Finding(name, token.line, "warning", "lost", f"{token.kind.capitalize()} of the source is not in the output",
                    token.text, "Use the fact, or add an \"omitted\" record with the reason.")
        )
    return findings


def unsupported_findings(c: Comparison) -> list[Finding]:
    """Sentences of the document whose words are not together in one place of a source."""
    findings = []
    source_pool = c.pool([s for _, sentences in c.source_sentences for s in sentences], [text for _, text in c.sources])
    windows = []
    for _, sentences in c.source_sentences:
        for index in range(len(sentences)):
            near = sentences[max(0, index - WINDOW) : index + WINDOW + 1]
            windows.append(set().union(*(sentence.words for sentence in near)))
    for sentence in c.output_sentences:
        if len(sentence.words) < MIN_CONTENT_WORDS:
            continue
        threshold = CONDITION_THRESHOLD if CONDITION_RE.match(sentence.text) else SUPPORT_THRESHOLD
        if max((support(sentence.words, window) for window in windows), default=0.0) >= threshold:
            continue
        if any(support(sentence.words, source_pool | r.words) >= threshold for r in c.added):
            continue
        missing = sorted(sentence.words - source_pool)
        findings.append(
            Finding(c.output_name, sentence.line, "warning", "unsupported",
                    f"Most content words are not in the sources ({len(missing)} of {len(sentence.words)})",
                    snippet(sentence.text),
                    "Make sure that the statement follows from the sources, or record it as \"general\" or \"calculated\".")
        )
    return findings


def lost_statement_findings(c: Comparison) -> list[Finding]:
    """Sentences of the sources whose words are not in the document."""
    findings = []
    output_pool = c.pool(c.output_sentences, [c.output])
    for name, sentences in c.source_sentences:
        for sentence in sentences:
            if len(sentence.words) < MIN_CONTENT_WORDS or support(sentence.words, output_pool) >= SUPPORT_THRESHOLD:
                continue
            if any(support(sentence.words, output_pool | r.words) >= SUPPORT_THRESHOLD for r in c.omitted):
                continue
            missing = sorted(sentence.words - output_pool)
            findings.append(
                Finding(name, sentence.line, "warning", "lost-statement",
                        f"Most content words are not in the output ({len(missing)} of {len(sentence.words)})",
                        snippet(sentence.text),
                        "Use the fact, or add an \"omitted\" record with the reason.")
            )
    return findings


def same_language(sources: list[tuple[str, str]], output: tuple[str, str], language: str | None = None) -> bool:
    """False if a source and the output have different languages."""
    target = language or detect_language(output[1])
    return all(detect_language(raw) == target for _, raw in sources)


def length_of(sources: list[tuple[str, str]], output: tuple[str, str]) -> tuple[int, int]:
    """Words of the prose and the tables, without code blocks and front matter."""
    def words(raw: str) -> int:
        return len(re.findall(r"[\w][\w'.-]*", Text(raw).prose))
    return sum(words(raw) for _, raw in sources), words(output[1])


def snippet(text: str, limit: int = 80) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 3] + "..."
