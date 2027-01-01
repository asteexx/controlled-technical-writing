"""The Mermaid diagrams of a Markdown text."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ctw.markdown import QUOTE_PREFIX_RE, fences

# Mermaid diagrams (AID-08).
MERMAID_TYPES = {
    "flowchart", "graph", "sequenceDiagram", "stateDiagram", "stateDiagram-v2", "classDiagram", "erDiagram",
    "gantt", "timeline", "mindmap", "pie", "journey", "gitGraph", "quadrantChart", "requirementDiagram",
    "C4Context", "C4Container", "C4Component", "C4Dynamic", "C4Deployment", "sankey-beta", "xychart-beta",
    "block-beta", "packet-beta", "architecture-beta", "kanban",
}
FLOW_DIRECTIONS = {"TB", "TD", "BT", "RL", "LR"}
FLOW_KEYWORDS = {"subgraph", "end", "direction", "flowchart", "graph", "classDef", "class", "style", "linkStyle", "click"}
CHAIN_SEARCH_LIMIT = 20_000  # Steps of the search for the longest chain in a flowchart with loops
SEQUENCE_DECLARATION_RE = re.compile(r"^\s*(?:create\s+)?(?:participant|actor)\s+(.+?)(?:\s+as\s+.*)?\s*$")
SEQUENCE_MESSAGE_RE = re.compile(r"^\s*([^\s:<>+-][^:<>]*?)\s*(?:<<)?--?(?:>>|>|x|\))\s*[+-]?\s*([^:]+?)\s*:")

# The syntax of a flowchart.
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


@dataclass(frozen=True)
class DiagramLine:
    number: int  # The line of the document, from 1
    column: int  # The number of characters before the text: the marks of a quotation
    text: str


@dataclass(frozen=True)
class MermaidBlock:
    line: int  # The line of the opening fence, from 1
    lines: tuple[DiagramLine, ...]  # All lines between the fences
    diagram: tuple[DiagramLine, ...]  # The lines without the front matter. Empty: the front matter is not closed.


def mermaid_blocks(text: str) -> list[MermaidBlock]:
    """The closed code blocks with the language "mermaid", also in a quotation."""
    lines = text.split("\n")
    blocks = []
    for fence in fences(lines):
        if fence.info != "mermaid" or fence.last is None:
            continue
        body = []
        for index in range(fence.first + 1, fence.last):
            prefix = QUOTE_PREFIX_RE.match(lines[index])
            column = prefix.end() if prefix else 0
            body.append(DiagramLine(index + 1, column, lines[index][column:]))
        blocks.append(MermaidBlock(fence.first + 1, tuple(body), without_front_matter(tuple(body))))
    return blocks


def without_front_matter(lines: tuple[DiagramLine, ...]) -> tuple[DiagramLine, ...]:
    """Remove the configuration of the diagram: the lines from "---" to the next "---" before the diagram."""
    content = [index for index, line in enumerate(lines) if line.text.strip() and not line.text.strip().startswith("%%")]
    if not content or lines[content[0]].text.strip() != "---":
        return lines
    close = next((index for index in content[1:] if lines[index].text.strip() == "---"), None)
    return () if close is None else lines[close + 1 :]


@dataclass
class Diagram:
    line: int
    kind: str
    nodes: dict[str, str] = field(default_factory=dict)
    edges: list[tuple[str, str, bool, int]] = field(default_factory=list)  # From, to, dashed, line
    marked: bool = False  # The block has the line "%% dependencies"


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
            if first in FLOW_KEYWORDS:
                continue
            line = PIPE_LABEL_RE.sub(lambda m: f" {m.group(1)} ", stripped)
            line = strip_node_shapes(line, diagram.nodes)
            line = EDGE_TEXT_RE.sub(lambda m: EDGE_TEXT_REPLACEMENT[m.group(1)], line)
            line = re.sub(r":::[\w-]+", " ", line)
            parts = re.split("(" + LINK_TOKEN + ")", line)
            groups = []
            for index in range(0, len(parts), 2):
                names = [w for w in re.findall(r"[A-Za-z0-9_]+", parts[index]) if w not in FLOW_DIRECTIONS and w != "end"]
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


def count_links(text: str) -> int:
    """Count the links of one flowchart line. "A & B --> C" has two links. An invisible link "~~~" does not count."""
    matches = list(LINK_RE.finditer(text))
    if not matches:
        return 0
    bounds = [0] + [position for match in matches for position in (match.start(), match.end())] + [len(text)]
    segments = [text[bounds[i] : bounds[i + 1]] for i in range(0, len(bounds), 2)]
    total = 0
    for index, match in enumerate(matches):
        if not match.group(0).startswith("~"):
            total += (segments[index].count("&") + 1) * (segments[index + 1].count("&") + 1)
    return total


def link_pairs(text: str) -> list[tuple[str, str]]:
    """Give the node pairs of the links of one flowchart line without labels: "A & B --> C" gives (A, C) and (B, C)."""
    matches = list(LINK_RE.finditer(text))
    bounds = [0] + [position for match in matches for position in (match.start(), match.end())] + [len(text)]
    segments = [text[bounds[i] : bounds[i + 1]] for i in range(0, len(bounds), 2)]
    ids = [
        [word for word in re.findall(r"(?<![\w-])[A-Za-z0-9_]+(?![\w])", segment) if word not in FLOW_KEYWORDS and word not in FLOW_DIRECTIONS]
        for segment in segments
    ]
    pairs = []
    for index, match in enumerate(matches):
        if not match.group(0).startswith("~"):
            pairs += [(a, b) for a in ids[index] for b in ids[index + 1]]
    return pairs


def longest_chain(pairs: list[tuple[str, str]]) -> int:
    """Give the number of boxes of the longest chain of links without a repeated box."""
    following: dict[str, set[str]] = {}
    for a, b in pairs:
        if a != b:
            following.setdefault(a, set()).add(b)
    best = 1 if pairs else 0
    steps = 0
    for first in following:
        stack = [(first, (first,))]
        while stack and steps < CHAIN_SEARCH_LIMIT:
            node, path = stack.pop()
            steps += 1
            best = max(best, len(path))
            stack += [(nxt, path + (nxt,)) for nxt in following.get(node, ()) if nxt not in path]
    return best


def sequence_participants(lines: list[str]) -> set[str]:
    """The participants of a sequence diagram: the declared ones and the ones that only send or get a message."""
    names: set[str] = set()
    for line in lines:
        declared = SEQUENCE_DECLARATION_RE.match(line)
        if declared:
            names.add(declared.group(1).strip())
            continue
        message = SEQUENCE_MESSAGE_RE.match(line)
        if message:
            names.update(name.strip() for name in message.groups())
    return names
