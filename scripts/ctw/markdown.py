"""The structure of a Markdown text that all scripts use."""

from __future__ import annotations

import bisect
import re
from collections.abc import Sequence
from dataclasses import dataclass

# The indentation and the marks of a quotation, the marks of the fence, and the text after them.
FENCE_RE = re.compile(r"^[\s>]*(`{3,}|~{3,})\s*(.*?)\s*$")
FENCE_INFO_RE = re.compile(r"[\w-]*")
QUOTE_PREFIX_RE = re.compile(r"^(\s*>\s?)+")
HEADING_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
LIST_RE = re.compile(r"^(\s*)([-*+]|\d+[.)])(\s+)(\[[ xX]\]\s+)?")
TABLE_RE = re.compile(r"^\s*\|")
TABLE_SEPARATOR_RE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")
FOOTNOTE_DEFINITION = r"^(?:\s*>\s?)*\s{0,3}\[\^([^\]\s]+)\]:.*$"
IGNORE_START_RE = re.compile(r"<!--\s*ctw-ignore-start\s*-->")
IGNORE_END_RE = re.compile(r"<!--\s*ctw-ignore-end\s*-->")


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


def opening_inside(lines: Sequence[str], fence: Fence) -> int | None:
    """The index of the first line in a closed code block that looks like the opening fence of another block.

    Then the writer probably forgot the closing fence. An example with a code block needs a longer fence."""
    marks = FENCE_RE.match(lines[fence.first]).group(1)
    for index in range(fence.first + 1, fence.last or fence.first):
        match = FENCE_RE.match(lines[index])
        if match and match.group(1)[0] == marks[0] and len(match.group(1)) >= len(marks) and "`" not in match.group(2):
            return index
    return None


@dataclass
class Block:
    kind: str  # paragraph, item, heading, table
    start: int
    end: int
    line: int
    indent: int = 0
    ordered: bool = False
    level: int = 0
    content_start: int = 0
    group: int = -1
    quoted: bool = False
    number: int = 0


def blank(chars: list[str], start: int, end: int) -> None:
    for index in range(start, end):
        if chars[index] != "\n":
            chars[index] = " "


def tokenize(chars: list[str], start: int, end: int) -> None:
    blank(chars, start, end)
    for index in range(start, end):
        if chars[index] != "\n":
            chars[index] = "X"
            break


class Document:
    """The original text and three views with the same length.

    base:   code, comments, front matter, HTML, images, and URLs removed. Markup is kept.
    words:  base, also without quoted text, bold text, footnotes, and Markdown markers.
    length: like words, but each removed quotation, bold span, code span, and URL is the one-letter word "X".
    """

    def __init__(self, text: str) -> None:
        self.text = text
        self.line_starts = [0] + [match.end() for match in re.finditer("\n", text)]
        base = list(text)
        # Blocks that are opened but not closed: (kind, offset of the opening). Kinds: fence, ignore, comment.
        self.unclosed: list[tuple[str, int]] = []
        # Blocks that the closing fence of the next block closes: (offset of the opening, offset of the next opening).
        self.joined_fences: list[tuple[int, int]] = []
        # Spans between ctw-ignore-start and ctw-ignore-end (or the end of the text).
        self.ignore_spans: list[tuple[int, int]] = []
        self._mask_front_matter(base)
        self._mask_fences(base)
        base_text = "".join(base)
        self._mask_comments(base, base_text)
        base_text = "".join(base)

        code_spans = [m.span() for m in re.finditer(r"(`+)[^\n]+?\1", base_text)]
        for start, end in code_spans:
            blank(base, start, end)
        base_text = "".join(base)
        url_spans = []
        for regex in (
            re.compile(r"!\[[^\]\n]*\]\([^)\n]*\)"),
            re.compile(r"^\s{0,3}\[(?!\^)[^\]\n]+\]:\s+\S+.*$", re.M),
            re.compile(r"</?[A-Za-z][^>\n]*>"),
            re.compile(r"&(?:[A-Za-z]+|#\d+);"),
        ):
            for match in regex.finditer(base_text):
                blank(base, match.start(), match.end())
            base_text = "".join(base)
        for match in re.finditer(r"\[([^\]\n]*)\]\(([^)\n]*)\)", base_text):
            blank(base, match.start(), match.start() + 1)
            blank(base, match.end(1), match.end())
        base_text = "".join(base)
        for match in re.finditer(r"\[([^\]\n]+)\]\[[^\]\n]*\]", base_text):
            blank(base, match.start(), match.start() + 1)
            blank(base, match.end(1), match.end())
        base_text = "".join(base)
        # URLs with any scheme, for example https://, s3://, or repo:// evidence links.
        for match in re.finditer(r"\b[a-zA-Z][a-zA-Z0-9+.-]*://[^\s)>\]]+", base_text):
            url_spans.append(match.span())
            blank(base, match.start(), match.end())
        self.base = "".join(base)

        words = list(self.base)
        length = list(self.base)
        for start, end in code_spans + url_spans:
            tokenize(length, start, end)
        self.quote_spans: list[tuple[int, int]] = []
        for kind, regex in (
            ("bold", re.compile(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1")),
            ("quote", re.compile(r"\"[^\"\n]{1,300}\"")),
            ("quote", re.compile("“[^”\n]{1,300}”")),
            ("quote", re.compile("„[^“”\n]{1,300}[“”]")),
            # Spanish and Swiss texts write «A», German texts »A«. The first sign of the text shows the form.
            ("quote", re.compile("»[^«\n]{1,300}«" if re.match("[^«»]*»", self.base) else "«[^»\n]{1,300}»")),
        ):
            for match in regex.finditer(self.base):
                if words[match.start()] == " ":
                    continue
                if kind == "quote":
                    self.quote_spans.append(match.span())
                blank(words, match.start(), match.end())
                tokenize(length, match.start(), match.end())
                if kind == "quote" and match.group(0)[-2] in ".!?":
                    length[match.end() - 1] = "."
        self.footnote_definition_lines: set[int] = set()
        for match in re.finditer(FOOTNOTE_DEFINITION, self.base, re.M):
            self.footnote_definition_lines.add(self.line_of(match.start()))
            blank(words, match.start(), match.end())
            blank(length, match.start(), match.end())
        for match in re.finditer(r"\[\^[^\]\s]+\](?!:)", self.base):
            blank(words, match.start(), match.end())
            blank(length, match.start(), match.end())
        self._mask_markers(words, length)
        self.words = "".join(words)
        self.length = "".join(length)

    def _mask_front_matter(self, chars: list[str]) -> None:
        match = re.match(r"---\n.*?\n---[ \t]*(\n|\Z)", self.text, re.S)
        if match:
            blank(chars, 0, match.end())

    def _mask_fences(self, chars: list[str]) -> None:
        lines = self.text.split("\n")
        for index in fenced_lines(lines):
            blank(chars, self.line_starts[index], self.line_starts[index] + len(lines[index]))

        def offset_of(index: int) -> int:
            return self.line_starts[index] + len(lines[index]) - len(lines[index].lstrip(" \t>"))

        for fence in fences(lines):
            if fence.last is None:
                self.unclosed.append(("fence", offset_of(fence.first)))
                continue
            inside = opening_inside(lines, fence)
            if inside is not None:
                self.joined_fences.append((offset_of(fence.first), offset_of(inside)))

    def _mask_comments(self, chars: list[str], text: str) -> None:
        """Blank the ignored spans and the HTML comments. A marker inside inline code is not a marker."""
        code = [m.span() for m in re.finditer(r"(`+)[^\n]+?\1", text)]

        def in_code(offset: int) -> bool:
            return any(start <= offset < end for start, end in code)

        position = 0
        while match := IGNORE_START_RE.search(text, position):
            if in_code(match.start()):
                position = match.end()
                continue
            end = IGNORE_END_RE.search(text, match.end())
            while end and in_code(end.start()):
                end = IGNORE_END_RE.search(text, end.end())
            if end is None:
                self.unclosed.append(("ignore", match.start()))
                self.ignore_spans.append((match.start(), len(text)))
                break
            self.ignore_spans.append((match.start(), end.end()))
            position = end.end()
        for start, end in self.ignore_spans:
            blank(chars, start, end)
        text = "".join(chars)
        position = 0
        while (start := text.find("<!--", position)) >= 0:
            if in_code(start):
                position = start + 4
                continue
            end = text.find("-->", start + 4)
            if end < 0:
                # A Markdown viewer hides the rest of the file. The linter checks it.
                self.unclosed.append(("comment", start))
                break
            blank(chars, start, end + 3)
            position = end + 3

    def _mask_markers(self, words: list[str], length: list[str]) -> None:
        for number, start in enumerate(self.line_starts):
            end = self.line_starts[number + 1] - 1 if number + 1 < len(self.line_starts) else len(self.text)
            line = self.base[start:end]
            offset = 0
            quote = QUOTE_PREFIX_RE.match(line)
            if quote:
                offset = quote.end()
            rest = line[offset:]
            if TABLE_SEPARATOR_RE.match(rest) and "-" in rest:
                blank(words, start, end)
                blank(length, start, end)
                continue
            heading = HEADING_RE.match(rest)
            item = LIST_RE.match(rest)
            if heading:
                offset += rest.index(heading.group(1)) + len(heading.group(1))
            elif item:
                offset += item.end()
            blank(words, start, start + offset)
            blank(length, start, start + offset)
            if TABLE_RE.match(rest):
                for index in range(start, end):
                    if self.base[index] == "|":
                        words[index] = " "
                        length[index] = " "

    def in_quote(self, offset: int) -> bool:
        return any(start <= offset < end for start, end in self.quote_spans)

    def line_of(self, offset: int) -> int:
        return bisect.bisect_right(self.line_starts, offset)

    def line_text(self, offset: int) -> str:
        number = self.line_of(offset) - 1
        end = self.line_starts[number + 1] - 1 if number + 1 < len(self.line_starts) else len(self.text)
        return " ".join(self.text[self.line_starts[number] : end].split())

    def column_of(self, offset: int) -> int:
        return offset - self.line_starts[self.line_of(offset) - 1] + 1

    def snippet(self, start: int, end: int, limit: int = 60) -> str:
        text = " ".join(self.text[start:end].split())
        return text if len(text) <= limit else text[: limit - 3] + "..."


def parse_blocks(doc: Document) -> list[Block]:
    blocks: list[Block] = []
    current: Block | None = None
    group = -1
    last_item_group_open = False
    lines = doc.text.split("\n")
    for number, raw in enumerate(lines):
        start = doc.line_starts[number]
        end = start + len(raw)
        base_line = doc.base[start:end]
        line_number = number + 1
        if not base_line.strip() or line_number in doc.footnote_definition_lines:
            current = None
            continue
        quote = QUOTE_PREFIX_RE.match(base_line)
        offset = quote.end() if quote else 0
        rest = base_line[offset:]
        if not rest.strip():
            current = None
            continue
        heading = HEADING_RE.match(rest)
        item = LIST_RE.match(rest)
        if heading:
            current = None
            last_item_group_open = False
            content = start + offset + rest.index(heading.group(1)) + len(heading.group(1))
            blocks.append(
                Block(
                    "heading",
                    start,
                    end,
                    line_number,
                    level=len(heading.group(1)),
                    content_start=content,
                    quoted=bool(quote),
                )
            )
            continue
        if TABLE_RE.match(rest):
            last_item_group_open = False
            if current is not None and current.kind == "table":
                current.end = end
            else:
                current = Block("table", start, end, line_number)
                blocks.append(current)
            continue
        if item:
            if not last_item_group_open:
                group += 1
            last_item_group_open = True
            indent = len(item.group(1).replace("\t", "    "))
            current = Block(
                "item",
                start,
                end,
                line_number,
                indent=indent,
                ordered=item.group(2)[0].isdigit(),
                number=int(re.match(r"\d+", item.group(2)).group()) if item.group(2)[0].isdigit() else 0,
                content_start=start + offset + item.end(),
                group=group,
            )
            blocks.append(current)
            continue
        if current is not None and current.kind in ("paragraph", "item"):
            current.end = end
            continue
        indented = len(rest) - len(rest.lstrip(" "))
        if last_item_group_open and indented >= 2 and blocks and blocks[-1].kind in ("item", "paragraph"):
            current = Block("paragraph", start, end, line_number, indent=indented, content_start=start + offset)
            blocks.append(current)
            continue
        last_item_group_open = False
        current = Block("paragraph", start, end, line_number, content_start=start + offset + indented)
        blocks.append(current)
    return blocks


def sentence_spans(doc: Document, block: Block) -> list[tuple[int, int]]:
    segment = doc.length[block.start : block.end]
    raw = []
    for match in re.finditer(r"(?:[^.!?]|[.!?](?!\s|$))+(?:[.!?]+|$)", segment):
        text = match.group(0)
        if not re.search(r"\w", text):
            continue
        left = len(text) - len(text.lstrip())
        raw.append((block.start + match.start() + left, block.start + match.end()))
    return raw
