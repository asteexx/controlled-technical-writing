"""The Mermaid diagrams of a Markdown text."""

from __future__ import annotations

from dataclasses import dataclass

from ctw.markdown import QUOTE_PREFIX_RE, fences


@dataclass(frozen=True)
class DiagramLine:
    number: int  # The line of the document, from 1
    column: int  # The number of characters before the text: the marks of a quotation
    text: str


@dataclass(frozen=True)
class MermaidBlock:
    line: int  # The line of the opening fence, from 1
    lines: tuple[DiagramLine, ...]  # All lines between the fences
    diagram: tuple[DiagramLine, ...]  # The lines without the front matter. Empty: the front matter is not closed.


def mermaid_blocks(text: str) -> list[MermaidBlock]:
    """The closed code blocks with the language "mermaid", also in a quotation."""
    lines = text.split("\n")
    blocks = []
    for fence in fences(lines):
        if fence.info != "mermaid" or fence.last is None:
            continue
        body = []
        for index in range(fence.first + 1, fence.last):
            prefix = QUOTE_PREFIX_RE.match(lines[index])
            column = prefix.end() if prefix else 0
            body.append(DiagramLine(index + 1, column, lines[index][column:]))
        blocks.append(MermaidBlock(fence.first + 1, tuple(body), without_front_matter(tuple(body))))
    return blocks


def without_front_matter(lines: tuple[DiagramLine, ...]) -> tuple[DiagramLine, ...]:
    """Remove the configuration of the diagram: the lines from "---" to the next "---" before the diagram."""
    content = [index for index, line in enumerate(lines) if line.text.strip() and not line.text.strip().startswith("%%")]
    if not content or lines[content[0]].text.strip() != "---":
        return lines
    close = next((index for index in content[1:] if lines[index].text.strip() == "---"), None)
    return () if close is None else lines[close + 1 :]
