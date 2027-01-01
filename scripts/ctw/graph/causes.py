"""The causes of the goal: the path of each event to the goal, the breaks in the chain, and the key events."""

from __future__ import annotations

from dataclasses import dataclass

from ctw.console import UsageError
from ctw.graph.events import EventIds, FactFile
from ctw.graph.model import Finding, Findings, Graph, count, show

MAX_KEY_EVENTS = 15  # One diagram has not more than 15 boxes (AID-08).


@dataclass
class EventGroups:
    """The events of the fact file, seen from the goal."""

    ancestors: set[str]  # They have a path to the goal.
    after: set[str]  # They come after the goal.
    before: set[str]  # They come before the goal and have no path to it.
    isolated: set[str]  # They have no link.
    parents: list[str]  # They have a link to the goal.


def check_facts_graph(
    facts: FactFile, goal: str, bridges: list[tuple[str, str]], order: str, ids: EventIds, limit: int
) -> tuple[dict, list[Finding], Graph]:
    findings = Findings(facts.path, ids.sort_key)
    labels = facts.events
    graph = Graph()
    for link in facts.links:
        graph.add(link.source, link.target, link.link_id, link.status != "stated")
    report: dict = {
        "facts": facts.path,
        "goal": goal,
        "goal_label": labels.get(goal, ""),
        "link_rows": facts.rows,
        "links": len(facts.links),
        "stated": sum(1 for link in facts.links if link.status == "stated"),
        "inferred": sum(1 for link in facts.links if link.status == "inferred"),
        "bridges": [],
        "events_defined": len(facts.defined),
    }
    if not facts.rows:
        findings.add(
            "warning",
            "no-links",
            "The fact file has no table of causal links with link IDs. The script cannot check the path to the goal. "
            "Build the chain from the goal back to the first cause by hand, from the sections about causes.",
        )
        return report, findings.items, graph
    all_events = set(graph.nodes) | facts.defined
    if goal not in all_events:
        raise UsageError(f"--goal {goal}: the fact file has no event with this ID")

    check_rows(facts, graph, ids, findings)
    for source, target in bridges:
        add_bridge(graph, source, target, all_events, order, ids, findings)
        report["bridges"].append({"from": source, "to": target})
    cycle = graph.cycle_nodes()
    if cycle:
        findings.add(
            "error",
            "cycle",
            f"The links make a cycle through {show(cycle, ids, limit)}. A dependency graph must have no cycle. "
            "Correct the links. The script does not calculate the path shares.",
            events=cycle,
        )

    groups = split_events(graph, facts, goal, order, ids)
    report.update(
        {
            "events": len(all_events),
            "events_with_links": len(graph.nodes),
            "events_before_goal": len(groups.ancestors) + len(groups.before),
            "parents_of_goal": [{"event": p, "links": graph.links[(p, goal)]} for p in groups.parents],
            "ancestors": sorted(groups.ancestors, key=ids.sort_key),
            "after_goal": sorted(groups.after, key=ids.sort_key),
            "before_goal_without_path": sorted(groups.before - groups.isolated, key=ids.sort_key),
            "isolated": sorted(groups.isolated, key=ids.sort_key),
        }
    )
    if not groups.parents:
        findings.add(
            "error",
            "goal-no-input",
            f"No link goes into the goal {goal}. Each chain stops before the goal. Add the missing link, or a bridge.",
            events=[goal],
        )
    if groups.isolated:
        findings.add(
            "warning",
            "isolated",
            f"Events without links ({len(groups.isolated)}): {show(groups.isolated, ids, limit, labels)}. "
            "Make sure that the question does not need them.",
            events=groups.isolated,
        )
    report["breaks"] = find_breaks(graph, facts, groups, goal, ids)
    for item in report["breaks"]:
        report_break(item, facts, ids, limit, findings)
    add_path_shares(report, graph, groups, goal, bool(cycle), ids)
    report["labels"] = {e: labels.get(e, "") for e in sorted(all_events, key=ids.sort_key)}
    return report, findings.items, graph


def check_rows(facts: FactFile, graph: Graph, ids: EventIds, findings: Findings) -> None:
    """Rows of the link table that the script cannot follow, and events that no fact defines."""
    for link_id, line, text in facts.outcome_rows:
        findings.add(
            "warning",
            "outcome-row",
            f"{link_id}: the later event has no event ID (\"{text}\"). The script cannot follow this link. "
            "Check the link by hand, or give the outcome an event ID.",
            line,
        )
    for link_id, line, text in facts.source_rows:
        findings.add("warning", "source-row", f"{link_id}: the earlier event has no event ID (\"{text}\").", line)
    for event in sorted(graph.nodes - facts.defined, key=ids.sort_key) if facts.defined else []:
        line = min(link.line for link in facts.links if event in (link.source, link.target))
        findings.add("error", "unknown-event", f"{event}: a link names this event, but no fact defines it.", line, [event])


def add_bridge(graph: Graph, source: str, target: str, events: set[str], order: str, ids: EventIds, findings: Findings) -> None:
    """Add a link that the fact file does not state (option --bridge)."""
    for event in (source, target):
        if event not in events:
            raise UsageError(f"--bridge {source}:{target}: the fact file has no event {event}")
    if target in graph.reach(source):
        findings.add(
            "warning",
            "bridge-redundant",
            f"Bridge {source} -> {target}: the links of the fact file already give a path. Remove the bridge.",
            events=[source, target],
        )
    if order == "id" and ids.number(source) >= ids.number(target):
        findings.add(
            "warning",
            "bridge-order",
            f"Bridge {source} -> {target}: the later event has a lower number. Make sure that the order is correct.",
            events=[source, target],
        )
    graph.add(source, target, "bridge", True)


def split_events(graph: Graph, facts: FactFile, goal: str, order: str, ids: EventIds) -> EventGroups:
    all_events = set(graph.nodes) | facts.defined
    ancestors = graph.reach(goal, forward=False)
    after = set(graph.reach(goal, forward=True))
    if order == "id":
        goal_number = ids.number(goal)
        after |= {e for e in all_events if ids.number(e) > goal_number and ids.split(e)[0] == ids.split(goal)[0]}
    after -= ancestors | {goal}
    return EventGroups(
        ancestors=ancestors,
        after=after,
        before=all_events - ancestors - after - {goal},
        isolated={e for e in facts.defined if e not in graph.nodes},
        parents=sorted(graph.pred.get(goal, set()), key=ids.sort_key),
    )


def find_breaks(graph: Graph, facts: FactFile, groups: EventGroups, goal: str, ids: EventIds) -> list[dict]:
    """Events before the goal whose links lead only to events after the goal, or to no event. The largest break is first."""
    breaks = []
    for event in groups.before - groups.isolated:
        nexts = graph.succ.get(event, set())
        if nexts & (groups.before | groups.ancestors | {goal}):
            continue
        cut_off = ({event} | graph.reach(event, forward=False)) & groups.before
        breaks.append(
            {
                "event": event,
                "label": facts.events.get(event, ""),
                "links_after_goal": sorted(nexts, key=ids.sort_key),
                "cuts_off": sorted(cut_off, key=ids.sort_key),
                "possible_bridge": next_in_line(event, facts.lines_of_action, ids),
            }
        )
    breaks.sort(key=lambda b: (-len(b["cuts_off"]), ids.sort_key(b["event"])))
    return breaks


def report_break(item: dict, facts: FactFile, ids: EventIds, limit: int, findings: Findings) -> None:
    event, bridge = item["event"], item["possible_bridge"]
    where = (
        f"links only to events after the goal ({', '.join(item['links_after_goal'])})"
        if item["links_after_goal"]
        else "has no link to a later event"
    )
    message = (
        f"{event} {item['label']}: {where}. The break cuts off {count(len(item['cuts_off']), 'event')} from the goal: "
        f"{show(item['cuts_off'], ids, limit)}."
    )
    if bridge:
        message += f" Next event of the same line of action: {bridge} {facts.events.get(bridge, '')}".rstrip() + "."
    lines = [link.line for link in facts.links if event in (link.source, link.target)]
    findings.add("warning", "break", message, min(lines, default=0), item["cuts_off"])


def add_path_shares(report: dict, graph: Graph, groups: EventGroups, goal: str, has_cycle: bool, ids: EventIds) -> None:
    """The share of the paths to the goal that go through each event, and the core events.

    A core event is the goal, a parent of the goal, or an event with the share 1.0."""
    shares: list[dict] = []
    dominators: list[str] = []
    if not has_cycle and goal in graph.nodes:
        members = groups.ancestors | {goal}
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
    report["core_events"] = list(dict.fromkeys([goal, *groups.parents, *report["dominators"]]))


def key_diagram(graph: Graph, goal: str, keys: list[str], report: dict, ids: EventIds, path: str, limit: int) -> list[Finding]:
    """The boxes and the arrows of the main diagram for the key events (option --key)."""
    findings = Findings(path, ids.sort_key)
    unknown = [k for k in keys if k not in report.get("labels", {})]
    if unknown:
        raise UsageError(f"--key: the fact file has no event {', '.join(unknown)}")
    chosen = list(dict.fromkeys([goal] + keys))
    check_keys(chosen, report, ids, limit, findings)
    arrows = key_arrows(graph, chosen, ids)
    if chosen[1:] and not any(r["to"] == goal for r in arrows):
        findings.add(
            "warning", "key-goal-no-input",
            "No key event has a path to the goal. Select key events on the paths to the goal.", events=[goal],
        )
    report["key_diagram"] = {"events": chosen, "arrows": arrows}
    return findings.items


def check_keys(chosen: list[str], report: dict, ids: EventIds, limit: int, findings: Findings) -> None:
    """The number of key events, and the events that are missing or have no path. The first item of CHOSEN is the goal."""
    labels = report.get("labels", {})
    if len(chosen) - 1 > MAX_KEY_EVENTS:
        findings.add(
            "warning",
            "key-budget",
            f"{count(len(chosen) - 1, 'key event')}. One diagram has not more than {MAX_KEY_EVENTS} boxes (AID-08). "
            "Select fewer key events. Put the other events in the table of other events.",
            events=chosen[1:],
        )
    connected = set(report.get("ancestors", [])) | set(report.get("after_goal", []))
    no_path = [k for k in chosen[1:] if k not in connected]
    if no_path:
        findings.add(
            "warning",
            "key-without-path",
            f"Key events without a path to the goal ({len(no_path)}): {show(no_path, ids, limit, labels)}. "
            "Select another event, or add a bridge if the facts support it.",
            events=no_path,
        )
    missing_core = [e for e in report.get("core_events", []) if e not in chosen]
    if missing_core:
        findings.add(
            "warning",
            "core-not-key",
            f"Core events that are not key events ({len(missing_core)}): {show(missing_core, ids, limit, labels)}. "
            "A core event is a parent of the goal, or each path to the goal goes through it.",
            events=missing_core,
        )


def key_arrows(graph: Graph, chosen: list[str], ids: EventIds) -> list[dict]:
    """The arrows between the key events.

    An arrow A -> B means: B has a path from A, and no other key event lies between them. The arrow is
    direct if a link of the source joins A and B. Else it goes through events that are not key events
    ("via"). The arrow is an inference if one of its links is Inferred or a bridge.
    """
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
            arrows.append(
                {
                    "from": a,
                    "to": b,
                    "via": nodes[1:-1],
                    "links": [name for pair in pairs for name in graph.links.get(pair, [])],
                    "inferred": any(graph.is_inferred(x, y) for x, y in pairs),
                }
            )
    arrows.sort(key=lambda r: (ids.sort_key(r["from"]), ids.sort_key(r["to"])))
    return arrows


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
