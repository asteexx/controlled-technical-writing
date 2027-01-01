"""The graph of events, and the findings about it."""

from __future__ import annotations

from collections import defaultdict, deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from ctw.graph.events import EventIds


@dataclass
class Finding:
    severity: str  # "error" or "warning"
    check: str
    message: str
    file: str = ""
    line: int = 0
    events: list[str] = field(default_factory=list)


@dataclass
class Findings:
    """The findings of one file."""

    file: str
    sort_key: Callable[[str], object] | None = None  # The order of the events in a finding. None: the alphabet.
    items: list[Finding] = field(default_factory=list)

    def add(self, severity: str, check: str, message: str, line: int = 0, events: Iterable[str] = ()) -> None:
        self.items.append(Finding(severity, check, message, self.file, line, sorted(events, key=self.sort_key)))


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
