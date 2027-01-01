"""The rules for Mermaid diagrams (AID-08)."""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from ctw.console import UsageError
from ctw.lint.page import Page
from ctw.mermaid import (
    EDGE_TEXT_RE,
    FLOW_DIRECTIONS,
    FLOW_KEYWORDS,
    MERMAID_TYPES,
    NODE_CLOSE,
    NODE_OPEN_RE,
    count_links,
    link_pairs,
    longest_chain,
    mermaid_blocks,
    sequence_participants,
)
from ctw.wordcount import count_words, has_label_reference, strip_references

MAX_DIAGRAM_NODES = 15
MAX_EDGE_LABEL_WORDS = 4
MAX_LINKS_PER_NODE = 1.2
MIN_LINKS_FOR_DENSITY = 8  # A small diagram can have more links for each box.
MAX_SEQUENCE_PARTICIPANTS = 6  # Each participant is a column of about 200 px.
MAX_BOXES_IN_ROW = 4  # A chain in a flowchart LR or RL: each box is about 200 px wide, and a page is about 900 px.


def check_mermaid(page: Page) -> None:
    for block in mermaid_blocks(page.doc.text):
        start = page.doc.line_starts[block.line - 1]
        if any(a <= start < b for a, b in page.doc.ignore_spans):
            continue
        body = [
            (page.doc.line_starts[line.number - 1] + line.column, line.text)
            for line in block.diagram
            if line.text.strip() and not line.text.strip().startswith("%%")
        ]
        if not body:
            page.add("error", "AID-08", start, start + 3, "Empty Mermaid block", "Add the diagram or remove the block.")
            continue
        errors_before = count_errors(page)
        known = check_diagram_type(page, start, body)
        if known and page.options.mermaid_cli and count_errors(page) == errors_before:
            check_with_mermaid_cli(page, start, [line.text for line in block.lines])


def count_errors(page: Page) -> int:
    return sum(1 for finding in page.findings if finding.severity == "error")


def check_diagram_type(page: Page, start: int, body: list[tuple[int, str]]) -> bool:
    """The first line gives the type of the diagram. Each type has its own checks. Return False for an unknown type.

    BODY has the offset and the text of each line."""
    offset, first = body[0]
    words = first.split()
    kind = words[0] if words else ""
    if kind not in MERMAID_TYPES:
        page.add(
            "error",
            "AID-08",
            offset,
            offset + len(first),
            f"Unknown Mermaid diagram type \"{kind}\"",
            "Start with a diagram type, for example \"flowchart LR\" or \"sequenceDiagram\".",
        )
        return False
    if kind in ("flowchart", "graph"):
        if len(words) > 1 and words[1] not in FLOW_DIRECTIONS:
            page.add("error", "AID-08", offset, offset + len(first), f"Unknown flowchart direction \"{words[1]}\"", "Use TB, TD, BT, RL, or LR.")
        check_flowchart(page, start, body[1:], words[1] if len(words) > 1 else "TD")
    elif kind == "sequenceDiagram":
        participants = sequence_participants([line for _, line in body[1:]])
        if len(participants) > MAX_SEQUENCE_PARTICIPANTS:
            page.add(
                "warning",
                "AID-08",
                start,
                start + 3,
                f"Sequence diagram has {len(participants)} participants (maximum {MAX_SEQUENCE_PARTICIPANTS})",
                "Each participant is a column, and the diagram gets wide. Divide the events into two diagrams.",
            )
    elif kind in ("classDiagram", "stateDiagram", "stateDiagram-v2"):
        text = "\n".join(re.sub(r"\"[^\"\n]*\"", "", line) for _, line in body)
        if text.count("{") != text.count("}"):
            page.add("error", "AID-08", offset, offset + len(first), "Braces { } are not balanced in the diagram", "Close each block with \"}\".")
    return True


@dataclass
class Flowchart:
    """What the limits for a flowchart need."""

    nodes: set[str] = field(default_factory=set)
    links: int = 0
    pairs: list[tuple[str, str]] = field(default_factory=list)
    referenced: list[str] = field(default_factory=list)  # Labels with a reference, for example "mother of (F189)"
    open_subgraphs: list[int] = field(default_factory=list)  # The offset of each "subgraph" without "end"


def check_flowchart(page: Page, start: int, lines: list[tuple[int, str]], direction: str = "TD") -> None:
    check_flowchart_limits(page, start, read_flowchart(page, lines), direction)


def read_flowchart(page: Page, lines: list[tuple[int, str]]) -> Flowchart:
    """Read each line, and report the errors of the syntax."""
    chart = Flowchart()
    for offset, raw in lines:
        line = raw.rstrip()
        stripped = line.strip()
        first = stripped.split()[0] if stripped else ""
        if first == "end" and stripped == "end":
            if chart.open_subgraphs:
                chart.open_subgraphs.pop()
            else:
                page.add("error", "AID-08", offset, offset + len(line), "\"end\" without \"subgraph\"", "Remove the line or add the subgraph.")
            continue
        if first == "subgraph":
            chart.open_subgraphs.append(offset)
        if first in ("classDef", "class", "style", "linkStyle", "click", "direction"):
            continue
        chart.referenced.extend(check_edge_labels(page, offset, line))
        # Edge labels between pipes are not node labels.
        line = re.sub(r"\|[^|\n]*\|", lambda m: " " * len(m.group(0)), line)
        problem, spans, ids = flowchart_labels(line)
        if problem:
            severity, message, suggestion = problem
            page.add(severity, "AID-08", offset, offset + len(raw.rstrip()), message, suggestion)
            if severity == "error":
                continue
        chart.referenced.extend(line[a:b].strip() for a, b in spans if has_label_reference(line[a:b], bare=False))
        if first == "subgraph":
            continue
        rest = list(line)
        for a, b in spans:
            for index in range(a, b):
                rest[index] = " "
        remainder = re.sub(r":::[\w-]+", " ", "".join(rest))
        remainder = EDGE_TEXT_RE.sub(" --> ", remainder)
        remainder = re.sub(r"\"[^\"]*\"", " ", remainder)
        chart.links += count_links(remainder)
        chart.pairs += link_pairs(remainder)
        for word in re.findall(r"(?<![\w-])[A-Za-z0-9_]+(?![\w])", remainder):
            if word not in FLOW_KEYWORDS and word not in FLOW_DIRECTIONS:
                chart.nodes.add(word)
        chart.nodes.update(ids)
    return chart


def check_flowchart_limits(page: Page, start: int, chart: Flowchart, direction: str) -> None:
    for offset in chart.open_subgraphs:
        page.add("error", "AID-08", offset, offset + 8, "\"subgraph\" without \"end\"", "Add a line \"end\" after the nodes of the subgraph.")
    if len(chart.nodes) > MAX_DIAGRAM_NODES:
        page.add(
            "warning",
            "AID-08",
            start,
            start + 3,
            f"Flowchart has {len(chart.nodes)} nodes (maximum {MAX_DIAGRAM_NODES})",
            "Divide the diagram by the question that it answers. Do not delete or merge items only to meet the limit.",
        )
    chain = longest_chain(chart.pairs) if direction in ("LR", "RL") else 0
    if chain > MAX_BOXES_IN_ROW:
        page.add(
            "warning",
            "AID-08",
            start,
            start + 3,
            f"Flowchart {direction} has a chain of {chain} boxes in one row (maximum {MAX_BOXES_IN_ROW})",
            "Each box is about 200 px wide. The diagram is wider than the page, and the reader sees small text. "
            "Draw the chain top-down (flowchart TD). For events in time, use a timeline.",
        )
    if chart.referenced:
        page.add(
            "warning",
            "AID-08",
            start,
            start + 3,
            f"Diagram has {len(chart.referenced)} labels with a reference, for example \"{chart.referenced[0]}\"",
            "The reader does not know what the reference is. Remove the references from the diagram. "
            "Give them in the text before the diagram or in a line \"Facts:\" under the diagram.",
        )
    if chart.nodes and chart.links >= MIN_LINKS_FOR_DENSITY and chart.links > MAX_LINKS_PER_NODE * len(chart.nodes):
        page.add(
            "warning",
            "AID-08",
            start,
            start + 3,
            f"Flowchart has {chart.links} links for {len(chart.nodes)} nodes (maximum {MAX_LINKS_PER_NODE} for each node)",
            "The lines will cross. For relations, use one star diagram for each main person and a table for the other relations. "
            "For a process, divide it into stages.",
        )


def check_edge_labels(page: Page, offset: int, line: str) -> list[str]:
    """AID-08: long edge labels make a diagram wide. Return the labels that have a reference such as "F189"."""
    labels = [match.group(1) for match in re.finditer(r"\|([^|\n]*)\|", line)]
    for match in EDGE_TEXT_RE.finditer(re.sub(r"\|[^|\n]*\|", " ", line)):
        labels.append(re.sub(r"^(?:--|==|-\.)\s*|\s*(?:-->|---|==>|===|\.->|-\.-|--[ox]|==[ox])$", "", match.group(0)))
    referenced = []
    for label in labels:
        text = label.strip().strip('"')
        if has_label_reference(text):
            referenced.append(text)
        words = count_words(strip_references(text))
        if words > MAX_EDGE_LABEL_WORDS:
            page.add(
                "warning",
                "AID-08",
                offset,
                offset + len(line),
                f"Edge label has {words} words (maximum {MAX_EDGE_LABEL_WORDS})",
                "Shorten the label. Put the details in the text or in a table under the diagram.",
            )
    return referenced


def flowchart_labels(line: str) -> tuple[tuple[str, str, str] | None, list[tuple[int, int]], set[str]]:
    """Parse the node labels of one flowchart line. Return the first problem, the label spans, and the node IDs."""
    spans: list[tuple[int, int]] = []
    ids: set[str] = set()
    warning = None
    position = 0
    while True:
        match = NODE_OPEN_RE.search(line, position)
        if not match:
            break
        opener = match.group(2)
        closers = NODE_CLOSE[opener]
        inner = match.end()
        ids.add(match.group(1))
        if inner < len(line) and line[inner] == '"':
            end_quote = line.find('"', inner + 1)
            if end_quote < 0:
                return ("error", "Quotation mark in a label is not closed", "Close the label with a quotation mark."), spans, ids
            after = line[end_quote + 1 :].lstrip(" ")
            closer = next((c for c in closers if after.startswith(c)), None)
            if closer is None:
                return (
                    ("error", "Text after the quoted label, or the bracket of the node is not closed",
                     f"Write the full label in quotation marks, then \"{closers[0]}\"."),
                    spans,
                    ids,
                )
            end = line.index(closer, end_quote + 1) + len(closer)
            spans.append((match.start(2), end))
            position = end
            continue
        found = [(line.find(c, inner), c) for c in closers if line.find(c, inner) >= 0]
        if not found:
            return ("error", f"Bracket \"{opener}\" of the node is not closed", f"Close the label with \"{closers[0]}\"."), spans, ids
        close_at, closer = min(found)
        content = line[inner:close_at]
        if re.search(r"[()\"\[\]{}]", content):
            return (
                ("error", "Label with brackets or quotation marks is not in quotation marks",
                 "Put the label in quotation marks: A[\"Start (step 1)\"]. Use #quot; for a quotation mark."),
                spans,
                ids,
            )
        if ":" in content and warning is None:
            warning = ("warning", "Label with a colon is not in quotation marks", "Put the label in quotation marks: A[\"Note: text\"].")
        spans.append((match.start(2), close_at + len(closer)))
        position = close_at + len(closer)
    stack = []
    pairs = {")": "(", "]": "[", "}": "{"}
    rest = list(line)
    for a, b in spans:
        for index in range(a, b):
            rest[index] = " "
    for char in re.sub(r"\"[^\"]*\"", "", "".join(rest)):
        if char in "([{":
            stack.append(char)
        elif char in ")]}":
            if not stack or stack.pop() != pairs[char]:
                return ("error", "Brackets are not balanced in the line", "Close each bracket, or put the label in quotation marks."), spans, ids
    if stack:
        return ("error", "Brackets are not balanced in the line", "Close each bracket, or put the label in quotation marks."), spans, ids
    return warning, spans, ids


def check_with_mermaid_cli(page: Page, start: int, lines: list[str]) -> None:
    executable = shutil.which("mmdc")
    if executable is None:
        raise UsageError("--mermaid mmdc: the Mermaid CLI (mmdc) is not on the PATH")
    with tempfile.TemporaryDirectory() as directory:
        source = Path(directory) / "diagram.mmd"
        source.write_text("\n".join(lines) + "\n", encoding="utf-8")
        try:
            result = subprocess.run(
                [executable, "-i", str(source), "-o", str(Path(directory) / "diagram.svg"), "-q"],
                capture_output=True,
                text=True,
                timeout=120,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise UsageError(f"--mermaid mmdc: the Mermaid CLI did not run: {exc}") from exc
    if result.returncode != 0:
        detail = next((line.strip() for line in (result.stderr or result.stdout).splitlines() if line.strip()), "parse error")
        page.add("error", "AID-08", start, start + 3, f"Mermaid CLI cannot parse the diagram: {detail[:120]}", "Correct the diagram syntax.")
