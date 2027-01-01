"""The sentences and the table rows of a text, with the words that carry their meaning."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ctw.facts.text import LIST_MARKER_RE, Text
from ctw.languages import ALL, by_code
from ctw.markdown import QUOTE_PREFIX_RE, TABLE_SEPARATOR_RE

HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s")
CAPITALS = "".join(language.lint.capitals for language in ALL)
SENTENCE_END_RE = re.compile(rf"(?<=[.!?])\s+(?=[{CAPITALS}¿¡«»„\"`(])")


@dataclass
class Sentence:
    line: int
    text: str
    words: set[str]


def split_sentences(text: Text) -> list[Sentence]:
    sentences: list[Sentence] = []
    content_words = by_code(text.language).facts.content_words
    table_header = True
    for number, raw in enumerate(text.prose.split("\n"), start=1):
        line = QUOTE_PREFIX_RE.sub("", raw).strip()
        if not line or HEADING_RE.match(line) or re.fullmatch(r"[-*_]{3,}", line):
            table_header = True
            continue
        if line.startswith("|"):
            if TABLE_SEPARATOR_RE.match(line):
                continue
            if table_header:
                table_header = False
                continue
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            row = " ".join(cell for cell in cells if cell)
            words = content_words(row)
            if words:
                sentences.append(Sentence(number, row, words))
            continue
        table_header = True
        line = LIST_MARKER_RE.sub("", line)
        line = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", line)
        for part in SENTENCE_END_RE.split(line):
            words = content_words(part)
            if words:
                sentences.append(Sentence(number, part.strip(), words))
    return sentences


def support(words: set[str], pool: set[str]) -> float:
    return len(words & pool) / len(words) if words else 1.0
