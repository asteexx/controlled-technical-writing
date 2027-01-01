"""The rules for sentences and instructions."""

from __future__ import annotations

import re

import languages
from ctw.config import PROFILE_LIMITS
from ctw.lint.page import Page
from ctw.markdown import sentence_spans
from ctw.wordcount import count_words, split_parentheses

# Spanish needs more words for the same content. On six pages of the Kubernetes and MDN documentation, the mean
# sentence has 18.1 words in Spanish and 16.4 in English (factor 1.1). These limits stop the same share of sentences.
PROFILE_LIMITS_ES = {"standard": (28, 33), "strict": (22, 28)}
IMPERATIVE_VERBS = set(
    """add adjust allow apply assign attach back build calculate call cancel change check choose clean clear click
    close collect compare compile configure confirm connect contact continue copy correct create cut decrease
    define delete deploy describe detach disable disconnect divide do download drag drop edit enable enter
    examine export extract fill find follow generate get give go grant hold identify ignore import increase
    insert install keep kill launch let list load lock log make measure merge monitor mount move obey open
    paste pause plug point press prevent print pull push put read reboot record refresh register reload
    remove rename repeat replace request reset resize restart restore resume retry return revert review
    revoke rotate run save scroll search select send set share sign specify start stop store submit switch
    tag tap test tighten turn type uninstall unlock unmount update upgrade upload use validate verify view
    wait watch write zip""".split()
)
OBJECT_STARTERS = set(
    """the a an this these that those your all each every it them one both no any its their our my some
    another two three four five x p""".split()
)
CONDITION_STARTERS = re.compile(
    r"^(if|when|after|before|to|in|on|from|for|once|while|unless|during|at|with)\b", re.IGNORECASE
)
RISK_RE = re.compile(rf"\**(WARNING|CAUTION|DANGER|{languages.RISK_ES}|{languages.RISK_DE})\b")
NOTE_WORDS = r"(?:NOTE|Note|NOTA|Nota|HINWEIS|Hinweis)\b"
NOTE_RE = re.compile(rf"\**{NOTE_WORDS}\**\s*:?")


def limits(profile: str, language: str) -> tuple[int, int]:
    return (PROFILE_LIMITS_ES if language == "es" else PROFILE_LIMITS)[profile]


def strip_conditions(sentence: str, starters: re.Pattern = CONDITION_STARTERS) -> tuple[str, bool]:
    """Remove leading condition, location, and purpose phrases that end with a comma."""
    text = sentence.strip()
    stripped = False
    while starters.match(text) and "," in text[:150]:
        text = text[text.index(",") + 1 :].strip()
        stripped = True
    return text, stripped


def spanish_address(sentence: str) -> str | None:
    """The form of the instruction verb at the start of a Spanish sentence: "usted", "tú", "infinitive", or None."""
    text, _ = strip_conditions(sentence, languages.CONDITION_STARTERS_ES)
    words = [word.strip(".,:;!?¿¡\"'*()") for word in text.split()[:2]]
    if words and words[0].lower() == "no":
        words = words[1:]
    return languages.verb_address(words[0]) if words else None


def is_instruction(sentence: str, language: str = "en") -> bool:
    if language == "es":
        # "Abre" is also "it opens", and "Abrir" can be a noun. Only the form for "usted" shows an instruction.
        # The steps of a numbered list are instructions in each form.
        return spanish_address(sentence) == "usted"
    if language == "de":
        # "Datei öffnen" can be a heading, and "Starte" can be the first person. Only the form with "Sie" shows an instruction.
        return languages.german_address(sentence) == "Sie"
    text, _ = strip_conditions(sentence)
    words = text.split()
    if not words:
        return False
    first = words[0].strip(".,:;!?*").lower()
    if first not in IMPERATIVE_VERBS:
        return False
    if len(words) == 1:
        return True
    second = words[1].strip(".,:;!?\"'*")
    if not second:
        return True
    if first == "make" and second.lower() == "sure":
        return True
    return second.lower() in OBJECT_STARTERS or second[0].isupper() or second[0].isdigit() or second == "X"


def check_sentences(page: Page) -> None:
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
            instruction = (block.kind == "item" and block.ordered) or is_instruction(analysis, page.language)
            if note:
                instruction = False
            short_limit, long_limit = limits(page.config.get("profile", "standard"), page.language)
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
                check_instruction(page, analysis, start, end)
            if note and index == 0:
                body = re.sub(rf"^\W*{NOTE_WORDS}\W*", "", plain)
                required = {
                    "es": r"\b(debe|deben|tiene que|tienen que)\b", "de": r"\b(muss|müssen|musst|darf nicht|dürfen nicht)\b",
                }.get(page.language, r"\b(must|do not)\b")
                if is_instruction(body, page.language) or re.search(required, body):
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


def check_instruction(page: Page, sentence: str, start: int, end: int) -> None:
    if page.language == "es":
        check_spanish_instruction(page, sentence, start, end)
        return
    if page.language == "de":
        check_german_instruction(page, sentence, start, end)
        return
    verbs = "|".join(sorted(IMPERATIVE_VERBS))
    body = sentence.strip()
    command, has_condition = strip_conditions(body)
    first_space = command.find(" ")
    rest = command[first_space:] if first_space > 0 else ""
    second = re.search(
        rf"(?:,\s+(?:and\s+)?(?:then\s+)?|\s+and\s+(?:then\s+)?)({verbs})\s+(the|a|an|this|these|it|them|all|X)\b",
        rest,
        re.IGNORECASE,
    )
    if second:
        page.add(
            "warning",
            "SEN-02",
            start,
            end,
            "Instruction with more than one action",
            "Write one step for each action, unless the actions occur at the same time.",
        )
    if not has_condition:
        late = re.search(
            r"(?<!\bonly)\s(if|when|once|unless)\s(?!to\b)"
            r"|\s(before|after)\s+(you|they|we|the\s+\w+\s+(?:is|are|was|were|has|have))\b",
            body,
        )
        if late and late.start() > 0:
            page.add(
                "warning",
                "PRO-02",
                start,
                end,
                f"Condition after the command (\"{late.group(1) or late.group(2)} ...\")",
                "Put the condition first, then a comma, then the command.",
            )


def check_spanish_instruction(page: Page, sentence: str, start: int, end: int) -> None:
    """SEN-02 and PRO-02 for a Spanish instruction."""
    body = sentence.strip()
    command, has_condition = strip_conditions(body, languages.CONDITION_STARTERS_ES)
    address = spanish_address(command)
    rest = command[command.find(" "):] if " " in command else ""
    for match in re.finditer(
        r"(?:,\s+(?:y\s+)?(?:después\s+|luego\s+)?|\s+y\s+(?:después\s+|luego\s+|a\s+continuación,?\s+)?)([^\W\d_]+)"
        r"\s+(?:el|la|los|las|un|una|su|sus|este|esta|estos|estas|todos|todas|X)\b",
        rest,
    ):
        if address and languages.verb_address(match.group(1)) == address:
            page.add(
                "warning", "SEN-02", start, end, "Instruction with more than one action",
                "Write one step for each action, unless the actions occur at the same time.",
            )
            break
    late = None if has_condition else languages.LATE_CONDITION_ES.search(body)
    if late and late.start() > 0:
        page.add(
            "warning", "PRO-02", start, end,
            f"Condition after the command (\"{late.group(1) or late.group(2)} ...\")",
            "Put the condition first, then a comma, then the command.",
        )


def check_spanish(page: Page) -> None:
    """ESP-01: one form of address. ESP-02: opening question marks. ESP-03: separators in numbers."""
    if page.language != "es":
        return
    found: dict[str, list[tuple[int, int]]] = {}
    for block in page.blocks:
        if block.kind not in ("paragraph", "item"):
            continue
        for start, end in sentence_spans(page.doc, block)[:1] if block.ordered else sentence_spans(page.doc, block):
            address = spanish_address(re.sub(r"^\s*X\s+", "", page.doc.length[start:end]))
            if address == "usted" or (address and block.kind == "item" and block.ordered):
                found.setdefault(address, []).append((start, end))
    if len(found) > 1:
        main = max(found, key=lambda name: len(found[name]))
        for address, spans in found.items():
            if address != main:
                page.add(
                    "warning", "ESP-01", *spans[0],
                    f"Instructions with two forms: \"{main}\" ({len(found[main])}) and \"{address}\" ({len(spans)})",
                    "Use one form in the full document. Default: the imperative for \"usted\" (\"Abra\").",
                )
    text = page.doc.length
    for match in re.finditer(r"(?<=[\w)])\?", text):
        before = max(text.rfind(mark, 0, match.start()) for mark in ".!?\n")
        if "¿" not in text[before + 1 : match.start()]:
            page.add("error", "ESP-02", match.start(), match.end(), "Question without the opening mark \"¿\"", "Add \"¿\".")
    for match in re.finditer(r"(?<![\w.,-])(?<!versión )[1-9]\d{0,2}(?:(?:\.\d{3})+|(?:,\d{3})+)(?![\w]|[.,]\d)", page.doc.words):
        page.add(
            "warning", "ESP-03", match.start(), match.end(), "Point or comma between the thousands",
            "Write a space: \"30 000\". For four digits, write no space: \"1800\". If it is a decimal number, keep it.",
        )


def check_german_instruction(page: Page, sentence: str, start: int, end: int) -> None:
    """SEN-02 and PRO-02 for a German instruction."""
    command, has_condition = languages.german_command(sentence)
    address = languages.german_address(command)
    if address is None:
        return  # A statement in a numbered list
    if languages.has_second_action(command, address):
        page.add(
            "warning", "SEN-02", start, end, "Instruction with more than one action",
            "Write one step for each action, unless the actions occur at the same time.",
        )
    late = None if has_condition else languages.LATE_CONDITION_DE.search(sentence)
    if late:
        page.add(
            "warning", "PRO-02", start, end, f"Condition after the command (\"{late.group(1)} ...\")",
            "Put the condition first, then a comma, then the command.",
        )


def check_german(page: Page) -> None:
    """DEU-01: one form of address. DEU-03: separators in numbers. The word lists check DEU-02."""
    if page.language != "de":
        return
    found: dict[str, list[tuple[int, int]]] = {}
    for block in page.blocks:
        if block.kind not in ("paragraph", "item"):
            continue
        for index, (start, end) in enumerate(sentence_spans(page.doc, block)):
            address = languages.german_address(re.sub(r"^\s*X\s+", "", page.doc.length[start:end]))
            if address == "Sie" or (address and block.ordered and index == 0):
                found.setdefault(address, []).append((start, end))
            elif languages.DU_PRONOUN_RE.search(page.doc.words[start:end]):
                found.setdefault("du", []).append((start, end))
    if len(found) > 1:
        main = max(found, key=lambda name: len(found[name]))
        for address, spans in found.items():
            if address != main:
                page.add(
                    "warning", "DEU-01", *spans[0],
                    f"Instructions with two forms: \"{main}\" ({len(found[main])}) and \"{address}\" ({len(spans)})",
                    "Use one form in the full document. Default: the imperative with \"Sie\" (\"Öffnen Sie\").",
                )
    text = page.doc.words
    for match in re.finditer(r"(?<![\w.,-])[1-9]\d{0,2}(?:,\d{3})+(?![\w]|[.,]\d)", text):
        page.add(
            "warning", "DEU-03", match.start(), match.end(), "Comma before three digits",
            "In German, the comma is the decimal sign. Write a space for the thousands: \"30 000\". If it is a decimal number, keep it.",
        )
    unit = r"\s?(?:%|(?:Prozent|[KMGT]i?B|[KMG]?Hz|ms|s|min|h|mm|cm|m|km|kg|g|Euro|EUR|Sekunden|Minuten|Stunden|Tage|Mal)\b|°C|€)"
    for match in re.finditer(rf"(?<![\w.,-])\d+\.(?:\d{{1,2}}|\d{{4,}}|(?<=\b0\.)\d{{3}})(?={unit})", text):
        page.add(
            "warning", "DEU-03", match.start(), match.end(), "Point as the decimal sign",
            "Write a comma: \"99,9 %\". For readers in Switzerland, the point is correct.",
        )
    points = list(re.finditer(r"(?<![\w.,-])(?<!Version )[1-9]\d{0,2}(?:\.\d{3})+(?![\w]|\.\d)", text))
    spaces = list(re.finditer("(?<![\\w.,-])[1-9]\\d{0,2}(?:[ \u00a0\u202f]\\d{3})+(?![\\w]|[.]\\d)", text))
    if points and spaces:
        fewer, more = sorted((points, spaces), key=len)
        page.add(
            "warning", "DEU-03", fewer[0].start(), fewer[0].end(),
            f"Two separators of thousands: \"{more[0].group(0)}\" and \"{fewer[0].group(0)}\"",
            "Use one separator in the full document. Default: a space.",
        )


def check_enumeration(page: Page, sentence: str, start: int) -> None:
    # The rule starts at three items. The linter reports four or more items to limit noise.
    if page.language == "es":  # No comma before "y": "a, b, c y d"
        item = r"[\w-]+(?:\s+[\w-]+){0,3}"
        match = re.search(rf"(?:\b{item},\s+){{2,}}{item}\s+(?:y|e|o|u)\s+[\w-]+", sentence)
    elif page.language == "de":  # An item is a noun with an optional article and adjective. A comma also separates clauses.
        item = r"(?:(?:der|die|das|den|dem|eine?[nmr]?|[a-zäöüß]+e[nmrs]?)\s+){0,2}[A-ZÄÖÜ][\w-]+"
        match = re.search(rf"(?:\b{item},\s+){{2,}}{item}\s+(?:und|oder|sowie)\s+{item}", sentence)
    else:
        match = re.search(r"(?:\b[\w-]+(?:\s+[\w-]+){0,3},\s+){3,}(?:and|or)\s+[\w-]+", sentence)
    if match and "X" not in match.group(0).split():
        page.add(
            "warning",
            "LST-01",
            start + match.start(),
            start + match.end(),
            "Series of four or more items in a sentence",
            "Use a vertical list.",
        )
