"""Tests for scripts/check_graph.py.

Run from the skill directory:
    python -m unittest discover -s tests -v
Only the Python standard library is necessary.
"""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_DIR / "scripts"))

import check_graph  # noqa: E402
from ctw.graph.events import DEFAULT_EVENT_PATTERN, DEFAULT_LINK_PATTERN, EventIds  # noqa: E402
from ctw.mermaid import Diagram, parse_flowchart  # noqa: E402

FACTS = """# Facts

## 2. Key events

**F01.** [E01] Year 1 — The ring is made. — S1. — Stated.

**F02.** [E02] Year 2 — A finds the ring. — S1. — Stated.

**F03.** [E03] Year 3 — B learns the name. — S1. — Stated.

**F04.** [E04] Year 4 — The riders come. — S1. — Stated.

**F05.** [E05] Year 5 — The hero walks to the mountain. — S1. — Stated.

**F06.** [E06] Year 6 — The ring is destroyed. — S1. — Stated.

**F07.** [E07] Year 7 — The king returns. — S1. — Stated.

**F08.** [E08] Year 8 — A side event. — S1. — Stated.

## 3. Events by line of action

### 3.1 The hero

**F10.** [E02] The hero has the ring.

**F11.** [E04] The hero runs.

**F12.** [E05] The hero walks.

**F13.** [E06] The hero destroys the ring.

## 4. Causal links

| Link ID | Earlier event | Later event | Type | Fact IDs | Stated or Inferred |
|---|---|---|---|---|---|
| D01 | E01 The ring is made | E06 The ring is destroyed | caused | F01 | Stated |
| D02 | E02 A finds the ring | E03/E04 B learns, the riders come | enabled | F02 | Inferred (basis: S1) |
| D03 | E03 B learns the name | E04 The riders come | caused | F03 | Stated |
| D04 | E04 The riders come | E05 The hero walks | caused | F04 | Stated |
| D05 | E05 The hero walks | the hero survives | enabled | F05 | Stated |
| D06 | E06 The ring is destroyed | E07 The king returns | caused | F06 | Stated |
| D07 | E06 The ring is destroyed | E06 the ring melts | caused | F06 | Stated |
"""


def write(directory: str, name: str, text: str) -> str:
    path = Path(directory) / name
    path.write_text(text, encoding="utf-8")
    return str(path)


def run(args: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = check_graph.main(args)
    return code, out.getvalue(), err.getvalue()


def run_json(args: list[str]) -> tuple[int, dict]:
    code, out, _ = run(args + ["--format", "json"])
    return code, json.loads(out)


def checks(result: dict) -> list[str]:
    return [f["check"] for f in result["findings"]]


IDS = EventIds(DEFAULT_EVENT_PATTERN, DEFAULT_LINK_PATTERN)


class EventIdTests(unittest.TestCase):
    def test_range_is_expanded(self):
        self.assertEqual(IDS.find("E46–E48 the end"), ["E46", "E47", "E48"])
        self.assertEqual(IDS.find("E09-E11"), ["E09", "E10", "E11"])

    def test_list_of_events(self):
        self.assertEqual(IDS.find("E39/E44 the hobbits go on"), ["E39", "E44"])
        self.assertEqual(IDS.find("E39, E40, E44 Sam saves Frodo"), ["E39", "E40", "E44"])

    def test_other_ids_are_not_events(self):
        self.assertEqual(IDS.find("F025, D06, S03, XE12"), [])


class FactGraphTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.facts = write(self.directory.name, "facts.md", FACTS)

    def tearDown(self):
        self.directory.cleanup()

    def test_links_outcomes_and_internal_rows(self):
        code, result = run_json(["--facts", self.facts, "--goal", "E06"])
        facts = result["facts"]
        self.assertEqual(code, 0)
        self.assertEqual(facts["link_rows"], 7)
        self.assertEqual(facts["links"], 6)  # D02 gives two links. D05 has no event ID. D07 is internal.
        self.assertEqual((facts["stated"], facts["inferred"]), (4, 2))
        self.assertIn("outcome-row", checks(result))
        self.assertEqual(facts["isolated"], ["E08"])

    def test_break_cuts_off_the_chain(self):
        _, result = run_json(["--facts", self.facts, "--goal", "E06"])
        facts = result["facts"]
        self.assertEqual(facts["parents_of_goal"], [{"event": "E01", "links": ["D01"]}])
        self.assertEqual(facts["ancestors"], ["E01"])
        self.assertEqual(facts["after_goal"], ["E07", "E08"])  # E08 has a higher number than the goal.
        self.assertEqual(len(facts["breaks"]), 1)
        item = facts["breaks"][0]
        self.assertEqual(item["event"], "E05")
        self.assertEqual(item["cuts_off"], ["E02", "E03", "E04", "E05"])
        self.assertEqual(item["possible_bridge"], "E06")

    def test_bridge_repairs_the_chain_and_gives_path_shares(self):
        code, result = run_json(["--facts", self.facts, "--goal", "E06", "--bridge", "E05:E06"])
        facts = result["facts"]
        self.assertEqual(code, 0)
        self.assertEqual(facts["breaks"], [])
        self.assertEqual(facts["paths_to_goal"], 3)
        shares = {s["event"]: s["share"] for s in facts["path_share"]}
        self.assertEqual(shares["E06"], 1.0)
        self.assertAlmostEqual(shares["E05"], 0.667)
        self.assertAlmostEqual(shares["E03"], 0.333)
        self.assertEqual(facts["dominators"], [])
        self.assertEqual(facts["core_events"], ["E06", "E01", "E05"])

    def test_event_on_each_path_is_a_core_event(self):
        text = FACTS.replace("| D01 | E01 The ring is made | E06 The ring is destroyed | caused | F01 | Stated |\n", "")
        facts = write(self.directory.name, "chain.md", text)
        _, result = run_json(["--facts", facts, "--goal", "E06", "--bridge", "E05:E06"])
        self.assertEqual(result["facts"]["dominators"], ["E02", "E04", "E05"])
        self.assertEqual(result["facts"]["core_events"], ["E06", "E05", "E02", "E04"])

    def test_redundant_and_reversed_bridges(self):
        _, result = run_json(["--facts", self.facts, "--goal", "E06", "--bridge", "E02:E05", "--bridge", "E07:E06"])
        self.assertIn("bridge-redundant", checks(result))
        self.assertIn("bridge-order", checks(result))

    def test_cycle_is_an_error(self):
        text = FACTS.replace("| D07 |", "| D08 | E05 The hero walks | E02 A finds the ring | caused | F05 | Stated |\n| D07 |")
        facts = write(self.directory.name, "cycle.md", text)
        code, result = run_json(["--facts", facts, "--goal", "E06"])
        self.assertEqual(code, 1)
        self.assertIn("cycle", checks(result))
        self.assertEqual(result["facts"]["path_share"], [])

    def test_unknown_event_is_an_error(self):
        text = FACTS.replace("| D07 |", "| D08 | E09 A new event | E06 The ring is destroyed | caused | F05 | Stated |\n| D07 |")
        facts = write(self.directory.name, "unknown.md", text)
        code, result = run_json(["--facts", facts, "--goal", "E06"])
        self.assertEqual(code, 1)
        self.assertIn("unknown-event", checks(result))

    def test_goal_without_input_is_an_error(self):
        code, result = run_json(["--facts", self.facts, "--goal", "E03"])
        self.assertEqual(code, 0)  # D02 goes into E03.
        text = FACTS.replace("| D01 | E01 The ring is made | E06 The ring is destroyed | caused | F01 | Stated |\n", "")
        facts = write(self.directory.name, "no-input.md", text)
        code, result = run_json(["--facts", facts, "--goal", "E06"])
        self.assertEqual(code, 1)
        self.assertIn("goal-no-input", checks(result))

    def test_order_none_does_not_use_the_numbers(self):
        text = """**F1.** [E01] One. — S. — Stated.

| Link ID | Earlier event | Later event | Stated or Inferred |
|---|---|---|---|
| D01 | E01 One | E02 Goal | Stated |
| D02 | E03 Three | E04 Four | Stated |
"""
        facts = write(self.directory.name, "order.md", text)
        _, result = run_json(["--facts", facts, "--goal", "E02"])
        self.assertEqual(result["facts"]["after_goal"], ["E03", "E04"])
        self.assertEqual(result["facts"]["breaks"], [])
        _, result = run_json(["--facts", facts, "--goal", "E02", "--order", "none"])
        self.assertEqual([b["event"] for b in result["facts"]["breaks"]], ["E04"])

    def test_columns_come_from_the_header(self):
        text = """| Link | Type | Later event | Earlier event | Stated or Inferred |
|---|---|---|---|---|
| D01 | caused | E02 Goal | E01 Cause | Stated |
"""
        facts = write(self.directory.name, "columns.md", text)
        _, result = run_json(["--facts", facts, "--goal", "E02"])
        self.assertEqual(result["facts"]["parents_of_goal"], [{"event": "E01", "links": ["D01"]}])

    def test_file_without_links_is_a_warning(self):
        facts = write(self.directory.name, "plain.md", "# Facts\n\n**F01.** [E01] One. — S. — Stated.\n")
        code, result = run_json(["--facts", facts, "--goal", "E01"])
        self.assertEqual(code, 0)
        self.assertEqual(checks(result), ["no-links"])

    def test_incorrect_commands(self):
        self.assertEqual(run(["--facts", self.facts, "--goal", "E99"])[0], 2)
        self.assertEqual(run(["--facts", self.facts])[0], 2)
        self.assertEqual(run(["--facts", self.facts, "--goal", "E06", "--bridge", "E05"])[0], 2)
        self.assertEqual(run(["--facts", str(Path(self.directory.name) / "missing.md"), "--goal", "E06"])[0], 2)
        self.assertEqual(run([])[0], 2)

    def test_text_output(self):
        code, out, _ = run(["--facts", self.facts, "--goal", "E06"])
        self.assertEqual(code, 0)
        self.assertIn("Parents of the goal: E01 (D01)", out)
        self.assertIn("W break", out)
        self.assertIn("Next event of the same line of action: E06", out)


class FlowchartTests(unittest.TestCase):
    def parse(self, text: str) -> Diagram:
        lines = [(number, line) for number, line in enumerate(text.splitlines(), 1)]
        return parse_flowchart(1, lines)

    def test_labels_and_arrows(self):
        diagram = self.parse(
            'flowchart TD\n'
            '    A["Ring [one] made"] -->|caused| B("Hero walks")\n'
            '    B -.->|"inferred, sequence"| C{Goal}\n'
            '    C -- after --> D\n'
        )
        self.assertEqual(diagram.nodes["A"], "Ring [one] made")
        self.assertEqual(diagram.nodes["C"], "Goal")
        self.assertEqual([(a, b, dashed) for a, b, dashed, _ in diagram.edges], [("A", "B", False), ("B", "C", True), ("C", "D", False)])

    def test_chains_groups_and_statements(self):
        diagram = self.parse("graph LR\n  A --> B --> C; D & E --> F\n  G <--> H\n  I ~~~ J\n")
        edges = {(a, b) for a, b, _, _ in diagram.edges}
        self.assertEqual(edges, {("A", "B"), ("B", "C"), ("D", "F"), ("E", "F"), ("G", "H"), ("H", "G")})
        self.assertIn("J", diagram.nodes)

    def test_other_lines_are_not_nodes(self):
        diagram = self.parse(
            "flowchart TD\n  subgraph S1[Stage one]\n    A:::main --> B\n  end\n  classDef main fill:#fff\n  class A main\n  style B fill:#eee\n"
        )
        self.assertEqual(set(diagram.nodes), {"A", "B"})


class DocumentTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.directory.cleanup()

    def document(self, *blocks: str) -> str:
        text = "# Answer\n\n" + "\n\nText.\n\n".join(f"```mermaid\n{b}\n```" for b in blocks) + "\n"
        return write(self.directory.name, "answer.md", text)

    def test_cut_off_nodes_are_errors(self):
        doc = self.document(
            'flowchart TD\n  A["Ring made"] --> G["Ring destroyed"]\n  B[Hero walks] -.-> G\n  C[Side] --> D[Other]\n  G --> K["King returns"]'
        )
        code, result = run_json(["--document", doc, "--goal-label", "destroyed"])
        report = result["documents"][0]
        self.assertEqual(code, 1)
        self.assertEqual(report["goal_nodes"], [{"node": "G", "label": "Ring destroyed"}])
        self.assertEqual(report["arrows_into_goal"], 2)
        self.assertEqual(report["after_goal"], ["K"])
        self.assertEqual([n["node"] for n in report["cut_off"]], ["C", "D"])
        self.assertEqual(checks(result), ["cut-off"])

    def test_goal_without_arrow_into_it(self):
        doc = self.document('flowchart TD\n  K01["First"] --> K02["Second"]', 'flowchart TD\n  K03["The Ring is destroyed"] --> K04["After"]')
        code, result = run_json(["--document", doc, "--goal-node", "K03"])
        self.assertEqual(code, 1)
        self.assertIn("goal-no-input", checks(result))
        self.assertEqual([n["node"] for n in result["documents"][0]["cut_off"]], ["K01", "K02"])

    def test_diagrams_join_by_node_id(self):
        doc = self.document('flowchart TD\n  A["Start"] --> B["Middle"]', 'flowchart TD\n  B["Middle"] --> G["Goal"]')
        code, result = run_json(["--document", doc, "--goal-node", "G"])
        self.assertEqual(code, 0)
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["documents"][0]["reach_goal"], 2)

    def test_goal_missing(self):
        doc = self.document('flowchart TD\n  A --> B')
        code, result = run_json(["--document", doc, "--goal-node", "G"])
        self.assertEqual(code, 1)
        self.assertEqual(checks(result), ["goal-missing"])

    def test_document_without_flowchart(self):
        doc = write(self.directory.name, "plain.md", "# Answer\n\n```mermaid\nsequenceDiagram\n  A->>B: hello\n```\n")
        code, result = run_json(["--document", doc, "--goal-node", "G"])
        self.assertEqual(code, 0)
        self.assertEqual(checks(result), ["no-flowchart"])

    def test_document_needs_a_goal(self):
        doc = self.document('flowchart TD\n  A --> B')
        self.assertEqual(run(["--document", doc])[0], 2)

    def test_arrow_without_path_in_the_fact_file(self):
        facts = write(self.directory.name, "facts.md", FACTS)
        doc = self.document(
            'flowchart TD\n  E02["A finds the ring"] --> E05["The hero walks"]\n  E05 -.-> E06["The ring is destroyed"]\n  E03["B learns"] --> E02'
        )
        code, result = run_json(["--facts", facts, "--goal", "E06", "--bridge", "E05:E06", "--document", doc])
        self.assertEqual(code, 0)
        unsupported = [f["events"] for f in result["findings"] if f["check"] == "unsupported-arrow"]
        self.assertEqual(unsupported, [["E02", "E03"]])


class PlaceOfDiagramTests(unittest.TestCase):
    """The check finds a diagram in each place in which a Markdown viewer draws it."""

    DIAGRAM = "```mermaid\nflowchart TD\n  A --> B\n  C\n```\n"
    WITH_TITLE = "```mermaid\n---\ntitle: The plan\n---\nflowchart TD\n  A --> B\n  C\n```\n"

    def check(self, text: str, line: int) -> None:
        with tempfile.TemporaryDirectory() as directory:
            code, result = run_json(["--document", write(directory, "answer.md", text), "--goal-node", "B"])
        self.assertEqual((1, ["cut-off"]), (code, checks(result)))
        self.assertEqual(["C"], result["findings"][0]["events"])
        self.assertEqual(line, result["findings"][0]["line"])

    def test_diagram_in_a_quotation(self) -> None:
        self.check("Text.\n\n" + "".join(f"> {line}\n" for line in self.DIAGRAM.splitlines()), 3)

    def test_diagram_with_front_matter(self) -> None:
        self.check(self.WITH_TITLE, 1)

    def test_diagram_with_front_matter_in_a_quotation(self) -> None:
        self.check("".join(f"> {line}\n" for line in self.WITH_TITLE.splitlines()), 1)

    def test_diagram_in_an_example_is_not_checked(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = write(directory, "answer.md", "````markdown\n" + self.DIAGRAM + "````\n")
            code, result = run_json(["--document", path, "--goal-node", "B"])
        self.assertEqual((0, ["no-flowchart"]), (code, checks(result)))


class ConsoleTests(unittest.TestCase):
    def test_console_with_another_encoding(self) -> None:
        """A Windows console can have the encoding cp1252. It has no Cyrillic letters."""
        with tempfile.TemporaryDirectory() as directory:
            path = write(directory, "answer.md", '```mermaid\nflowchart TD\n  A["Start"] --> B["Жук"]\n```\n')
            result = subprocess.run(
                [sys.executable, str(SKILL_DIR / "scripts" / "check_graph.py"), "--document", path, "--goal-node", "B"],
                capture_output=True, text=True, encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "cp1252"},
            )
        self.assertEqual((0, ""), (result.returncode, result.stderr))
        self.assertIn('Goal: B "Жук"', result.stdout)


class Version152Tests(unittest.TestCase):
    """Events after the goal in diagrams, the marker %% dependencies, --key."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.facts = write(self.directory.name, "facts.md", FACTS)

    def tearDown(self):
        self.directory.cleanup()

    def document(self, *blocks: str) -> str:
        text = "# Answer\n\n" + "\n\nText.\n\n".join(f"```mermaid\n{b}\n```" for b in blocks) + "\n"
        return write(self.directory.name, "answer.md", text)

    def test_node_with_a_higher_number_is_after_the_goal(self):
        doc = self.document('flowchart TD\n  K01["First"] --> K03["The Ring is destroyed"]\n  K02["Side"] --> K04["Later battle"]')
        code, result = run_json(["--document", doc, "--goal-node", "K03"])
        report = result["documents"][0]
        self.assertEqual(code, 1)
        self.assertEqual([n["node"] for n in report["cut_off"]], ["K02"])
        self.assertIn("K04", report["after_goal"])
        _, result = run_json(["--document", doc, "--goal-node", "K03", "--order", "none"])
        self.assertEqual([n["node"] for n in result["documents"][0]["cut_off"]], ["K02", "K04"])

    def test_marker_selects_the_diagrams_of_dependencies(self):
        family = 'flowchart TD\n  Vander["Vander"] -->|raised| Vi["Vi"]'
        chain = 'flowchart TD\n  A["Cause"] --> G["Goal"]'
        doc = self.document(family, chain)
        code, result = run_json(["--document", doc, "--goal-node", "G"])
        self.assertEqual(code, 1)
        self.assertIn("%% dependencies", result["findings"][0]["message"])
        doc = self.document(family, chain.replace("flowchart TD", "flowchart TD\n  %% dependencies"))
        code, result = run_json(["--document", doc, "--goal-node", "G"])
        self.assertEqual(code, 0)
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["documents"][0]["checked_flowcharts"], 1)

    def test_key_events_give_the_arrows_of_the_main_diagram(self):
        code, result = run_json(["--facts", self.facts, "--goal", "E06", "--bridge", "E05:E06", "--key", "E01,E02", "--key", "E05"])
        self.assertEqual(code, 0)
        key = result["facts"]["key_diagram"]
        self.assertEqual(key["events"], ["E06", "E01", "E02", "E05"])
        arrows = {(a["from"], a["to"]): a for a in key["arrows"]}
        self.assertEqual(set(arrows), {("E01", "E06"), ("E02", "E05"), ("E05", "E06")})  # No arrow E02 -> E06: E05 is between.
        self.assertEqual((arrows[("E01", "E06")]["links"], arrows[("E01", "E06")]["inferred"]), (["D01"], False))
        self.assertEqual(arrows[("E02", "E05")]["via"], ["E04"])
        self.assertTrue(arrows[("E02", "E05")]["inferred"])  # D02 is Inferred.
        self.assertEqual(arrows[("E05", "E06")]["links"], ["bridge"])
        self.assertEqual(result["findings"][0]["check"], "outcome-row")
        self.assertNotIn("core-not-key", checks(result))

    def test_key_warnings(self):
        _, result = run_json(["--facts", self.facts, "--goal", "E06", "--key", "E03"])
        self.assertIn("key-without-path", checks(result))
        self.assertIn("core-not-key", checks(result))  # E01 is a parent of the goal.
        rows = "".join(f"| D{n:02d} | E{n:02d} Step | E{n + 1:02d} Step | Stated |\n" for n in range(1, 18))
        chain = write(self.directory.name, "chain.md", "| Link | Earlier event | Later event | Stated or Inferred |\n|---|---|---|---|\n" + rows)
        keys = ",".join(f"E{n:02d}" for n in range(1, 17))
        _, result = run_json(["--facts", chain, "--goal", "E18", "--key", keys])
        self.assertIn("key-budget", checks(result))

    def test_key_event_not_in_the_diagram(self):
        doc = self.document('flowchart TD\n  %% dependencies\n  E01["Ring made"] --> E06["Ring destroyed"]')
        code, result = run_json(["--facts", self.facts, "--goal", "E06", "--key", "E01,E05", "--document", doc])
        self.assertEqual(code, 0)
        missing = [f["events"] for f in result["findings"] if f["check"] == "key-not-in-diagram"]
        self.assertEqual(missing, [["E05"]])

    def test_key_needs_facts_and_event_ids(self):
        doc = self.document('flowchart TD\n  A --> G')
        self.assertEqual(run(["--document", doc, "--goal-node", "G", "--key", "E01"])[0], 2)
        self.assertEqual(run(["--facts", self.facts, "--goal", "E06", "--key", "X1"])[0], 2)
        self.assertEqual(run(["--facts", self.facts, "--goal", "E06", "--key", "E99"])[0], 2)

    def test_text_output_has_a_draft_of_the_main_diagram(self):
        code, out, _ = run(["--facts", self.facts, "--goal", "E06", "--bridge", "E05:E06", "--key", "E01,E05"])
        self.assertEqual(code, 0)
        self.assertIn("flowchart TD", out)
        self.assertIn("%% dependencies", out)
        self.assertIn("E05 -.-> E06", out)
        self.assertIn("Inferred), 1 bridge\n", out)  # Singular for one item
        self.assertNotIn("1 bridges", out)

    def test_label_comes_from_the_event_list(self):
        _, result = run_json(["--facts", self.facts, "--goal", "E06"])
        self.assertEqual(result["facts"]["labels"]["E05"], "The hero walks to the mountain")


if __name__ == "__main__":
    unittest.main()
