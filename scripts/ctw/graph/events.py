"""The fact file: events, causal links, and lines of action (references/fact-ledger.md)."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from ctw.console import UsageError
from ctw.markdown import TABLE_SEPARATOR_RE

DEFAULT_EVENT_PATTERN = r"E\d+"
DEFAULT_LINK_PATTERN = r"D\d+"
LINES_HEADING_RE = re.compile(r"lines?\s+of\s+action", re.IGNORECASE)
RANGE_DASH = r"\s*[–—-]\s*"


class EventIds:
    """Find, expand, and sort the IDs of events (E01) and links (D01)."""

    def __init__(self, event_pattern: str, link_pattern: str):
        try:
            self.event = re.compile(r"(?<![\w-])(" + event_pattern + r")(?![\w])")
            self.event_full = re.compile(r"^(?:" + event_pattern + r")$")
            self.range = re.compile(r"(?<![\w-])(" + event_pattern + r")" + RANGE_DASH + r"(" + event_pattern + r")(?![\w])")
            self.tag = re.compile(
                r"\[\s*((?:" + event_pattern + r")(?:\s*(?:[–—,/-]|and)\s*(?:" + event_pattern + r"))*)\s*\]"
            )
            self.link_row = re.compile(r"^\s*\|\s*(" + link_pattern + r")\s*\|")
        except re.error as exc:
            raise UsageError(f"incorrect pattern: {exc}") from exc

    @staticmethod
    def split(event: str) -> tuple[str, int]:
        match = re.match(r"^(.*?)(\d+)$", event)
        if not match:
            return event, -1
        return match.group(1), int(match.group(2))

    def number(self, event: str) -> int:
        return self.split(event)[1]

    def sort_key(self, event: str) -> tuple[str, int, str]:
        prefix, number = self.split(event)
        return prefix, number, event

    def width(self, event: str) -> int:
        return len(event) - len(self.split(event)[0])

    def find(self, text: str) -> list[str]:
        """All event IDs of the text, in order, with each range expanded: "E46-E48" gives E46, E47, E48."""
        found: list[str] = []
        spans: list[tuple[int, int]] = []
        for match in self.range.finditer(text):
            first, last = match.group(1), match.group(2)
            (prefix, a), (prefix_b, b) = self.split(first), self.split(last)
            spans.append(match.span())
            if prefix == prefix_b and 0 <= a <= b and b - a <= 50:
                width = self.width(first)
                found.extend(f"{prefix}{n:0{width}d}" for n in range(a, b + 1))
            else:
                found.extend([first, last])
        for match in self.event.finditer(text):
            if not any(a <= match.start() < b for a, b in spans):
                found.append(match.group(1))
        result: list[str] = []
        for event in found:
            if event not in result:
                result.append(event)
        return result


def parse_bridge(text: str, ids: EventIds) -> tuple[str, str]:
    parts = [p.strip() for p in re.split(r"\s*(?:->|:|,)\s*", text.strip()) if p.strip()]
    if len(parts) != 2 or not all(ids.event_full.match(p) for p in parts):
        raise UsageError(f"--bridge {text}: use the form FROM:TO with two event IDs, for example E44:E46")
    return parts[0], parts[1]


@dataclass
class Link:
    link_id: str
    source: str
    target: str
    status: str  # "stated", "inferred", or "bridge"
    line: int


@dataclass
class FactFile:
    path: str
    rows: int = 0
    links: list[Link] = field(default_factory=list)
    events: dict[str, str] = field(default_factory=dict)  # Event ID -> short label
    defined: set[str] = field(default_factory=set)  # Event IDs that a fact of the file tags
    outcome_rows: list[tuple[str, int, str]] = field(default_factory=list)  # Link ID, line, text of the later cell
    source_rows: list[tuple[str, int, str]] = field(default_factory=list)  # Rows without an earlier event
    internal_rows: list[tuple[str, int, str]] = field(default_factory=list)  # Link from an event to itself
    lines_of_action: list[tuple[str, list[str]]] = field(default_factory=list)


def table_cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def link_columns(header: list[str] | None) -> tuple[int, int, int]:
    """The cells of the earlier event, the later event, and the confidence label."""
    source = target = label = None
    for index, cell in enumerate(header or []):
        text = cell.lower()
        if source is None and re.search(r"earlier|\bfrom\b|cause|before", text):
            source = index
        elif target is None and re.search(r"later|\bto\b|effect|result|after", text):
            target = index
        if re.search(r"stated|inferred|confidence|label", text):
            label = index
    return (1 if source is None else source), (2 if target is None else target), (-1 if label is None else label)


def short_label(text: str, limit: int = 60) -> str:
    text = re.sub(r"\s+", " ", text).strip(" -–—:.;,")
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0]
    return cut + " ..."


@dataclass
class EventLabels:
    """The possible labels of an event."""

    dated: dict[str, str] = field(default_factory=dict)  # From a fact line of the form "date — event — source"
    cells: dict[str, str] = field(default_factory=dict)  # From a cell of the link table with one event
    other: dict[str, str] = field(default_factory=dict)  # From other fact lines with one event tag

    def add_fact(self, event: str, text: str) -> None:
        parts = [p for p in re.split(r"\s+[—]\s+", text) if p.strip()]
        dated = len(parts) >= 3 and len(parts[0]) <= 40 and re.search(r"\d", parts[0])
        if dated and event not in self.dated:
            self.dated[event] = short_label(parts[1])
        elif parts and event not in self.other:
            self.other[event] = short_label(re.split(r"\bWhat:\s*", parts[0], maxsplit=1)[-1])

    def best(self) -> Iterator[tuple[str, str]]:
        """Each event with a label, the best label first: the dated entry, else a cell of the link table, else another fact."""
        for labels in (self.dated, self.cells, self.other):
            for event, label in labels.items():
                if label:
                    yield event, label


def read_facts(path: Path, ids: EventIds) -> FactFile:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        raise UsageError(f"cannot read {path}: {exc}") from exc
    facts = FactFile(path=str(path))
    header: list[str] | None = None
    labels = EventLabels()
    current_line_of_action: list[str] | None = None
    in_lines_section = False
    for number, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped.startswith("## "):
            in_lines_section = bool(LINES_HEADING_RE.search(stripped))
            current_line_of_action = None
        elif stripped.startswith("### ") and in_lines_section:
            current_line_of_action = []
            facts.lines_of_action.append((stripped[4:].strip(), current_line_of_action))
        if TABLE_SEPARATOR_RE.match(line) and number >= 2 and lines[number - 2].lstrip().startswith("|"):
            header = table_cells(lines[number - 2])
            continue
        for tag in ids.tag.finditer(line):
            tagged = ids.find(tag.group(1))
            facts.defined.update(tagged)
            if current_line_of_action is not None:
                current_line_of_action.extend(e for e in tagged if e not in current_line_of_action)
            if len(tagged) == 1:
                labels.add_fact(tagged[0], line[tag.end():])
        row = ids.link_row.match(line)
        if row:
            add_link_row(facts, labels, row.group(1), number, table_cells(line), link_columns(header), ids)
    for event, label in labels.best():
        facts.events.setdefault(event, label)
    for event in facts.defined:
        facts.events.setdefault(event, "")
    return facts


def add_link_row(
    facts: FactFile, labels: EventLabels, link_id: str, number: int, cells: list[str], columns: tuple[int, int, int], ids: EventIds
) -> None:
    """Add the links of one row. A cell can have more than one event. COLUMNS: earlier event, later event, confidence label."""
    facts.rows += 1
    source_index, target_index, label_index = columns
    if max(source_index, target_index) >= len(cells):
        raise UsageError(f"{facts.path}:{number}: the link row has too few cells")
    source_cell, target_cell = cells[source_index], cells[target_index]
    label = cells[label_index] if -len(cells) <= label_index < len(cells) else ""
    status = "inferred" if label.lower().startswith("inferred") else "stated"
    sources, targets = ids.find(source_cell), ids.find(target_cell)
    for cell, found in ((source_cell, sources), (target_cell, targets)):
        if len(found) == 1:
            labels.cells.setdefault(found[0], short_label(ids.event.sub("", cell, count=1)))
    if not targets:
        facts.outcome_rows.append((link_id, number, short_label(target_cell, 80)))
        return
    if not sources:
        facts.source_rows.append((link_id, number, short_label(source_cell, 80)))
        return
    links = [Link(link_id, source, target, status, number) for source in sources for target in targets if source != target]
    facts.links += links
    if not links:
        facts.internal_rows.append((link_id, number, short_label(target_cell, 80)))
