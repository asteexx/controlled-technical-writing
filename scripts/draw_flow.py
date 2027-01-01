#!/usr/bin/env python3
"""Draw a flow diagram that follows one example through the steps of a process (AID-08).

Usage:
    python scripts/draw_flow.py SPEC.json --output PREFIX

The script writes PREFIX-light.svg and PREFIX-dark.svg, and prints the Markdown text that shows them.
Run it in the folder of the document, because the printed paths are relative to the current folder.
The script calculates the positions, the line breaks, and the colors. The specification has only the content:

    {
      "title": "How the import checks a file",
      "description": "Text for readers who cannot see the diagram: the steps and the result.",
      "legend": {"key": "Value", "bad": "Problem", "tool": "Command"},
      "steps": [
        {"kind": "start", "name": "Your file", "text": "One row has an error",
         "card": {"title": "orders.csv", "code": ["id,amount", "17,abc"]}},
        {"name": "Check the rows", "text": "Compare each value with its type", "tool": "import --check",
         "card": {"title": "Report", "text": "Row [[17]]: [!abc!] is not a number."}},
        {"kind": "end", "name": "Imported data", "text": "All rows are correct",
         "card": {"title": "orders", "rows": [["+imported", "[[17]]"]]}}
      ],
      "loop": {"from": "Check the rows", "to": "Your file", "label": "Correct", "note": "the row"}
    }

Steps: 3 to 8. Each card: not more than 6 lines. "kind" is "start", "end", or not present. A step without "kind" gets a number.
Card of each step: "title", and one of these keys:
    text   One string, or a list of strings (one for each paragraph)
    rows   Pairs of a label and a text. "+" before the label: green. "-" before the label: gray.
    items  Short labels in frames
    code   Lines in a font with a fixed width
Marks in "text" and "rows":
    [[value]]   A value that the reader follows through the steps
    [-text-]    Text that the process removes
    [!text!]    A problem
"legend" gives the meaning of each mark that occurs (key, gone, bad) and of the tool labels (tool).
"loop" is optional: a way back from a later step to an earlier step.

Exit codes: 0 = the files are written, 2 = the command or the specification is not correct.
Only the Python standard library is necessary.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ctw.console import use_utf8_output  # noqa: E402

# Widths of the characters 32 to 126 of Arial in 1/1000 of the font size. Helvetica and Liberation Sans
# have the same widths. An accented letter has the width of its base letter.
REGULAR = [int(n) for n in (
    "278 278 355 556 556 889 667 191 333 333 389 584 278 333 278 278 556 556 556 556 556 556 556 556 "
    "556 556 278 278 584 584 584 556 1015 667 667 722 722 667 611 778 722 278 500 667 556 833 722 778 "
    "667 778 722 667 611 722 667 944 667 667 611 278 278 278 469 556 333 556 556 500 556 556 278 556 "
    "556 222 222 500 222 833 556 556 556 556 333 500 278 556 500 722 500 500 500 334 260 334 584 "
).split()]
BOLD = [int(n) for n in (
    "278 333 474 556 556 889 722 238 333 333 389 584 278 333 278 278 556 556 556 556 556 556 556 556 "
    "556 556 333 333 584 584 584 611 975 722 722 722 722 667 611 778 722 278 556 722 611 833 722 778 "
    "667 778 722 667 611 722 667 944 667 667 611 333 278 333 584 556 333 556 611 556 611 556 333 611 "
    "611 278 278 556 278 889 611 611 611 611 389 556 333 611 556 778 556 556 500 389 280 389 584 "
).split()]
MONO = 0.602

FONT = "Helvetica, Arial, 'Liberation Sans', sans-serif"
MONO_FONT = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
THEMES = {
    "light": {"text": "#1f2328", "muted": "#59636e", "card": "#ffffff", "line": "#d1d9e0", "rail": "#afb8c1",
              "key": "#ddf4ff", "key_text": "#0550ae", "bad": "#fff1e5", "bad_text": "#953800", "ok": "#1a7f37",
              "number": "#ffffff", "label": "#f6f8fa"},
    "dark": {"text": "#f0f6fc", "muted": "#9198a1", "card": "#151b23", "line": "#3d444d", "rail": "#656c76",
             "key": "#12355e", "key_text": "#a5d6ff", "bad": "#4a2a10", "bad_text": "#ffc680", "ok": "#3fb950",
             "number": "#0d1117", "label": "#212830"},
}
MIN_STEPS, MAX_STEPS = 3, 8
MAX_LINES = 6  # Lines in one card
MAX_LABEL_WORDS = 4  # The limit of an edge label (AID-08)
CARD_X, CARD_WIDTH, PAD = 300, 452, 18
INNER = CARD_WIDTH - 2 * PAD
NAME_X, LEFT = 68, 212
SIZE, SMALL, TITLE, CODE = 15, 13.5, 12.5, 13
LINE, GAP = 25, 24
LOOP_X, LOOP_MIN, LOOP_MAX = CARD_X + CARD_WIDTH + 38, 66, 110
MARK_RE = re.compile(r"\[\[(.+?)\]\]|\[-(.+?)-\]|\[!(.+?)!\]")
KINDS = ("key", "gone", "bad")


class SpecError(Exception):
    """The specification cannot be drawn."""


def width(text: str, size: float, bold: bool = False) -> float:
    table, total = BOLD if bold else REGULAR, 0
    for char in unicodedata.normalize("NFD", text):
        if not unicodedata.combining(char):
            code = ord(char)
            total += table[code - 32] if 32 <= code <= 126 else 600 if code < 0x2E80 else 1000
    return total * size / 1000


def units(text: str) -> list[list[tuple[str, str]]]:
    """Words and marks as (text, kind). Parts without a space between them are in one unit."""
    parts, end = [], 0
    for match in MARK_RE.finditer(text):
        parts.append((text[end : match.start()], ""))
        number = match.lastindex or 1
        parts.append((match.group(number).strip(), KINDS[number - 1]))
        end = match.end()
    parts.append((text[end:], ""))
    found: list[list[tuple[str, str]]] = []
    space = True
    for part, kind in parts:
        if not kind and re.search(r"\[\[|\]\]|\[-|-\]|\[!|!\]", part):
            raise SpecError(f"a mark is not closed or is empty: {text!r}")
        for piece in [part] if kind else re.findall(r"\s+|\S+", part):
            if piece.isspace():
                space = True
                continue
            if space or not found:
                found.append([])
            found[-1].append((piece, kind))
            space = False
    return found


def token_width(token: tuple[str, str], size: float) -> float:
    text, kind = token
    return width(text, size, True) + 10 if kind in ("key", "bad") else width(text, size)


def wrap(text: str, limit: float, size: float) -> list[list[list[tuple[str, str]]]]:
    """Lines of units that are not wider than the limit."""
    lines: list[list[list[tuple[str, str]]]] = [[]]
    used, blank = 0.0, width(" ", size)
    for unit in units(text):
        size_of_unit = sum(token_width(token, size) for token in unit) + 1.5 * (len(unit) - 1)
        if size_of_unit > limit:
            raise SpecError(f"too long for one line: {''.join(token[0] for token in unit)!r}. Use a shorter text or a shorter mark.")
        if lines[-1] and used + blank + size_of_unit > limit:
            lines.append([])
            used = 0.0
        used += size_of_unit + (blank if lines[-1] else 0)
        lines[-1].append(unit)
    return lines


class Canvas:
    def __init__(self) -> None:
        self.out: list[str] = []
        self.marks: set[str] = set()

    def add(self, element: str) -> None:
        self.out.append(element)

    def text(self, x: float, y: float, text: str, style: str, size: float, bold: bool = False) -> None:
        # textLength keeps the text in its frame if the reader has a different font.
        self.add(f'<text class="{style}" x="{x:.1f}" y="{y:.1f}" textLength="{width(text, size, bold):.1f}">{escape(text)}</text>')

    def line(self, x: float, y: float, line: list[list[tuple[str, str]]], size: float, style: str) -> None:
        blank, words = width(" ", size), []

        def flush() -> None:
            if words:
                text = " ".join(word for _, word in words)
                self.text(words[0][0], y, text, style, size)
                words.clear()

        for unit in line:
            for index, token in enumerate(unit):
                text, kind = token
                x += 1.5 if index else 0
                size_of_token = token_width(token, size)
                if kind or index:
                    flush()
                if kind in ("key", "bad"):
                    self.add(f'<rect class="{kind}" x="{x:.1f}" y="{y - size - 1:.1f}" width="{size_of_token:.1f}" height="22" rx="4"/>')
                    self.text(x + 5, y, text, f"{kind}-text", size, True)
                elif kind == "gone":
                    self.text(x, y, text, "gone", size)
                    self.add(f'<path class="strike" d="M{x:.1f} {y - size / 3:.1f}h{size_of_token:.1f}"/>')
                elif index:
                    self.text(x, y, text, style, size)
                else:
                    words.append((x, text))
                if kind:
                    self.marks.add(kind)
                x += size_of_token
            x += blank
        flush()


def need(data: dict, key: str, where: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise SpecError(f"{where}: the key \"{key}\" is missing, empty, or not a text")
    return value.strip()


def optional(data: dict, key: str, where: str) -> str:
    return need(data, key, where) if data.get(key) is not None else ""


def strings(value: object, where: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
        raise SpecError(f"{where}: use a list of texts that are not empty")
    return value


def draw_card(canvas: Canvas, y: float, card: dict, where: str, final: bool) -> float:
    """Draw the card of a step. Return its height."""
    title = need(card, "title", f"{where}, card")
    content = [key for key in ("text", "rows", "items", "code") if card.get(key)]
    if len(content) != 1:
        raise SpecError(f"{where}, card: use exactly one of the keys text, rows, items, code")
    if width(title, TITLE) > INNER:
        raise SpecError(f"{where}, card: the title is too long")
    x, position, count = CARD_X + PAD, len(canvas.out), 0
    place = f"{where}, card, {content[0]}"
    canvas.add("")
    canvas.text(x, y + 24, title, "title", TITLE)
    bottom = y + 24.0
    value = card[content[0]]
    if content[0] == "text":
        for paragraph in strings([value] if isinstance(value, str) else value, place):
            for line in wrap(paragraph, INNER, SIZE):
                bottom += LINE
                count += 1
                canvas.line(x, bottom + 1, line, SIZE, "body")
    elif content[0] == "rows":
        if not isinstance(value, list) or any(not isinstance(row, list) or len(row) != 2 for row in value):
            raise SpecError(f"{place}: use a list of rows. Each row has a label and a text.")
        for row in value:
            strings(row, place)
        indent = max(width(label.lstrip("+-"), SMALL, True) for label, _ in value) + 18
        for label, text in value:
            style = {"+": "good", "-": "quiet"}.get(label[:1], "strong")
            for number, line in enumerate(wrap(text, INNER - indent, SIZE)):
                bottom += LINE + 1
                count += 1
                if number == 0:
                    canvas.text(x, bottom + 1, label.lstrip("+-"), style, SMALL, True)
                canvas.line(x + indent, bottom + 1, line, SIZE, "body")
    elif content[0] == "items":
        left, bottom, count = float(x), bottom + 14, 1
        for item in strings(value, place):
            size_of_item = width(item, TITLE) + 15
            if size_of_item > INNER:
                raise SpecError(f"{place}: too long: {item!r}")
            if left > x and left + size_of_item > x + INNER:
                left, bottom, count = float(x), bottom + 29, count + 1
            canvas.add(f'<rect class="label" x="{left:.1f}" y="{bottom:.1f}" width="{size_of_item:.1f}" height="23" rx="5"/>')
            canvas.text(left + 7.5, bottom + 16, item, "item", TITLE)
            left += size_of_item + 5
        bottom += 23
    else:
        for line in strings(value, place):
            if len(line) * CODE * MONO > INNER:
                raise SpecError(f"{where}, card: a code line has more than {int(INNER / CODE / MONO)} characters: {line!r}")
            bottom += 21
            count += 1
            canvas.add(f'<text class="code" x="{x}" y="{bottom + 2:.1f}" xml:space="preserve">{escape(line)}</text>')
    if count > MAX_LINES:
        raise SpecError(f"{place}: {count} lines. Shorten the example to not more than {MAX_LINES} lines.")
    height = bottom + 17 - y
    canvas.out[position] = (
        f'<rect class="card{" final" if final else ""}" x="{CARD_X}" y="{y:.1f}" width="{CARD_WIDTH}" height="{height:.1f}" rx="8"/>'
    )
    return height


def draw_step(canvas: Canvas, y: float, step: dict, number: int, where: str) -> tuple[float, float, float]:
    """Draw one step. Return the height, the middle of the card, and the radius of the sign."""
    kind, name = step.get("kind"), need(step, "name", where)
    if width(name, 17, True) > LEFT:
        raise SpecError(f"{where}: the name is too long. Use not more than approximately 24 characters.")
    middle = y + 18
    if kind == "start":
        canvas.add(f'<circle class="start" cx="40" cy="{middle:.1f}" r="9"/>')
    elif kind == "end":
        canvas.add(f'<circle class="end" cx="40" cy="{middle:.1f}" r="15"/>')
        canvas.add(f'<path class="tick" d="M33 {middle + 0.5:.1f}l5 5l9.5 -10.5"/>')
    else:
        canvas.add(f'<circle class="number" cx="40" cy="{middle:.1f}" r="15"/>')
        canvas.add(f'<text class="number-text" x="40" y="{middle + 5.5:.1f}" text-anchor="middle">{number}</text>')
    canvas.text(NAME_X, y + 24, name, "name", 17, True)
    bottom = y + 28.0
    text, tool = optional(step, "text", where), optional(step, "tool", where)
    if text:
        for line in wrap(text, LEFT, SMALL):
            bottom += 18
            canvas.line(NAME_X, bottom, line, SMALL, "small")
    if tool:
        size_of_tool = len(tool) * TITLE * MONO + 22
        if size_of_tool > LEFT:
            raise SpecError(f"{where}: the tool has more than {int((LEFT - 22) / TITLE / MONO)} characters")
        canvas.add(f'<rect class="label" x="{NAME_X}" y="{bottom + 10:.1f}" width="{size_of_tool:.1f}" height="24" rx="12"/>')
        canvas.add(f'<text class="tool" x="{NAME_X + size_of_tool / 2:.1f}" y="{bottom + 26.5:.1f}" text-anchor="middle">{escape(tool)}</text>')
        canvas.marks.add("tool")
        bottom += 34
    if not isinstance(step.get("card"), dict):
        raise SpecError(f"{where}: no card. Show what the step gives, not only its name.")
    height = draw_card(canvas, y, step["card"], where, kind == "end")
    return max(height, bottom + 8 - y), y + height / 2, 9 if kind == "start" else 15


def draw_loop(canvas: Canvas, loop: dict, names: list[str], middles: list[float]) -> float:
    """Draw the way back. Return the right end of its text."""
    ends = []
    for key in ("from", "to"):
        name = need(loop, key, "loop")
        if name not in names:
            raise SpecError(f"loop: no step has the name {name!r}")
        ends.append(names.index(name))
    if ends[0] <= ends[1]:
        raise SpecError("loop: \"from\" is a later step than \"to\"")
    label = need(loop, "label", "loop")
    if len(label.split()) > MAX_LABEL_WORDS:
        raise SpecError(f"loop: the label has more than {MAX_LABEL_WORDS} words")
    right, low, high = CARD_X + CARD_WIDTH, middles[ends[0]], middles[ends[1]]
    canvas.add(f'<path class="loop" d="M{right} {low:.1f}h20q8 0 8 -8V{high + 8:.1f}q0 -8 -8 -8h-15"/>')
    canvas.add(f'<path class="loop" d="M{right + 12} {high - 6:.1f}l-8 6l8 6"/>')
    note = optional(loop, "note", "loop")
    limit = min(LOOP_MAX, max([LOOP_MIN, *(width(word, SMALL, True) for word in f"{label} {note}".split())]))
    lines = [(line, "loop-text") for line in wrap(label, limit, SMALL)]
    lines += [(line, "small") for line in wrap(note, limit, SMALL) if line]
    y, end = (low + high) / 2 - 17 * (len(lines) - 1) / 2 + 4, 0.0
    for line, style in lines:
        text = " ".join("".join(token[0] for token in unit) for unit in line)
        canvas.text(LOOP_X, y, text, style, SMALL, style == "loop-text")
        end = max(end, LOOP_X + width(text, SMALL, style == "loop-text"))
        y += 17
    return end


def draw_legend(canvas: Canvas, y: float, legend: dict) -> float:
    """Draw the meaning of each mark. Return the position of the last line."""
    x = float(CARD_X)
    for kind in (*KINDS, "tool"):
        if kind not in canvas.marks:
            continue
        label = need(legend, kind, "legend")
        sample = {"gone": 26, "tool": 30}.get(kind, 18)
        size_of_item = sample + 7 + width(label, SMALL)
        if x > CARD_X and x + size_of_item > CARD_X + CARD_WIDTH:
            x, y = float(CARD_X), y + 24
        if kind == "gone":
            canvas.text(x, y, "abc", "gone-small", TITLE)
            canvas.add(f'<path class="strike" d="M{x:.1f} {y - 4:.1f}h{width("abc", TITLE):.1f}"/>')
        else:
            style, radius = ("label", 8.5) if kind == "tool" else (kind, 4)
            canvas.add(f'<rect class="{style}" x="{x:.1f}" y="{y - 13:.1f}" width="{sample}" height="17" rx="{radius}"/>')
        canvas.text(x + sample + 7, y, label, "small", SMALL)
        x += size_of_item + 22
    return y


def style(theme: str) -> str:
    c = THEMES[theme]
    return f"""text {{ font-family: {FONT}; font-size: {SIZE}px; fill: {c['text']} }}
.name {{ font-size: 17px; font-weight: 700 }}
.title, .gone-small {{ font-size: {TITLE}px; fill: {c['muted']} }}
.small, .quiet, .good, .strong, .loop-text {{ font-size: {SMALL}px }}
.small, .quiet, .gone {{ fill: {c['muted']} }}
.quiet, .good, .strong, .loop-text, .key-text, .bad-text, .number-text {{ font-weight: 700 }}
.good {{ fill: {c['ok']} }}
.key {{ fill: {c['key']} }}
.key-text {{ fill: {c['key_text']} }}
.bad {{ fill: {c['bad']} }}
.bad-text, .loop-text {{ fill: {c['bad_text']} }}
.item {{ font-size: {TITLE}px }}
.code, .tool {{ font-family: {MONO_FONT}; font-size: {CODE}px }}
.tool {{ font-size: {TITLE}px }}
.card {{ fill: {c['card']}; stroke: {c['line']} }}
.final {{ stroke: {c['ok']}; stroke-width: 1.5 }}
.label {{ fill: {c['label']}; stroke: {c['line']} }}
.number {{ fill: {c['text']} }}
.number-text {{ fill: {c['number']} }}
.end {{ fill: {c['ok']} }}
.start {{ fill: none; stroke: {c['text']}; stroke-width: 2.5 }}
.strike {{ stroke: {c['muted']}; stroke-width: 1.3 }}
.rail, .loop, .tick {{ fill: none; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round }}
.rail {{ stroke: {c['rail']} }}
.loop {{ stroke: {c['bad_text']} }}
.tick {{ stroke: {c['number']}; stroke-width: 2.8 }}"""


def draw(spec: dict) -> dict[str, str]:
    """The SVG text for each theme."""
    title, description = need(spec, "title", "specification"), need(spec, "description", "specification")
    steps = spec.get("steps")
    if not isinstance(steps, list) or not MIN_STEPS <= len(steps) <= MAX_STEPS:
        raise SpecError(f"steps: use {MIN_STEPS} to {MAX_STEPS} steps. Divide a longer process into two diagrams.")
    for key, kind in (("steps", list), ("legend", dict), ("loop", dict)):
        if not isinstance(spec.get(key) or kind(), kind):
            raise SpecError(f"{key}: incorrect type")
    if not all(isinstance(step, dict) for step in steps):
        raise SpecError("steps: each step is a JSON object")
    canvas, y, number, right = Canvas(), 16.0, 0, CARD_X + CARD_WIDTH + 24.0
    names, middles, signs = [], [], []
    for index, step in enumerate(steps, 1):
        if step.get("kind") not in (None, "start", "end"):
            raise SpecError(f"step {index}: \"kind\" is \"start\", \"end\", or not present")
        number += step.get("kind") is None
        height, middle, radius = draw_step(canvas, y, step, number, f"step {index}")
        names.append(step["name"].strip())
        middles.append(middle)
        signs.append((y + 18, radius))
        y += height + GAP
    if len(set(names)) != len(names):
        raise SpecError("steps: two steps have the same name")
    for (start, above), (end, below) in zip(signs, signs[1:]):
        canvas.add(f'<path class="rail" d="M40 {start + above + 4:.1f}V{end - below - 3:.1f}"/>')
        canvas.add(f'<path class="rail" d="M34.5 {end - below - 10:.1f}l5.5 7l5.5 -7"/>')
    if spec.get("loop"):
        right = max(right, draw_loop(canvas, spec["loop"], names, middles) + 16)
    if canvas.marks:
        y = draw_legend(canvas, y + 8, spec.get("legend") or {}) + 16
    size = f"{right:.0f}", f"{y:.0f}"
    body = "\n".join(canvas.out)
    return {
        theme: (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size[0]} {size[1]}" width="{size[0]}" height="{size[1]}" '
            f'role="img" aria-labelledby="title description">\n<title id="title">{escape(title)}</title>\n'
            f'<desc id="description">{escape(description)}</desc>\n<style>\n{style(theme)}\n</style>\n{body}\n</svg>\n'
        )
        for theme in THEMES
    }


def markdown(prefix: str, spec: dict, image: str) -> str:
    size = re.search(r'width="(\d+)"', image)
    return (
        "<picture>\n"
        f'  <source media="(prefers-color-scheme: dark)" srcset="{prefix}-dark.svg">\n'
        f'  <img src="{prefix}-light.svg" width="{size.group(1) if size else 860}" alt="{escape(spec["description"].strip())}">\n'
        "</picture>"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("spec", type=Path, help="JSON file with the content of the diagram")
    parser.add_argument("--output", required=True, help="path of the SVG files without \"-light.svg\" and \"-dark.svg\"")
    args = parser.parse_args(argv)
    use_utf8_output()
    try:
        spec = json.loads(args.spec.read_text(encoding="utf-8"))
        if not isinstance(spec, dict):
            raise SpecError("the specification is not a JSON object")
        images = draw(spec)
        for theme, image in images.items():
            path = Path(f"{args.output}-{theme}.svg")
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="\n") as file:
                file.write(image)
    except (SpecError, OSError, ValueError) as exc:
        print(f"draw_flow.py: {exc}", file=sys.stderr)
        return 2
    print(markdown(Path(args.output).as_posix(), spec, images["light"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
