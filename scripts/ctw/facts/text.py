"""A text in the forms that the fact check searches."""

from __future__ import annotations

import re

from ctw.languages import by_code, detect_language
from ctw.markdown import QUOTE_PREFIX_RE, fenced_lines, fences

LIST_MARKER_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?")


def blank(text: str, start: int, end: int) -> str:
    return text[:start] + re.sub(r"[^\n]", " ", text[start:end]) + text[end:]


def line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


class Text:
    """A Markdown or plain text, with the code blocks separated from the prose."""

    def __init__(self, raw: str, language: str | None = None) -> None:
        text = raw.replace("\r\n", "\n").replace("\r", "\n")
        self.raw = text
        self.language = language or detect_language(text)
        self.code_lines: list[tuple[int, str]] = []
        prose_lines = []
        lines = text.split("\n")
        code = fenced_lines(lines)
        # The fences and the lines of a diagram are not facts.
        skipped = {index for fence in fences(lines) for index in (fence.first, fence.last)}
        for fence in fences(lines):
            if fence.info == "mermaid":
                skipped.update(range(fence.first, len(lines) if fence.last is None else fence.last))
        for index, line in enumerate(lines):
            if index in code:
                body = QUOTE_PREFIX_RE.sub("", line).strip()
                if index not in skipped and re.search(r"[A-Za-z0-9]", body) and not re.match(r"(#|//|--\s)", body):
                    self.code_lines.append((index + 1, body))
                prose_lines.append("")
                continue
            line = QUOTE_PREFIX_RE.sub(lambda m: " " * len(m.group(0)), line)
            prose_lines.append(LIST_MARKER_RE.sub(lambda m: " " * len(m.group(0)), line))
        prose = "\n".join(prose_lines)
        front = re.match(r"---\n.*?\n---[ \t]*(\n|\Z)", prose, re.S)
        if front:
            prose = blank(prose, 0, front.end())
        for match in re.finditer(r"<!--.*?-->", prose, re.S):
            prose = blank(prose, match.start(), match.end())
        normalize_prose = by_code(self.language).facts.normalize_prose
        if normalize_prose:
            prose, text = normalize_prose(prose), normalize_prose(text)
        self.prose = prose
        self.search = normalize(text)


def normalize(text: str) -> str:
    """Lowercase text without code marks, quotation marks, and repeated white space."""
    text = re.sub(r"[`\"“”‘’*]", " ", text.lower())
    text = text.replace("\\", "/")
    return " " + " ".join(text.split()) + " "


def contains(search: str, fragment: str) -> bool:
    needle = " ".join(normalize(fragment).split())
    if not needle:
        return True
    if "<" in needle and ">" in needle:
        parts = re.split(r"<[^<>]+>", needle)
        pattern = r"\S+".join(re.escape(part) for part in parts)
        return re.search(pattern, search) is not None
    return re.search(r"(?<![\w.-])" + re.escape(needle) + r"(?![\w-])", search) is not None
