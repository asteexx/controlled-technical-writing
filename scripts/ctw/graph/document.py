"""The diagrams of dependencies of a document: each box has a path to the goal (AID-08)."""

from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

from ctw.console import UsageError
from ctw.graph.events import EventIds
from ctw.graph.model import Finding, Findings, Graph
from ctw.mermaid import Diagram, mermaid_blocks, parse_flowchart

DEPENDENCIES_MARKER_RE = re.compile(r"^\s*%%\s*dependencies\b", re.IGNORECASE)


def read_diagrams(path: Path) -> tuple[list[Diagram], int]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise UsageError(f"cannot read {path}: {exc}") from exc
    diagrams = []
    other = 0
    for block in mermaid_blocks(text):
        lines = [(line.number, line.text) for line in block.diagram]
        first = next((l.split()[0] for _, l in lines if l.strip() and not l.strip().startswith("%%")), "")
        if first in ("flowchart", "graph"):
            diagram = parse_flowchart(block.line, lines)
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
    findings = Findings(str(path))
    marked = [d for d in all_diagrams if d.marked]
    diagrams = marked or all_diagrams
    graph, labels = merge_diagrams(diagrams)
    report: dict = {
        "document": str(path),
        "flowcharts": len(all_diagrams),
        "checked_flowcharts": len(diagrams),
        "marked": bool(marked),
        "other_diagrams": other,
        "nodes": len(graph.nodes),
        "arrows": sum(len(d.edges) for d in diagrams),
    }
    if not all_diagrams:
        findings.add("warning", "no-flowchart", "The document has no Mermaid flowchart. The check of the path to the goal does not apply.")
        return report, findings.items

    goals, wanted = find_goals(graph, labels, goal_node, goal_label, goal)
    report["goal_nodes"] = [{"node": g, "label": labels.get(g, "")} for g in sorted(goals)]
    scope = "diagram of dependencies (marked with %% dependencies)" if marked else "diagram"
    if not goals:
        findings.add(
            "error",
            "goal-missing",
            f"No {scope} has {wanted}. The reader cannot see how the events lead to the goal. Add the goal to the main diagram.",
            diagrams[0].line,
        )
        return report, findings.items

    ancestors = set().union(*(graph.reach(g, forward=False) for g in goals)) - goals
    after = nodes_after(graph, goals, order, ids) - goals - ancestors
    inputs = {a for g in goals for a in graph.pred.get(g, set()) if a not in goals}
    cut_off = graph.nodes - ancestors - after - goals
    report.update(
        {
            "arrows_into_goal": len(inputs),
            "reach_goal": len(ancestors),
            "after_goal": sorted(after),
            "cut_off": [{"node": n, "label": labels.get(n, "")} for n in sorted(cut_off)],
            "diagrams": [diagram_report(diagram, goals, cut_off) for diagram in diagrams],
        }
    )
    if not inputs:
        goal_text = ", ".join(f"{g} \"{labels.get(g, '')}\"" for g in sorted(goals))
        findings.add(
            "error",
            "goal-no-input",
            f"AID-08: no arrow goes into the goal {goal_text}. Draw the arrows from the events that made the goal possible.",
            next((d.line for d in diagrams if goals & set(d.nodes)), diagrams[0].line),
        )
    report_cut_off(diagrams, cut_off, labels, limit, bool(marked), findings)
    if facts_graph is not None:
        report_unsupported_arrows(diagrams, facts_graph, ids, findings)
    missing = [k for k in keys or [] if k not in graph.nodes]
    if missing:
        findings.add(
            "warning",
            "key-not-in-diagram",
            f"Key events that no {scope} shows ({len(missing)}): {', '.join(missing)}. The main diagram shows each key event.",
            diagrams[0].line,
            missing,
        )
    return report, findings.items


def diagram_report(diagram: Diagram, goals: set[str], cut_off: set[str]) -> dict:
    return {
        "line": diagram.line,
        "nodes": len(diagram.nodes),
        "arrows": len(diagram.edges),
        "has_goal": bool(goals & set(diagram.nodes)),
        "cut_off": sorted(cut_off & set(diagram.nodes)),
    }


def merge_diagrams(diagrams: list[Diagram]) -> tuple[Graph, dict[str, str]]:
    """One graph for all diagrams, and the label of each node. The same ID in two diagrams is the same event."""
    graph = Graph()
    labels: dict[str, str] = {}
    for diagram in diagrams:
        for node, label in diagram.nodes.items():
            graph.nodes.add(node)
            if node not in labels or labels[node] == node:
                labels[node] = label
        for a, b, _, _ in diagram.edges:
            graph.add(a, b)
    return graph, labels


def find_goals(
    graph: Graph, labels: dict[str, str], goal_node: str | None, goal_label: str | None, goal: str | None
) -> tuple[set[str], str]:
    """The nodes of the goal, and the text for a message if there is no such node."""
    if goal_label and not goal_node:
        try:
            pattern = re.compile(goal_label, re.IGNORECASE)
        except re.error as exc:
            raise UsageError(f"--goal-label: incorrect pattern: {exc}") from exc
        return {n for n in graph.nodes if pattern.search(labels.get(n, ""))}, f"a node with a label that matches \"{goal_label}\""
    node = goal_node or goal
    return ({node} if node and node in graph.nodes else set()), f"node {node}"


def nodes_after(graph: Graph, goals: set[str], order: str, ids: EventIds) -> set[str]:
    """The nodes that a path from the goal reaches. With the order of the IDs, E47 also comes after the goal E46."""
    after = set().union(*(graph.reach(g, forward=True) for g in goals))
    for goal in goals if order == "id" else ():
        prefix, number = ids.split(goal)
        if number >= 0:
            after |= {node for node in graph.nodes if ids.split(node)[0] == prefix and ids.split(node)[1] > number}
    return after


def report_cut_off(
    diagrams: list[Diagram], cut_off: set[str], labels: dict[str, str], limit: int, marked: bool, findings: Findings
) -> None:
    """One finding for each diagram with boxes that have no path to the goal and do not come after it."""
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
        findings.add(
            "error",
            "cut-off",
            f"AID-08: boxes without a path to the goal that do not come after the goal ({len(nodes)}): {shown}{more}. "
            "Add the arrow to the next event, or a dashed arrow for an inferred sequence." + hint,
            line,
            nodes,
        )


def report_unsupported_arrows(diagrams: list[Diagram], facts_graph: Graph, ids: EventIds, findings: Findings) -> None:
    """Arrows between two events of the fact file whose links give no path."""
    for diagram in diagrams:
        for a, b, dashed, line in diagram.edges:
            if not (ids.event_full.match(a) and ids.event_full.match(b)):
                continue
            if a in facts_graph.nodes and b in facts_graph.nodes and b not in facts_graph.reach(a):
                findings.add(
                    "warning",
                    "unsupported-arrow",
                    f"Arrow {a} -> {b}: the links of the fact file give no path from {a} to {b}."
                    + ("" if dashed else " If the arrow is an inference, draw it dashed and record it as a bridge."),
                    line,
                    [a, b],
                )
