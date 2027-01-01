"""The structure of a Markdown text that all scripts use."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

# The indentation and the marks of a quotation, the marks of the fence, and the text after them.
FENCE_RE = re.compile(r"^[\s>]*(`{3,}|~{3,})\s*(.*?)\s*$")
FENCE_INFO_RE = re.compile(r"[\w-]*")
QUOTE_PREFIX_RE = re.compile(r"^(\s*>\s?)+")


@dataclass(frozen=True)
class Fence:
    """A code block between two fences. The indexes count from 0."""

    first: int  # The line with the opening fence
    last: int | None  # The line with the closing fence. None: the block is not closed.
    info: str  # The first word after the opening fence, in lowercase, for example "mermaid"


def fences(lines: Sequence[str]) -> list[Fence]:
    """The code blocks of a text, by the rules of CommonMark.

    The closing fence has the same mark, is not shorter than the opening fence, and has no text after it.
    Each indentation is permitted, because a code block can be in a list. The end of a quotation does not
    close the block: then the block is not closed, and the linter reports it.
    """
    found: list[Fence] = []
    first, mark, info = -1, "", ""
    for index, line in enumerate(lines):
        match = FENCE_RE.match(line)
        if not match:
            continue
        marks, rest = match.groups()
        if not mark:
            if marks[0] == "`" and "`" in rest:
                continue  # Inline code: ```x```
            first, mark, info = index, marks, FENCE_INFO_RE.match(rest).group(0).lower()
        elif marks[0] == mark[0] and len(marks) >= len(mark) and not rest:
            found.append(Fence(first, index, info))
            mark = ""
    if mark:
        found.append(Fence(first, None, info))
    return found


def fenced_lines(lines: Sequence[str]) -> set[int]:
    """The indexes of the lines in code blocks, with the fences. A block that is not closed goes to the end."""
    return {
        index for fence in fences(lines) for index in range(fence.first, len(lines) if fence.last is None else fence.last + 1)
    }
