#!/usr/bin/env python3
"""Check the graph of causal links in a fact file, and the dependency diagrams of a document.

Usage:
    python scripts/check_graph.py --facts FACTS --goal E46 [--bridge E44:E46 ...] [--key E01,E04,...] [--order id|none]
    python scripts/check_graph.py --document DOC [--document DOC ...] (--goal-node ID | --goal-label REGEX | --goal ID)
    python scripts/check_graph.py --facts FACTS --goal E46 --key E01,E04,... --document DOC     (both checks)
    Options for all modes: [--event-pattern REGEX] [--link-pattern REGEX] [--format text|json] [--show N]

Check of the fact file (--facts and --goal):
    The script reads the table of causal links. Each row starts with a link ID (D01). Two cells name the
    earlier event and the later event with event IDs (E01). The header of the table selects these cells
    ("Earlier event", "Later event"). Else the script uses the second and the third cell. A cell can name
    more than one event ("E39/E44", "E46-E47"): the script makes a link for each pair. The script reports:
    - links to an outcome without an event ID, because the script cannot follow them
    - events without links, and event IDs that no fact of the file defines
    - the parents of the goal, the ancestors of the goal, and the events after the goal
    - breaks: an event before the goal whose links stop before the goal. The finding gives the events
      that the break cuts off from the goal. If the file has a section "Events by line of action", the
      finding gives the next event of the same line as a possible bridge.
    - the path share of each ancestor: the part of all paths to the goal that go through the event.
      A share of 1.0 means that each path to the goal goes through the event.
    - core events: the goal, the parents of the goal, and each event with a share of 1.0. The document
      must use them.
    With --order id (default), an event with a higher number than the goal is after the goal. Use
    --order none if the numbers of the events do not follow the time.

    A bridge (--bridge E44:E46) adds a link that the fact file does not state. The script never adds a
    bridge itself. Add a bridge only between neighboring events of one line of action, in the order of
    the fact file. Record the bridge in the ledger as a calculated record with the label
    "Inferred (sequence)", and draw it as a dashed line. The bridge is an inference of the document, not
    of the source.

Main diagram (--key E01,E04,...), with --facts and --goal:
    The key events are the events that the main text describes, not more than 15 (one diagram, AID-08).
    The script gives the arrows of the main diagram: an arrow A -> B means that B has a path from A and
    that no other key event lies between them. An arrow is direct (a link of the source) or goes through
    events that are not key events ("via"). An arrow with an Inferred link or a bridge is a dashed line.
    The script also prints a draft of the main diagram. Warnings: more than 15 key events, a key event
    without a path to the goal, and a core event that is not a key event.

Check of the diagrams (--document), rule AID-08:
    The script checks the flowcharts that have the line "%% dependencies". If no flowchart has this line,
    the script checks all flowcharts. It joins the checked flowcharts by node ID: a node ID that occurs
    in two diagrams is one node. Errors:
    - goal-missing: no node is the goal
    - goal-no-input: no arrow goes into the goal from another node
    - cut-off: a node has no path to the goal and is not after the goal
    A node is after the goal if it has a path from the goal. With --order id (default), a node is also
    after the goal if its ID has the prefix of the goal ID and a higher number (K36 after K34).
    If the node IDs are event IDs (E46) and --facts is given, the script also reports each arrow that has
    no path in the links of the fact file (warning unsupported-arrow). With --key, it reports each key
    event that no checked diagram shows (warning key-not-in-diagram).

Exit codes: 0 = no errors, 1 = errors, 2 = incorrect command or file.
Only the Python standard library is necessary.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict, deque
from dataclasses import asdict, dataclass, field
from pathlib import Path

DEFAULT_EVENT_PATTERN = r"E\d+"
DEFAULT_LINK_PATTERN = r"D\d+"
LINES_HEADING_RE = re.compile(r"lines?\s+of\s+action", re.IGNORECASE)
TABLE_SEPARATOR_RE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)*\|?\s*$")
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})\s*([\w-]*)")
RANGE_DASH = r"\s*[–—-]\s*"

# Mermaid flowchart syntax. The same forms as in lint_text.py.
LINK_TOKEN = r"~{3,}|<?(?:-{2,}|={2,}|-\.+-)(?:>|[ox](?![\w]))?"
LINK_RE = re.compile(LINK_TOKEN)
PIPE_LABEL_RE = re.compile(r"(" + LINK_TOKEN + r")\s*\|[^|\n]*\|")
NODE_OPEN_RE = re.compile(r"(?<![\w-])([A-Za-z0-9_]+)(\(\(\(|\(\(|\(\[|\[\[|\[\(|\[/|\[\\|\{\{|\[|\(|\{|>(?![>-]))")
NODE_CLOSE = {
    "(((": (")))",), "((": ("))",), "([": ("])",), "[[": ("]]",), "[(": (")]",), "[/": ("/]", "\\]"),
    "[\\": ("\\]", "/]"), "{{": ("}}",), "[": ("]",), "(": (")",), "{": ("}",), ">": ("]",),
}
EDGE_TEXT_RE = re.compile(r"(--|==|-\.)(?![->=])\s*[^-=.>|\n]+?\s*(?:-->|---|==>|===|\.->|-\.-|--[ox]|==[ox])")
EDGE_TEXT_REPLACEMENT = {"--": " --> ", "==": " ==> ", "-.": " -.-> "}
SKIP_LINE_WORDS = {"flowchart", "graph", "subgraph", "end", "direction", "classDef", "class", "style", "linkStyle", "click"}
FLOW_WORDS = {"TB", "TD", "BT", "RL", "LR", "end"}
DEPENDENCIES_MARKER_RE = re.compile(r"^\s*%%\s*dependencies\b", re.IGNORECASE)
MAX_KEY_EVENTS = 15  # One diagram has not more than 15 boxes (AID-08).


class UsageError(Exception):
    """The command or an input file cannot be used."""


@dataclass
class Finding:
    severity: str  # "error" or "warning"
    check: str
    message: str
    file: str = ""
    line: int = 0
    events: list[str] = field(default_factory=list)


# ---- Event IDs -----------------------------------------------------------------------------------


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


# ---- Fact file -----------------------------------------------------------------------------------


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


def read_facts(path: Path, ids: EventIds) -> FactFile:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        raise UsageError(f"cannot read {path}: {exc}") from exc
    facts = FactFile(path=str(path))
    header: list[str] | None = None
    fact_labels: dict[str, str] = {}  # From a fact line of the form "date — event — source"
    other_labels: dict[str, str] = {}  # From other fact lines with one event tag
    current_line_of_action: list[str] | None = None
    cell_labels: dict[str, str] = {}  # From a cell of the link table with one event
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
                rest = line[tag.end():]
                parts = [p for p in re.split(r"\s+[—]\s+", rest) if p.strip()]
                dated = len(parts) >= 3 and len(parts[0]) <= 40 and re.search(r"\d", parts[0])
                if dated and tagged[0] not in fact_labels:
                    fact_labels[tagged[0]] = short_label(parts[1])
                elif parts and tagged[0] not in other_labels:
                    text = re.split(r"\bWhat:\s*", parts[0], maxsplit=1)[-1]
                    other_labels[tagged[0]] = short_label(text)
        row = ids.link_row.match(line)
        if not row:
            continue
        facts.rows += 1
        cells = table_cells(line)
        source_index, target_index, label_index = link_columns(header)
        if max(source_index, target_index) >= len(cells):
            raise UsageError(f"{path}:{number}: the link row has too few cells")
        link_id = row.group(1)
        source_cell, target_cell = cells[source_index], cells[target_index]
        label = cells[label_index] if -len(cells) <= label_index < len(cells) else ""
        status = "inferred" if label.lower().startswith("inferred") else "stated"
        sources, targets = ids.find(source_cell), ids.find(target_cell)
        for cell, found in ((source_cell, sources), (target_cell, targets)):
            if len(found) == 1:
                text = ids.event.sub("", cell, count=1)
                cell_labels.setdefault(found[0], short_label(text))
        if not targets:
            facts.outcome_rows.append((link_id, number, short_label(target_cell, 80)))
            continue
        if not sources:
            facts.source_rows.append((link_id, number, short_label(source_cell, 80)))
            continue
        made = False
        for source in sources:
            for target in targets:
                if source != target:
                    facts.links.append(Link(link_id, source, target, status, number))
                    made = True
        if not made:
            facts.internal_rows.append((link_id, number, short_label(target_cell, 80)))
    # Label of an event: the dated entry of the event list, else a cell of the link table, else another fact.
    for labels in (fact_labels, cell_labels, other_labels):
        for event, label in labels.items():
            if label:
                facts.events.setdefault(event, label)
    for event in facts.defined:
        facts.events.setdefault(event, "")
    return facts


# ---- Graph ---------------------------------------------------------------------------------------


class Graph:
    def __init__(self) -> None:
        self.succ: dict[str, set[str]] = defaultdict(set)
        self.pred: dict[str, set[str]] = defaultdict(set)
        self.nodes: set[str] = set()
        self.links: dict[tuple[str, str], list[str]] = defaultdict(list)
        self.stated: set[tuple[str, str]] = set()  # Pairs with at least one stated link

    def add(self, source: str, target: str, name: str = "", inferred: bool = False) -> None:
        self.succ[source].add(target)
        self.pred[target].add(source)
        self.nodes.update((source, target))
        if name and name not in self.links[(source, target)]:
            self.links[(source, target)].append(name)
        if not inferred:
            self.stated.add((source, target))

    def is_inferred(self, source: str, target: str) -> bool:
        return (source, target) not in self.stated

    def shortest_path(self, start: str, end: str) -> list[str]:
        """The nodes of one shortest path from start to end, or [] if there is no path."""
        before: dict[str, str] = {start: start}
        todo = deque([start])
        while todo:
            node = todo.popleft()
            if node == end:
                path = [end]
                while path[-1] != start:
                    path.append(before[path[-1]])
                return path[::-1]
            for nxt in sorted(self.succ.get(node, ())):
                if nxt not in before:
                    before[nxt] = node
                    todo.append(nxt)
        return []

    def reach(self, start: str, forward: bool = True) -> set[str]:
        """All nodes after (forward) or before (backward) the start node, without the start node."""
        neighbours = self.succ if forward else self.pred
        seen: set[str] = set()
        todo = [start]
        while todo:
            for node in neighbours.get(todo.pop(), ()):
                if node not in seen:
                    seen.add(node)
                    todo.append(node)
        seen.discard(start)
        return seen

    def cycle_nodes(self) -> set[str]:
        """Nodes on a cycle or between two cycles. An empty set means that the graph is acyclic."""

        def left_over(forward: bool) -> set[str]:
            out_edges = self.succ if forward else self.pred
            in_edges = self.pred if forward else self.succ
            degree = {n: len(in_edges.get(n, ())) for n in self.nodes}
            todo = deque(n for n, d in degree.items() if d == 0)
            while todo:
                node = todo.popleft()
                for nxt in out_edges.get(node, ()):
                    degree[nxt] -= 1
                    if degree[nxt] == 0:
                        todo.append(nxt)
            return {n for n, d in degree.items() if d > 0}

        return left_over(True) & left_over(False)

    def path_counts(self, goal: str, members: set[str]) -> tuple[dict[str, int], dict[str, int], int]:
        """For each member: paths from a root to the member (up), paths from the member to the goal (down).

        The members are the ancestors of the goal and the goal. A root is a member without a member before it.
        The graph must be acyclic.
        """
        degree = {n: len(self.pred.get(n, set()) & members) for n in members}
        order: list[str] = []
        todo = deque(sorted(n for n, d in degree.items() if d == 0))
        while todo:
            node = todo.popleft()
            order.append(node)
            for nxt in sorted(self.succ.get(node, set()) & members):
                degree[nxt] -= 1
                if degree[nxt] == 0:
                    todo.append(nxt)
        up: dict[str, int] = {}
        for node in order:
            before = self.pred.get(node, set()) & members
            up[node] = sum(up[p] for p in before) if before else 1
        down: dict[str, int] = {}
        for node in reversed(order):
            down[node] = 1 if node == goal else sum(down[s] for s in self.succ.get(node, set()) & members)
        return up, down, up.get(goal, 0)


def parse_bridge(text: str, ids: EventIds) -> tuple[str, str]:
    parts = [p.strip() for p in re.split(r"\s*(?:->|:|,)\s*", text.strip()) if p.strip()]
    if len(parts) != 2 or not all(ids.event_full.match(p) for p in parts):
        raise UsageError(f"--bridge {text}: use the form FROM:TO with two event IDs, for example E44:E46")
    return parts[0], parts[1]


def count(number: int, word: str) -> str:
    return f"{number} {word}" + ("" if number == 1 else "s")


def show(events, ids: EventIds, limit: int, labels: dict[str, str] | None = None) -> str:
    ordered = sorted(events, key=ids.sort_key)
    shown = ordered if limit <= 0 else ordered[:limit]
    if labels:
        text = "; ".join(f"{e} {labels.get(e, '')}".strip() for e in shown)
    else:
        text = ", ".join(shown)
    if len(ordered) > len(shown):
        text += f", and {len(ordered) - len(shown)} more"
    return text


def check_facts_graph(
    facts: FactFile, goal: str, bridges: list[tuple[str, str]], order: str, ids: EventIds, limit: int
) -> tuple[dict, list[Finding], Graph]:
    findings: list[Finding] = []
    labels = facts.events
    graph = Graph()
    for link in facts.links:
        graph.add(link.source, link.target, link.link_id, link.status != "stated")

    def finding(severity: str, check: str, message: str, line: int = 0, events: list[str] | None = None) -> None:
        findings.append(Finding(severity, check, message, facts.path, line, sorted(events or [], key=ids.sort_key)))

    report: dict = {
        "facts": facts.path,
        "goal": goal,
        "goal_label": labels.get(goal, ""),
        "link_rows": facts.rows,
        "links": len(facts.links),
        "stated": sum(1 for l in facts.links if l.status == "stated"),
        "inferred": sum(1 for l in facts.links if l.status == "inferred"),
        "bridges": [],
        "events_defined": len(facts.defined),
    }
    if not facts.rows:
        finding(
            "warning",
            "no-links",
            "The fact file has no table of causal links with link IDs. The script cannot check the path to the goal. "
            "Build the chain from the goal back to the first cause by hand, from the sections about causes.",
        )
        return report, findings, graph
    all_events = set(graph.nodes) | facts.defined
    if goal not in all_events:
        raise UsageError(f"--goal {goal}: the fact file has no event with this ID")

    for link_id, line, text in facts.outcome_rows:
        finding(
            "warning",
            "outcome-row",
            f"{link_id}: the later event has no event ID (\"{text}\"). The script cannot follow this link. "
            "Check the link by hand, or give the outcome an event ID.",
            line,
        )
    for link_id, line, text in facts.source_rows:
        finding("warning", "source-row", f"{link_id}: the earlier event has no event ID (\"{text}\").", line)
    if facts.defined:
        unknown = sorted(graph.nodes - facts.defined, key=ids.sort_key)
        for event in unknown:
            lines = sorted({l.line for l in facts.links if event in (l.source, l.target)})
            finding("error", "unknown-event", f"{event}: a link names this event, but no fact defines it.", lines[0], [event])

    for source, target in bridges:
        for event in (source, target):
            if event not in all_events:
                raise UsageError(f"--bridge {source}:{target}: the fact file has no event {event}")
        if target in graph.reach(source):
            finding(
                "warning",
                "bridge-redundant",
                f"Bridge {source} -> {target}: the links of the fact file already give a path. Remove the bridge.",
                events=[source, target],
            )
        if order == "id" and ids.number(source) >= ids.number(target):
            finding(
                "warning",
                "bridge-order",
                f"Bridge {source} -> {target}: the later event has a lower number. Make sure that the order is correct.",
                events=[source, target],
            )
        graph.add(source, target, "bridge", True)
        report["bridges"].append({"from": source, "to": target})

    cycle = graph.cycle_nodes()
    if cycle:
        finding(
            "error",
            "cycle",
            f"The links make a cycle through {show(cycle, ids, limit)}. A dependency graph must have no cycle. "
            "Correct the links. The script does not calculate the path shares.",
            events=sorted(cycle),
        )

    ancestors = graph.reach(goal, forward=False)
    descendants = graph.reach(goal, forward=True)
    after = set(descendants)
    if order == "id":
        goal_number = ids.number(goal)
        after |= {e for e in all_events if ids.number(e) > goal_number and ids.split(e)[0] == ids.split(goal)[0]}
    after -= ancestors | {goal}
    isolated = {e for e in facts.defined if e not in graph.nodes}
    before = all_events - ancestors - after - {goal}
    parents = sorted(graph.pred.get(goal, set()), key=ids.sort_key)

    report.update(
        {
            "events": len(all_events),
            "events_with_links": len(graph.nodes),
            "events_before_goal": len(ancestors) + len(before),
            "parents_of_goal": [{"event": p, "links": graph.links[(p, goal)]} for p in parents],
            "ancestors": sorted(ancestors, key=ids.sort_key),
            "after_goal": sorted(after, key=ids.sort_key),
            "before_goal_without_path": sorted(before - isolated, key=ids.sort_key),
            "isolated": sorted(isolated, key=ids.sort_key),
        }
    )
    if not parents:
        finding(
            "error",
            "goal-no-input",
            f"No link goes into the goal {goal}. Each chain stops before the goal. Add the missing link, or a bridge.",
            events=[goal],
        )
    if isolated:
        finding(
            "warning",
            "isolated",
            f"Events without links ({len(isolated)}): {show(isolated, ids, limit, labels)}. Make sure that the question does not need them.",
            events=sorted(isolated),
        )

    # Breaks: events before the goal whose links lead only to events after the goal, or to no event.
    breaks = []
    for event in before - isolated:
        nexts = graph.succ.get(event, set())
        if nexts & (before | ancestors | {goal}):
            continue
        cut_off = ({event} | graph.reach(event, forward=False)) & before
        bridge = next_in_line(event, facts.lines_of_action, ids)
        breaks.append(
            {
                "event": event,
                "label": labels.get(event, ""),
                "links_after_goal": sorted(nexts, key=ids.sort_key),
                "cuts_off": sorted(cut_off, key=ids.sort_key),
                "possible_bridge": bridge,
            }
        )
    breaks.sort(key=lambda b: (-len(b["cuts_off"]), ids.sort_key(b["event"])))
    report["breaks"] = breaks
    for item in breaks:
        event = item["event"]
        where = (
            f"links only to events after the goal ({', '.join(item['links_after_goal'])})"
            if item["links_after_goal"]
            else "has no link to a later event"
        )
        message = (
            f"{event} {item['label']}: {where}. The break cuts off {count(len(item['cuts_off']), 'event')} from the goal: "
            f"{show(item['cuts_off'], ids, limit)}."
        )
        if item["possible_bridge"]:
            message += f" Next event of the same line of action: {item['possible_bridge']} {labels.get(item['possible_bridge'], '')}".rstrip() + "."
        lines = sorted({l.line for l in facts.links if l.target == event or l.source == event})
        finding("warning", "break", message, lines[0] if lines else 0, item["cuts_off"])

    shares: list[dict] = []
    dominators: list[str] = []
    if not cycle and goal in graph.nodes:
        members = ancestors | {goal}
        up, down, total = graph.path_counts(goal, members)
        for event in members:
            value = up.get(event, 0) * down.get(event, 0)
            degree = len(graph.succ.get(event, ())) + len(graph.pred.get(event, ()))
            shares.append({"event": event, "share": round(value / total, 3) if total else 0.0, "degree": degree})
            if total and value == total and event != goal:
                dominators.append(event)
        shares.sort(key=lambda s: (-s["share"], -s["degree"], ids.sort_key(s["event"])))
        report["paths_to_goal"] = total
    report["path_share"] = shares
    report["dominators"] = sorted(dominators, key=ids.sort_key)
    core = [goal] + [p for p in parents if p != goal] + [d for d in sorted(dominators, key=ids.sort_key) if d not in parents]
    report["core_events"] = core
    report["labels"] = {e: labels.get(e, "") for e in sorted(all_events, key=ids.sort_key)}
    return report, findings, graph


def key_diagram(graph: Graph, goal: str, keys: list[str], report: dict, ids: EventIds, path: str, limit: int) -> list[Finding]:
    """The boxes and the arrows of the main diagram for the key events (option --key).

    An arrow A -> B means: B has a path from A, and no other key event lies between them. The arrow is
    direct if a link of the source joins A and B. Else it goes through events that are not key events
    ("via"). The arrow is an inference if one of its links is Inferred or a bridge.
    """
    findings: list[Finding] = []
    labels = report.get("labels", {})

    def finding(severity: str, check: str, message: str, events: list[str] | None = None) -> None:
        findings.append(Finding(severity, check, message, path, 0, sorted(events or [], key=ids.sort_key)))

    unknown = [k for k in keys if k not in labels]
    if unknown:
        raise UsageError(f"--key: the fact file has no event {', '.join(unknown)}")
    chosen = list(dict.fromkeys([goal] + keys))
    if len(chosen) - 1 > MAX_KEY_EVENTS:
        finding(
            "warning",
            "key-budget",
            f"{count(len(chosen) - 1, 'key event')}. One diagram has not more than {MAX_KEY_EVENTS} boxes (AID-08). "
            "Select fewer key events. Put the other events in the table of other events.",
            chosen[1:],
        )
    ancestors = set(report.get("ancestors", []))
    after = set(report.get("after_goal", []))
    no_path = [k for k in chosen[1:] if k not in ancestors and k not in after]
    if no_path:
        finding(
            "warning",
            "key-without-path",
            f"Key events without a path to the goal ({len(no_path)}): {show(no_path, ids, limit, labels)}. "
            "Select another event, or add a bridge if the facts support it.",
            no_path,
        )
    missing_core = [e for e in report.get("core_events", []) if e not in chosen]
    if missing_core:
        finding(
            "warning",
            "core-not-key",
            f"Core events that are not key events ({len(missing_core)}): {show(missing_core, ids, limit, labels)}. "
            "A core event is a parent of the goal, or each path to the goal goes through it.",
            missing_core,
        )
    reach = {k: graph.reach(k) for k in chosen}
    arrows = []
    for a in chosen:
        for b in chosen:
            if a == b or b not in reach[a]:
                continue
            if any(c not in (a, b) and c in reach[a] and b in reach[c] for c in chosen):
                continue  # Another key event lies between a and b.
            nodes = graph.shortest_path(a, b)
            pairs = list(zip(nodes, nodes[1:]))
            links = [name for pair in pairs for name in graph.links.get(pair, [])]
            arrows.append(
                {
                    "from": a,
                    "to": b,
                    "via": nodes[1:-1],
                    "links": links,
                    "inferred": any(graph.is_inferred(x, y) for x, y in pairs),
                }
            )
    arrows.sort(key=lambda r: (ids.sort_key(r["from"]), ids.sort_key(r["to"])))
    if chosen[1:] and not any(r["to"] == goal for r in arrows):
        finding("warning", "key-goal-no-input", "No key event has a path to the goal. Select key events on the paths to the goal.", [goal])
    report["key_diagram"] = {"events": chosen, "arrows": arrows}
    return findings


def mermaid_draft(key: dict, labels: dict[str, str]) -> list[str]:
    """A draft of the main diagram. The writer shortens the labels."""
    lines = ["flowchart TD", "    %% dependencies"]
    for event in key["events"]:
        label = (labels.get(event, "") or event).replace('"', "'")
        lines.append(f'    {event}["{label}"]')
    for arrow in key["arrows"]:
        lines.append(f"    {arrow['from']} {'-.->' if arrow['inferred'] else '-->'} {arrow['to']}")
    return lines


def next_in_line(event: str, lines_of_action: list[tuple[str, list[str]]], ids: EventIds) -> str:
    """The next event with a higher number in a line of action that has the event."""
    number = ids.number(event)
    candidates = []
    for _, events in lines_of_action:
        if event in events:
            later = [e for e in events if ids.number(e) > number and ids.split(e)[0] == ids.split(event)[0]]
            if later:
                candidates.append(min(later, key=ids.number))
    return min(candidates, key=ids.number) if candidates else ""


# ---- Mermaid diagrams ----------------------------------------------------------------------------


@dataclass
class Diagram:
    line: int
    kind: str
    nodes: dict[str, str] = field(default_factory=dict)
    edges: list[tuple[str, str, bool, int]] = field(default_factory=list)  # From, to, dashed, line
    marked: bool = False  # The block has the line "%% dependencies"


def mermaid_blocks(text: str) -> list[tuple[int, list[tuple[int, str]]]]:
    blocks = []
    fence = ""
    current: list[tuple[int, str]] | None = None
    start = 0
    for number, line in enumerate(text.splitlines(), 1):
        match = FENCE_RE.match(line)
        if not fence and match:
            fence = match.group(1)
            if match.group(2).lower() == "mermaid":
                current, start = [], number
            continue
        if fence and line.strip().startswith(fence[0] * len(fence)) and line.strip().strip(fence[0]) == "":
            if current is not None:
                blocks.append((start, current))
            fence, current = "", None
            continue
        if current is not None:
            current.append((number, line))
    return blocks


def strip_node_shapes(line: str, nodes: dict[str, str]) -> str:
    """Replace each node shape such as A["label"] with its ID, and record the label."""
    out: list[str] = []
    position = 0
    while True:
        match = NODE_OPEN_RE.search(line, position)
        if not match:
            out.append(line[position:])
            break
        node, opener = match.group(1), match.group(2)
        label_start = match.end()
        search_from = label_start
        if line[label_start:label_start + 1] == '"':
            quote = line.find('"', label_start + 1)
            search_from = quote + 1 if quote != -1 else len(line)
        ends = [(line.find(c, search_from), c) for c in NODE_CLOSE[opener]]
        ends = [(i, c) for i, c in ends if i != -1]
        if not ends:
            out.append(line[position:])
            break
        close, closer = min(ends)
        label = line[label_start:close].strip().strip('"').strip()
        if label and (node not in nodes or nodes[node] == node):
            nodes[node] = label
        out.append(line[position:match.start()])
        out.append(f" {node} ")
        position = close + len(closer)
    return "".join(out)


def parse_flowchart(start: int, lines: list[tuple[int, str]]) -> Diagram:
    kind = ""
    for _, raw in lines:
        if raw.strip() and not raw.strip().startswith("%%"):
            kind = raw.split()[0]
            break
    diagram = Diagram(start, kind)
    for number, raw in lines:
        for statement in raw.split(";"):
            stripped = statement.strip()
            if not stripped or stripped.startswith("%%"):
                continue
            first = stripped.split()[0]
            if first in SKIP_LINE_WORDS:
                continue
            line = PIPE_LABEL_RE.sub(lambda m: f" {m.group(1)} ", stripped)
            line = strip_node_shapes(line, diagram.nodes)
            line = EDGE_TEXT_RE.sub(lambda m: EDGE_TEXT_REPLACEMENT[m.group(1)], line)
            line = re.sub(r":::[\w-]+", " ", line)
            parts = re.split("(" + LINK_TOKEN + ")", line)
            groups = []
            for index in range(0, len(parts), 2):
                names = [w for w in re.findall(r"[A-Za-z0-9_]+", parts[index]) if w not in FLOW_WORDS]
                groups.append(names)
                for name in names:
                    diagram.nodes.setdefault(name, name)
            for index in range(1, len(parts), 2):
                token = parts[index]
                if token.startswith("~"):
                    continue  # An invisible link shows no relation.
                left, right = groups[(index - 1) // 2], groups[(index + 1) // 2]
                dashed = "." in token
                for a in left:
                    for b in right:
                        diagram.edges.append((a, b, dashed, number))
                        if token.startswith("<") and token.endswith(">"):
                            diagram.edges.append((b, a, dashed, number))
    return diagram


def read_diagrams(path: Path) -> tuple[list[Diagram], int]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise UsageError(f"cannot read {path}: {exc}") from exc
    diagrams = []
    other = 0
    for start, lines in mermaid_blocks(text):
        first = next((l.split()[0] for _, l in lines if l.strip() and not l.strip().startswith("%%")), "")
        if first in ("flowchart", "graph"):
            diagram = parse_flowchart(start, lines)
            diagram.marked = any(DEPENDENCIES_MARKER_RE.match(l) for _, l in lines)
            diagrams.append(diagram)
        else:
            other += 1
    return diagrams, other


def check_document(
    path: Path,
    goal_node: str | None,
    goal_label: str | None,
    goal: str | None,
    facts_graph: Graph | None,
    ids: EventIds,
    limit: int,
    order: str = "id",
    keys: list[str] | None = None,
) -> tuple[dict, list[Finding]]:
    all_diagrams, other = read_diagrams(path)
    findings: list[Finding] = []
    name = str(path)

    def finding(severity: str, check: str, message: str, line: int = 0, events: list[str] | None = None) -> None:
        findings.append(Finding(severity, check, message, name, line, sorted(events or [])))

    marked = [d for d in all_diagrams if d.marked]
    diagrams = marked or all_diagrams
    graph = Graph()
    labels: dict[str, str] = {}
    for diagram in diagrams:
        for node, label in diagram.nodes.items():
            graph.nodes.add(node)
            if node not in labels or labels[node] == node:
                labels[node] = label
        for a, b, _, _ in diagram.edges:
            graph.add(a, b)
    report: dict = {
        "document": name,
        "flowcharts": len(all_diagrams),
        "checked_flowcharts": len(diagrams),
        "marked": bool(marked),
        "other_diagrams": other,
        "nodes": len(graph.nodes),
        "arrows": sum(len(d.edges) for d in diagrams),
    }
    if not all_diagrams:
        finding("warning", "no-flowchart", "The document has no Mermaid flowchart. The check of the path to the goal does not apply.")
        return report, findings

    goals: set[str] = set()
    if goal_node:
        goals = {goal_node} if goal_node in graph.nodes else set()
        wanted = f"node {goal_node}"
    elif goal_label:
        try:
            pattern = re.compile(goal_label, re.IGNORECASE)
        except re.error as exc:
            raise UsageError(f"--goal-label: incorrect pattern: {exc}") from exc
        goals = {n for n in graph.nodes if pattern.search(labels.get(n, ""))}
        wanted = f"a node with a label that matches \"{goal_label}\""
    else:
        goals = {goal} if goal and goal in graph.nodes else set()
        wanted = f"node {goal}"
    report["goal_nodes"] = [{"node": g, "label": labels.get(g, "")} for g in sorted(goals)]
    scope = "diagram of dependencies (marked with %% dependencies)" if marked else "diagram"
    if not goals:
        finding(
            "error",
            "goal-missing",
            f"No {scope} has {wanted}. The reader cannot see how the events lead to the goal. Add the goal to the main diagram.",
            diagrams[0].line,
        )
        return report, findings

    ancestors: set[str] = set()
    descendants: set[str] = set()
    for g in goals:
        ancestors |= graph.reach(g, forward=False)
        descendants |= graph.reach(g, forward=True)
    ancestors -= goals
    after = set(descendants)
    if order == "id":
        # A node ID with the prefix of the goal and a higher number is an event after the goal (E47 after E46).
        for g in goals:
            prefix, number = ids.split(g)
            if number < 0:
                continue
            for node in graph.nodes:
                node_prefix, node_number = ids.split(node)
                if node_prefix == prefix and node_number > number:
                    after.add(node)
    after -= goals | ancestors
    inputs = sorted({a for g in goals for a in graph.pred.get(g, set()) if a not in goals})
    cut_off = graph.nodes - ancestors - after - goals
    report.update(
        {
            "arrows_into_goal": len(inputs),
            "reach_goal": len(ancestors),
            "after_goal": sorted(after),
            "cut_off": [{"node": n, "label": labels.get(n, "")} for n in sorted(cut_off)],
            "diagrams": [],
        }
    )
    for diagram in diagrams:
        report["diagrams"].append(
            {
                "line": diagram.line,
                "nodes": len(diagram.nodes),
                "arrows": len(diagram.edges),
                "has_goal": bool(goals & set(diagram.nodes)),
                "cut_off": sorted(cut_off & set(diagram.nodes)),
            }
        )
    goal_text = ", ".join(f"{g} \"{labels.get(g, '')}\"" for g in sorted(goals))
    goal_lines = [d.line for d in diagrams if goals & set(d.nodes)]
    if not inputs:
        finding(
            "error",
            "goal-no-input",
            f"AID-08: no arrow goes into the goal {goal_text}. Draw the arrows from the events that made the goal possible.",
            goal_lines[0] if goal_lines else diagrams[0].line,
        )
    if cut_off:
        by_diagram = defaultdict(list)
        for diagram in diagrams:
            for node in diagram.nodes:
                if node in cut_off:
                    by_diagram[diagram.line].append(node)
        hint = (
            ""
            if marked
            else " If a flowchart is not a diagram of dependencies (for example a family tree), add the line "
            "\"%% dependencies\" to each diagram of dependencies. Then the script checks only the marked diagrams."
        )
        for line, nodes in sorted(by_diagram.items()):
            shown = "; ".join(f"{n} \"{labels.get(n, '')}\"" for n in sorted(nodes)[: limit if limit > 0 else None])
            more = f", and {len(nodes) - limit} more" if 0 < limit < len(nodes) else ""
            finding(
                "error",
                "cut-off",
                f"AID-08: boxes without a path to the goal that do not come after the goal ({len(nodes)}): {shown}{more}. "
                "Add the arrow to the next event, or a dashed arrow for an inferred sequence." + hint,
                line,
                nodes,
            )
    if facts_graph is not None:
        for diagram in diagrams:
            for a, b, dashed, line in diagram.edges:
                if not (ids.event_full.match(a) and ids.event_full.match(b)):
                    continue
                if a in facts_graph.nodes and b in facts_graph.nodes and b not in facts_graph.reach(a):
                    finding(
                        "warning",
                        "unsupported-arrow",
                        f"Arrow {a} -> {b}: the links of the fact file give no path from {a} to {b}."
                        + ("" if dashed else " If the arrow is an inference, draw it dashed and record it as a bridge."),
                        line,
                        [a, b],
                    )
    if keys:
        missing = [k for k in keys if k not in graph.nodes]
        if missing:
            finding(
                "warning",
                "key-not-in-diagram",
                f"Key events that no {scope} shows ({len(missing)}): {', '.join(missing)}. The main diagram shows each key event.",
                diagrams[0].line,
                missing,
            )
    return report, findings


# ---- Output --------------------------------------------------------------------------------------


def text_report(facts_report: dict | None, documents: list[dict], findings: list[Finding], ids: EventIds, limit: int) -> str:
    out: list[str] = []
    if facts_report:
        r = facts_report
        labels = r.get("labels", {})
        out.append(f"Fact file: {r['facts']}")
        out.append(
            f"Links: {r['link_rows']} rows, {r['links']} links between events ({r['stated']} Stated, {r['inferred']} Inferred), "
            f"{count(len(r['bridges']), 'bridge')}"
        )
        if "events" in r:
            out.append(f"Events: {r['events']}, with links: {r['events_with_links']}")
            out.append(f"Goal: {r['goal']} {r['goal_label']}".rstrip())
            parents = ", ".join(f"{p['event']} ({', '.join(p['links'])})" for p in r["parents_of_goal"]) or "none"
            out.append(f"  Parents of the goal: {parents}")
            out.append(f"  Ancestors of the goal: {len(r['ancestors'])} of {r['events_before_goal']} events before the goal")
            out.append(f"  After the goal: {len(r['after_goal'])} ({show(r['after_goal'], ids, limit)})")
            if r["bridges"]:
                out.append("  Bridges: " + ", ".join(f"{b['from']} -> {b['to']}" for b in r["bridges"]))
            if r.get("path_share"):
                out.append(f"  Paths to the goal: {r.get('paths_to_goal', 0)}")
                out.append("  Path share (ancestors of the goal, highest first):")
                for item in r["path_share"][: limit if limit > 0 else None]:
                    out.append(f"    {item['share']:.2f}  {item['event']} {labels.get(item['event'], '')}  (links: {item['degree']})".rstrip())
                if 0 < limit < len(r["path_share"]):
                    out.append(f"    ... {len(r['path_share']) - limit} more (use --show 0 or --format json)")
                out.append("  Core events (goal, parents of the goal, share 1.0): " + ", ".join(r["core_events"]))
            key = r.get("key_diagram")
            if key:
                out.append(f"  Main diagram: the goal and {count(len(key['events']) - 1, 'key event')}, {count(len(key['arrows']), 'arrow')}")
                for arrow in key["arrows"]:
                    via = f" via {', '.join(arrow['via'])}" if arrow["via"] else ""
                    kind = ", inferred: dashed line" if arrow["inferred"] else ""
                    out.append(f"    {arrow['from']} -> {arrow['to']}{via} ({', '.join(arrow['links'])}{kind})")
                out.append("  Draft of the main diagram (shorten the labels):")
                out.extend("    " + line for line in mermaid_draft(key, labels))
        out.append("")
    for d in documents:
        out.append(f"Document: {d['document']}")
        marked = ", marked with %% dependencies" if d.get("marked") else ""
        out.append(
            f"  Flowcharts: {d['flowcharts']}, checked: {d.get('checked_flowcharts', d['flowcharts'])}{marked}, "
            f"nodes: {d['nodes']}, arrows: {d['arrows']}"
        )
        if d.get("goal_nodes"):
            out.append("  Goal: " + ", ".join(f"{g['node']} \"{g['label']}\"" for g in d["goal_nodes"]))
            out.append(
                f"  Arrows into the goal: {d['arrows_into_goal']}, nodes with a path to the goal: {d['reach_goal']}, "
                f"after the goal: {len(d['after_goal'])}, cut off: {len(d['cut_off'])}"
            )
            for item in d["diagrams"]:
                flag = "goal" if item["has_goal"] else "no goal"
                out.append(f"    Diagram at line {item['line']}: {item['nodes']} nodes, {item['arrows']} arrows, {flag}, cut off: {len(item['cut_off'])}")
        out.append("")
    errors = sum(1 for f in findings if f.severity == "error")
    warnings = len(findings) - errors
    out.append(f"Findings: {count(errors, 'error')}, {count(warnings, 'warning')}")
    for f in findings:
        place = f"{f.file}:{f.line}" if f.line else f.file
        out.append(f"{'E' if f.severity == 'error' else 'W'} {f.check:<18} {place}")
        out.append(f"    {f.message}")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check the graph of causal links of a fact file and the dependency diagrams of a document (AID-08).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("Usage:", 1)[1] if __doc__ else None,
    )
    parser.add_argument("--facts", help="fact file with a table of causal links")
    parser.add_argument("--goal", help="event ID of the goal, for example E46")
    parser.add_argument("--bridge", action="append", default=[], metavar="FROM:TO", help="add a link that the fact file does not state")
    parser.add_argument("--key", action="append", default=[], metavar="E01,E04,...", help="key events: give the arrows of the main diagram")
    parser.add_argument("--order", choices=["id", "none"], default="id", help="id: a higher event number is later in time")
    parser.add_argument("--document", action="append", default=[], help="document with Mermaid flowcharts (repeat for more documents)")
    parser.add_argument("--goal-node", help="node ID of the goal in the diagrams")
    parser.add_argument("--goal-label", help="regular expression that matches the label of the goal node")
    parser.add_argument("--event-pattern", default=DEFAULT_EVENT_PATTERN, help=f"pattern of an event ID (default {DEFAULT_EVENT_PATTERN})")
    parser.add_argument("--link-pattern", default=DEFAULT_LINK_PATTERN, help=f"pattern of a link ID (default {DEFAULT_LINK_PATTERN})")
    parser.add_argument("--format", choices=["text", "json"], default="text")
    parser.add_argument("--show", type=int, default=15, help="number of items in a list of the text output (0 = all)")
    args = parser.parse_args(argv)

    try:
        if not args.facts and not args.document:
            raise UsageError("give --facts, --document, or both")
        if args.facts and not args.goal:
            raise UsageError("--facts needs --goal")
        ids = EventIds(args.event_pattern, args.link_pattern)
        if args.goal and not ids.event_full.match(args.goal):
            raise UsageError(f"--goal {args.goal}: this is not an event ID")
        bridges = [parse_bridge(b, ids) for b in args.bridge]
        if bridges and not args.facts:
            raise UsageError("--bridge needs --facts")
        keys = [k for item in args.key for k in re.split(r"[\s,;]+", item.strip()) if k]
        if keys and not args.facts:
            raise UsageError("--key needs --facts")
        for k in keys:
            if not ids.event_full.match(k):
                raise UsageError(f"--key {k}: this is not an event ID")
        if args.document and not (args.goal_node or args.goal_label or args.goal):
            raise UsageError("--document needs --goal-node, --goal-label, or --goal")
        findings: list[Finding] = []
        facts_report = None
        facts_graph = None
        if args.facts:
            facts = read_facts(Path(args.facts), ids)
            facts_report, found, facts_graph = check_facts_graph(facts, args.goal, bridges, args.order, ids, args.show)
            findings.extend(found)
            if keys and facts.rows:
                findings.extend(key_diagram(facts_graph, args.goal, keys, facts_report, ids, facts.path, args.show))
        documents = []
        for document in args.document:
            report, found = check_document(
                Path(document), args.goal_node, args.goal_label, args.goal, facts_graph, ids, args.show, args.order, keys
            )
            documents.append(report)
            findings.extend(found)
    except UsageError as exc:
        print(f"check_graph.py: error: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        print(json.dumps({"facts": facts_report, "documents": documents, "findings": [asdict(f) for f in findings]}, ensure_ascii=False, indent=2))
    else:
        print(text_report(facts_report, documents, findings, ids, args.show))
    return 1 if any(f.severity == "error" for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
