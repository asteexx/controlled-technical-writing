"""The rules for sentences and instructions."""

from __future__ import annotations

import re

from ctw.languages import ALL
from ctw.lint.page import Page
from ctw.markdown import sentence_spans
from ctw.wordcount import count_words, split_parentheses

# A document can quote the signal word of another language, for example the label of a machine.
RISK_RE = re.compile(rf"\**({'|'.join(language.lint.risk_words for language in ALL)})\b")
NOTE_WORDS = rf"(?:{'|'.join(language.lint.note_words for language in ALL)})\b"
NOTE_RE = re.compile(rf"\**{NOTE_WORDS}\**\s*:?")


def check_sentences(page: Page) -> None:
    language = page.language.lint
    for block in page.blocks:
        if block.kind not in ("paragraph", "item"):
            continue
        original = page.doc.text[block.content_start : block.end].strip()
        plain = re.sub(r"^[*_]+|[*_]+$", "", original)
        risk = bool(RISK_RE.match(original))
        note = bool(NOTE_RE.match(original))
        spans = sentence_spans(page.doc, block)
        if block.kind == "paragraph" and len(spans) > 6:
            page.add(
                "error",
                "PAR-03",
                spans[0][0],
                spans[0][1],
                f"Paragraph has {len(spans)} sentences (maximum 6)",
                "Divide the paragraph at a change of subtopic, or make a list.",
            )
        for index, (start, end) in enumerate(spans):
            sentence = page.doc.length[start:end]
            analysis = re.sub(r"^\s*X\s+", "", sentence)
            instruction = (block.kind == "item" and block.ordered) or language.is_instruction(analysis)
            if note:
                instruction = False
            short_limit, long_limit = page.limits
            limit = short_limit if (instruction or risk) else long_limit
            kind = "an instruction" if instruction else ("a risk notice" if risk else "information text")
            outer, inner = split_parentheses(sentence)
            count = count_words(outer)
            if count > limit:
                page.add(
                    "error",
                    "SEN-01",
                    start,
                    end,
                    f"Sentence has {count} words (maximum {limit} in {kind})",
                    "Divide the sentence. One fact or one action per sentence.",
                )
            for part in inner:
                if count_words(part) > limit:
                    page.add(
                        "error",
                        "SEN-01",
                        start,
                        end,
                        f"Text in parentheses has {count_words(part)} words (maximum {limit})",
                        "Write the text as a separate sentence.",
                    )
            if instruction:
                language.check_instruction(page, analysis, start, end)
            if note and index == 0:
                body = re.sub(rf"^\W*{NOTE_WORDS}\W*", "", plain)
                if language.is_instruction(body) or language.note_requirement.search(body):
                    page.add(
                        "warning",
                        "PRO-05",
                        start,
                        end,
                        "A note contains an instruction, a requirement, or a limit",
                        "Move it to a step, or use a risk notice.",
                    )
            if block.kind == "paragraph":
                check_enumeration(page, sentence, start)


def check_enumeration(page: Page, sentence: str, start: int) -> None:
    # The rule starts at three items. The linter reports four or more items to limit noise.
    match = page.language.lint.enumeration.search(sentence)
    if match and "X" not in match.group(0).split():
        page.add(
            "warning",
            "LST-01",
            start + match.start(),
            start + match.end(),
            "Series of four or more items in a sentence",
            "Use a vertical list.",
        )
