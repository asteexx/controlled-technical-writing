"""The rules for headings, lists, footnotes, and tables."""

from __future__ import annotations

import re

from ctw.lint.page import Page
from ctw.lint.sentences import RISK_RE
from ctw.markdown import FOOTNOTE_DEFINITION, QUOTE_PREFIX_RE, TABLE_SEPARATOR_RE, Block
from ctw.wordcount import count_words, strip_references


def check_headings(page: Page) -> None:
    headings = [b for b in page.blocks if b.kind == "heading" and not b.quoted]
    level_one = [h for h in headings if h.level == 1]
    language = page.language.lint
    for heading in level_one[1:]:
        page.add("warning", "SLP-20", heading.start, heading.end, "More than one level-1 heading", "Use one title.")
    previous = 0
    for heading in headings:
        text = page.doc.text[heading.content_start : heading.end].strip().rstrip("#").strip()
        if previous and heading.level > previous + 1:
            page.add(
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
            and language.terms_heading.search(text)
            and any(language.answer_heading.search(page.doc.text[h.content_start : h.end]) for h in headings if h.start > heading.start)
        ):
            page.add(
                "warning",
                "AID-01",
                heading.start,
                heading.end,
                "Terms section before the answer or the key facts",
                "Put the answer or the key facts first. Move the terms after them, or to the end.",
            )
        if text.endswith(":"):
            page.add("warning", "SLP-20", heading.start, heading.end, "Heading ends with a colon", "Remove the colon.")
        if text.endswith("?") and heading.start < page.faq_offset:
            page.add(
                "warning",
                "SLP-20",
                heading.start,
                heading.end,
                "Question as a heading outside an FAQ",
                "Use a noun phrase or a verb phrase.",
            )
        if page.config.get("heading_case") == "sentence" and language.is_title_case(text):
            page.add(
                "warning",
                "SLP-19",
                heading.start,
                heading.end,
                "Heading in title case",
                "Use sentence case, unless the project uses title case.",
            )


def check_lists(page: Page) -> None:
    groups: dict[int, list[Block]] = {}
    for block in page.blocks:
        if block.kind == "item":
            groups.setdefault(block.group, []).append(block)
    for items in groups.values():
        indents = sorted({item.indent for item in items})
        top = indents[0]
        levels = {indent: level for level, indent in enumerate(indents)}
        if len(indents) > 2:
            deep = next(item for item in items if levels[item.indent] >= 2)
            page.add("warning", "LST-05", deep.start, deep.end, "List with more than one sub-level", "Divide the list or use a table.")
        top_items = [item for item in items if item.indent == top]
        first = items[0]
        # A numbered list that starts after 1 continues a list that a notice or a code block interrupted.
        continuation = first.ordered and first.number > 1
        if len(top_items) == 1 and len(items) == 1 and not continuation:
            page.add("warning", "SLP-20", items[0].start, items[0].end, "List with one item", "Write a sentence.")
        if first.indent == top and not continuation and not has_lead_in(page, first):
            page.add(
                "warning",
                "LST-02",
                first.start,
                first.end,
                "List without a lead-in sentence",
                "Write a complete lead-in sentence that ends with a colon.",
            )
        for item in items:
            check_list_item(page, item)


def has_lead_in(page: Page, first: Block) -> bool:
    """False for a list with no introduction, or with a broken one. The review checks the colon."""
    index = page.blocks.index(first)
    if index == 0:
        return False
    previous = page.blocks[index - 1]
    if previous.kind in ("heading", "item") or RISK_RE.match(page.doc.text[previous.content_start : previous.end].strip()):
        return True
    ending = page.doc.text[previous.start : previous.end].rstrip().rstrip("*_`")
    return previous.kind == "paragraph" and bool(re.search(r"[.:!?)\"]$", ending))


def check_list_item(page: Page, item: Block) -> None:
    content = page.doc.text[item.content_start : item.end]
    # The length view replaces inline code with "X", so an item that ends with code is not reported.
    stripped = page.doc.length[item.content_start : item.end].rstrip()
    if page.language.lint.list_item_end.search(stripped):
        page.add(
            "warning",
            "LST-03",
            item.start,
            item.end,
            page.language.lint.list_item_end_message,
            "Remove it. End an item with a period only if it is a full sentence.",
        )
    if re.match(r"\*\*[^*\n]+?:\*\*|\*\*[^*\n]+?\*\*\s*:", content.strip()):
        page.add(
            "warning",
            "SLP-20",
            item.start,
            item.end,
            "List item starts with a bold label",
            "Use a paragraph for reasoning or a table for comparison. Definitions are permitted.",
        )


def check_footnotes(page: Page) -> None:
    text = page.doc.base
    definitions = {m.group(1): m.start() for m in re.finditer(FOOTNOTE_DEFINITION, text, re.M)}
    markers: dict[str, int] = {}
    for match in re.finditer(r"\[\^([^\]\s]+)\](?!:)", text):
        if page.doc.in_quote(match.start()):
            continue
        markers.setdefault(match.group(1), match.start())
    for name, offset in markers.items():
        if name not in definitions:
            page.add("error", "REF-02", offset, offset + len(name) + 3, f"Footnote [^{name}] has no definition", "Add the footnote.")
    for name, offset in definitions.items():
        if name not in markers:
            page.add("error", "REF-02", offset, offset + len(name) + 4, f"Footnote [^{name}] has no marker in the text", "Add the marker or remove the footnote.")


def check_tables(page: Page) -> None:
    """TBL-01: long table cells. SLP-19: more than one bold value in a table row."""
    limit = page.limits[1]
    for block in page.blocks:
        if block.kind != "table":
            continue
        first = page.doc.line_of(block.start) - 1
        last = page.doc.line_of(block.end) - 1
        for number in range(first, last + 1):
            start = page.doc.line_starts[number]
            end = page.doc.line_starts[number + 1] - 1 if number + 1 < len(page.doc.line_starts) else len(page.doc.text)
            base_line = page.doc.base[start:end]
            rest = QUOTE_PREFIX_RE.sub("", base_line)
            if TABLE_SEPARATOR_RE.match(rest) and "-" in rest:
                continue
            pipes = [start + i for i, char in enumerate(base_line) if char == "|" and (i == 0 or base_line[i - 1] != "\\")]
            for left, right in zip(pipes, pipes[1:]):
                words = count_words(strip_references(page.doc.length[left + 1 : right]))
                if words > limit:
                    page.add(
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
                page.add(
                    "warning",
                    "SLP-19",
                    start + bold[1].start(),
                    start + bold[1].end(),
                    f"Table row has {len(bold)} bold values",
                    "Bold only the key value of a row in a key-facts table (AID-01).",
                )
