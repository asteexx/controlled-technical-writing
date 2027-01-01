"""The rules for bold text and characters."""

from __future__ import annotations

import re

import languages
from ctw.lint.page import Page

SIGNAL_WORDS = {"WARNING", "CAUTION", "DANGER", "NOTE", "IMPORTANT", "NOTICE", "TIP"} | languages.SIGNAL_WORDS_ES | languages.SIGNAL_WORDS_DE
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


def check_bold(page: Page) -> None:
    severity = page.config.get("bold_in_sentence", "warning")
    if severity == "off":
        return
    for block in page.blocks:
        if block.kind not in ("paragraph", "item"):
            continue
        segment = page.doc.base[block.content_start : block.end]
        for match in re.finditer(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1", segment):
            if not segment[: match.start()].strip(" >"):
                continue
            if page.doc.in_quote(block.content_start + match.start()):
                continue
            label = match.group(2).strip().rstrip(":")
            if label.upper() in SIGNAL_WORDS:
                continue
            before = segment[max(0, match.start() - 30) : match.start()]
            after = segment[match.end() : match.end() + 20]
            if page.language == "es" and languages.UI_BEFORE_ES.search(before):
                continue
            if page.language == "de" and (languages.UI_BEFORE_DE.search(before) or languages.UI_AFTER_DE.match(after)):
                continue
            if UI_BEFORE.search(before) or UI_AFTER.match(after):
                continue
            start = block.content_start + match.start()
            page.add(
                severity,
                "SLP-19",
                start,
                start + len(match.group(0)),
                "Bold text inside a sentence",
                "Use bold only for UI labels and signal words. Not for emphasis.",
            )


def check_characters(page: Page) -> None:
    text = page.doc.length
    headings = [(b.start, b.end) for b in page.blocks if b.kind == "heading"]

    def in_heading(offset: int) -> bool:
        return any(start <= offset < end for start, end in headings)

    for match in re.finditer(r"!", text):
        before = text[match.start() - 1] if match.start() else ""
        if before.isalpha() and ord(before) > 0x024F:
            continue  # Text in another script, for example the page title "С Днем Прогресса!", stays as it is.
        page.add("error", "SLP-11", match.start(), match.end(), "Exclamation mark", "Use a period.")
    for match in re.finditer(r";", text):
        page.add("error", "PUN-01", match.start(), match.end(), "Semicolon", "Write two sentences or a list.")
    for match in re.finditer(r"\?", text):
        if match.start() >= page.faq_offset or in_heading(match.start()):
            continue
        page.add("warning", "SLP-07", match.start(), match.end(), "Question in the text", "Write the answer as a statement.")
    for match in re.finditer("—|(?<=\\s)--(?=\\s)", text):
        page.add("warning", "SLP-11", match.start(), match.end(), "Em dash", "Use a period, a colon, or parentheses.")
    if page.language == "de":  # "10–20" is a range. A dash with spaces divides a sentence.
        for match in re.finditer(r"(?<=[^\s|])\s–\s(?=[^\s|])", text):
            page.add("warning", "SLP-11", match.start(), match.end(), "Dash in a sentence", "Use a period, a colon, or parentheses.")
    for match in re.finditer("\\.\\.\\.|…", text):
        page.add("warning", "SLP-11", match.start(), match.end(), "Ellipsis", "Delete it. Give the full information.")
    emoji = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿️]")
    for match in emoji.finditer(page.doc.base):
        page.add("error", "SLP-19", match.start(), match.end(), "Emoji or decorative symbol", "Delete it.")
    for match in re.finditer("[←-⇿]", page.doc.base):
        page.add("warning", "SLP-19", match.start(), match.end(), "Arrow symbol", "Use words, or \">\" in a menu path.")
    lines_with_curly: set[int] = set()
    for match in re.finditer("[“”‘’]", page.doc.base):
        line = page.doc.line_of(match.start())
        if page.language == "de" and "„" in page.doc.base[page.doc.line_starts[line - 1] : match.start()] and match.group(0) == "“":
            continue  # „A“ is correct in German.
        if line in lines_with_curly:
            continue
        lines_with_curly.add(line)
        page.add("warning", "SLP-19", match.start(), match.end(), "Curly quotation mark or apostrophe",
                 {"es": "Use « » or straight quotation marks.", "de": "Use „ “ or straight quotation marks."}.get(
                     page.language, "Use straight quotation marks."))
