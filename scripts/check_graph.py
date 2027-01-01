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
from dataclasses import asdict, dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ctw.console import UsageError, use_utf8_output  # noqa: E402
from ctw.graph.causes import check_facts_graph, key_diagram, mermaid_draft  # noqa: E402
from ctw.graph.document import check_document  # noqa: E402
from ctw.graph.events import (  # noqa: E402
    DEFAULT_EVENT_PATTERN,
    DEFAULT_LINK_PATTERN,
    EventIds,
    parse_bridge,
    read_facts,
)
from ctw.graph.model import Finding, count, show  # noqa: E402
from ctw.mermaid import Diagram, parse_flowchart  # noqa: E402, F401


@dataclass
class EventArguments:
    """The options of the command that name events."""

    ids: EventIds
    bridges: list[tuple[str, str]]
    keys: list[str]


def read_events(args: argparse.Namespace) -> EventArguments:
    """Check the options that depend on each other, and read the event IDs."""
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
    return EventArguments(ids, bridges, keys)


def run_checks(args: argparse.Namespace, events: EventArguments) -> tuple[dict | None, list[dict], list[Finding]]:
    """The report of the fact file, the report of each document, and all findings."""
    findings: list[Finding] = []
    facts_report = facts_graph = None
    if args.facts:
        facts = read_facts(Path(args.facts), events.ids)
        facts_report, found, facts_graph = check_facts_graph(facts, args.goal, events.bridges, args.order, events.ids, args.show)
        findings += found
        if events.keys and facts.rows:
            findings += key_diagram(facts_graph, args.goal, events.keys, facts_report, events.ids, facts.path, args.show)
    documents = []
    for document in args.document:
        report, found = check_document(
            Path(document), args.goal_node, args.goal_label, args.goal, facts_graph, events.ids, args.show, args.order, events.keys
        )
        documents.append(report)
        findings += found
    return facts_report, documents, findings


def facts_lines(r: dict, ids: EventIds, limit: int) -> list[str]:
    """The part of the report about the fact file."""
    out: list[str] = []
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
        if r.get("key_diagram"):
            out += key_lines(r["key_diagram"], labels)
    return out + [""]


def key_lines(key: dict, labels: dict[str, str]) -> list[str]:
    """The arrows between the key events, and a draft of the main diagram."""
    out: list[str] = []
    out.append(f"  Main diagram: the goal and {count(len(key['events']) - 1, 'key event')}, {count(len(key['arrows']), 'arrow')}")
    for arrow in key["arrows"]:
        via = f" via {', '.join(arrow['via'])}" if arrow["via"] else ""
        kind = ", inferred: dashed line" if arrow["inferred"] else ""
        out.append(f"    {arrow['from']} -> {arrow['to']}{via} ({', '.join(arrow['links'])}{kind})")
    out.append("  Draft of the main diagram (shorten the labels):")
    out.extend("    " + line for line in mermaid_draft(key, labels))
    return out


def document_lines(d: dict) -> list[str]:
    """The part of the report about one document."""
    out: list[str] = []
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
    return out


def finding_lines(findings: list[Finding]) -> list[str]:
    out: list[str] = []
    errors = sum(1 for f in findings if f.severity == "error")
    warnings = len(findings) - errors
    out.append(f"Findings: {count(errors, 'error')}, {count(warnings, 'warning')}")
    for f in findings:
        place = f"{f.file}:{f.line}" if f.line else f.file
        out.append(f"{'E' if f.severity == 'error' else 'W'} {f.check:<18} {place}")
        out.append(f"    {f.message}")
    return out


def build_parser() -> argparse.ArgumentParser:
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
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    use_utf8_output()
    try:
        events = read_events(args)
        facts_report, documents, findings = run_checks(args, events)
    except UsageError as exc:
        print(f"check_graph.py: error: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps({"facts": facts_report, "documents": documents, "findings": [asdict(f) for f in findings]}, ensure_ascii=False, indent=2))
    else:
        out = facts_lines(facts_report, events.ids, args.show) if facts_report else []
        for report in documents:
            out += document_lines(report)
        print("\n".join(out + finding_lines(findings)))
    return 1 if any(f.severity == "error" for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
