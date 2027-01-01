"""Self-check of the oracles: each check script finds a planted defect and is silent on a correct file.

Protects: the zeros that the checks report. "0 errors" means something only if the same check finds
the planted defect in a bad sample of this file.
Fails when: a check script stops finding a defect of its own kind, or reports a finding for a correct file.

A report that gives zero findings of a check names the test of this file that makes the check fire.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SAMPLES = {
    "lint-bad.md": """# Restore the database

Our robust tool seamlessly leverages backups; it is very easy to use!

You should simply run the restore script before you open the application and check the logs and the status page and the metrics of the cluster in the region of the primary data center.
""",
    "lint-good.md": """# Restore the database

The script `restore.sh` restores the orders database from the last backup.

1. Stop the application.
2. Run the restore script:

   ```bash
   ./restore.sh --date 2026-11-20
   ```

3. Start the application.

The restore of a 60 GB database takes approximately 45 minutes (15 minutes for each 20 GB).
""",
    "consistency-bad.md": """# Clusters

Three clusters have no owner:

- prod-eu-1
- prod-eu-2
- prod-us-1
- prod-us-2

The quota of Storage - Archive 12 is fixed. The report counts Storage - Archive 13 for the same quota.
""",
    "consistency-good.md": """# Clusters

Four clusters have no owner:

- prod-eu-1
- prod-eu-2
- prod-us-1
- prod-us-2

The quota of Storage - Archive 12 is fixed. The report counts Storage - Archive 12 for the same quota.
""",
    "consistency-related.md": "# Quota\n\nThe quota of Storage - Archive 13 is fixed.\n",
    "facts-source.md": """# Notes on the restore

The backup of the orders database runs at 02:00 UTC each day.
The restore takes 15 minutes for each 20 GB.
The orders database has 60 GB.
The owner of the runbook is the platform team.
""",
    "facts-good.md": """# Restore the orders database

The backup of the orders database runs at 02:00 UTC each day. The owner of this runbook is the platform team.

The restore takes 15 minutes for each 20 GB. The orders database has 60 GB, so the restore takes approximately 45 minutes.
""",
    "facts-bad.md": """# Restore the orders database

The backup of the orders database runs at 03:00 UTC each day.

The restore takes 15 minutes for each 20 GB.
""",
    "graph-facts-bad.md": """# Facts

## Events

- [E01] 2026-01-10 — The team finds the leak — log 1
- [E02] 2026-01-11 — The team stops the writes — log 2
- [E03] 2026-01-12 — The vendor sends a patch — log 3
- [E04] 2026-01-14 — The service is restored — log 4

## Causal links

| Link | Earlier event | Later event | Label |
|---|---|---|---|
| D01 | E01 | E02 | Stated |
| D02 | E02 | E04 | Stated |
| D03 | E01 | E03 | Stated |
""",
    "graph-doc-bad.md": """# Answer

```mermaid
flowchart TD
%% dependencies
    E01["Leak found"] --> E02["Writes stopped"]
    E01 --> E03["Patch sent"]
    E02 --> E04["Service restored"]
```
""",
    "graph-doc-no-input.md": """# Answer

```mermaid
flowchart TD
%% dependencies
    E01["Leak found"] --> E02["Writes stopped"]
    E04["Service restored"]
```
""",
    "graph-doc-after-goal.md": """# Answer

```mermaid
flowchart TD
%% dependencies
    E01["Leak found"] --> E02["Writes stopped"]
    E02 --> E04["Service restored"]
    E02 --> E05["Report published"]
```
""",
}
SAMPLES["graph-facts-good.md"] = SAMPLES["graph-facts-bad.md"] + "| D04 | E03 | E04 | Stated |\n"
SAMPLES["graph-doc-good.md"] = SAMPLES["graph-doc-bad.md"].replace("```\n", "    E03 --> E04\n```\n", 1)
LEDGER_GOOD = {"facts": [
    {"id": "F1", "text": "The backup runs at 02:00 UTC each day.", "kind": "number", "values": ["02:00 UTC"],
     "source": "facts-source.md:3", "status": "used"},
    {"id": "F2", "text": "The restore takes 15 minutes for each 20 GB.", "kind": "number", "values": ["15 minutes", "20 GB"],
     "source": "facts-source.md:4", "status": "used"},
    {"id": "F3", "text": "The orders database has 60 GB.", "kind": "number", "values": ["60 GB"],
     "source": "facts-source.md:5", "status": "used"},
    {"id": "F4", "text": "The restore of the 60 GB database takes about 45 minutes.", "kind": "number",
     "values": ["45 minutes"], "source": "facts-source.md:4", "status": "calculated", "basis": "60 GB / 20 GB x 15 minutes"},
]}
LEDGER_BAD = {"facts": [
    {"id": "F1", "text": "The orders database has 60 GB.", "kind": "number", "values": ["60 GB"],
     "source": "facts-source.md:5", "status": "omitted"},
    {"id": "F2", "text": "The restore of the 60 GB database takes about 45 minutes.", "kind": "number",
     "values": ["45 minutes"], "source": "facts-source.md:4", "status": "calculated"},
]}


class OracleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.folder = tempfile.TemporaryDirectory()
        cls.root = Path(cls.folder.name)
        for name, text in SAMPLES.items():
            (cls.root / name).write_text(text, encoding="utf-8")
        for name, data in (("ledger-good.json", LEDGER_GOOD), ("ledger-bad.json", LEDGER_BAD)):
            (cls.root / name).write_text(json.dumps(data), encoding="utf-8")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.folder.cleanup()

    def run_script(self, script: str, *args: str) -> tuple[int, dict]:
        arguments = [str(self.root / arg) if (self.root / arg).is_file() else arg for arg in args]
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / f"{script}.py"), *arguments, "--format", "json"],
            capture_output=True, text=True, encoding="utf-8",
        )
        if result.returncode == 2:
            raise AssertionError(f"{script}.py: incorrect command: {result.stderr}")
        return result.returncode, json.loads(result.stdout)

    @staticmethod
    def checks(report: dict, key: str = "check") -> set[str]:
        return {finding[key] for finding in report["findings"]}

    # lint_text.py

    def test_linter(self) -> None:
        code, report = self.run_script("lint_text", "lint-bad.md")
        self.assertEqual(code, 1)
        self.assertLessEqual({"SLP-01", "SLP-02", "SLP-03", "SLP-11", "PUN-01", "SEN-01"}, self.checks(report, "rule"))
        code, report = self.run_script("lint_text", "lint-good.md")
        self.assertEqual((code, report["findings"]), (0, []))

    # check_consistency.py

    def test_consistency(self) -> None:
        _, report = self.run_script("check_consistency", "consistency-bad.md")
        self.assertIn("CON-01", self.checks(report))
        _, report = self.run_script("check_consistency", "consistency-bad.md", "--same-file")
        self.assertLessEqual({"CON-01", "CON-02"}, self.checks(report))
        _, report = self.run_script("check_consistency", "consistency-good.md", "consistency-related.md")
        self.assertEqual(self.checks(report), {"CON-02"})
        _, report = self.run_script("check_consistency", "consistency-good.md", "--same-file")
        self.assertEqual(report["findings"], [])

    # check_facts.py

    def test_facts(self) -> None:
        source = ("--source", "facts-source.md")
        _, report = self.run_script("check_facts", *source, "--output", "facts-bad.md", "--ledger", "ledger-good.json")
        self.assertLessEqual({"invented", "lost", "lost-statement", "ledger"}, self.checks(report))
        self.assertIn("03:00", [f["match"] for f in report["findings"] if f["check"] == "invented"])
        code, report = self.run_script("check_facts", *source, "--output", "facts-good.md", "--ledger", "ledger-bad.json")
        self.assertEqual((code, report["errors"]), (1, 2))
        good = (*source, "--output", "facts-good.md", "--ledger", "ledger-good.json")
        code, report = self.run_script("check_facts", *good)
        self.assertEqual((code, report["findings"]), (0, []))
        _, report = self.run_script("check_facts", *good, "--max-growth", "15")
        self.assertEqual(self.checks(report), {"length"})
        _, report = self.run_script("check_facts", *good, "--max-growth", "20")
        self.assertEqual(report["findings"], [])

    # check_graph.py

    def test_graph_of_the_facts(self) -> None:
        _, report = self.run_script("check_graph", "--facts", "graph-facts-bad.md", "--goal", "E04")
        self.assertIn("break", self.checks(report))
        _, report = self.run_script("check_graph", "--facts", "graph-facts-good.md", "--goal", "E04")
        self.assertEqual(report["findings"], [])

    def test_graph_of_the_document(self) -> None:
        code, report = self.run_script("check_graph", "--document", "graph-doc-bad.md", "--goal", "E04")
        self.assertEqual((code, self.checks(report)), (1, {"cut-off"}))
        code, report = self.run_script("check_graph", "--document", "graph-doc-no-input.md", "--goal", "E04")
        self.assertEqual(code, 1)
        self.assertIn("goal-no-input", self.checks(report))
        code, report = self.run_script("check_graph", "--document", "graph-doc-good.md", "--goal", "E04")
        self.assertEqual((code, report["findings"]), (0, []))

    # check.py: all checks with one command

    def test_combined_check(self) -> None:
        code, report = self.run_script("check", "lint-bad.md")
        self.assertEqual(code, 1)
        self.assertLessEqual({"PUN-01", "SLP-11"}, {item["rule"] for item in report[0]["errors"]})
        self.assertIn("facts (no --source)", report[0]["not_ran"])
        code, report = self.run_script("check", "facts-bad.md", "--source", "facts-source.md", "--ledger", "ledger-good.json")
        self.assertIn("invented", {item["rule"] for item in report[0]["warnings"]})
        self.assertEqual(report[0]["ran"], ["lint", "consistency", "facts with ledger"])
        code, report = self.run_script("check", "graph-doc-bad.md", "--goal-node", "E04")
        self.assertEqual(code, 1)
        self.assertIn("cut-off", {item["rule"] for item in report[0]["errors"]})
        code, report = self.run_script("check", "graph-doc-bad.md")
        self.assertIn("graph (give --goal-node)", report[0]["not_ran"])
        code, report = self.run_script("check", "lint-good.md", "facts-good.md", "--source", "facts-source.md")
        self.assertEqual(code, 0)
        self.assertEqual([len(r["errors"]) for r in report], [0, 0])

    def test_combined_check_groups_the_warnings(self) -> None:
        (self.root / "repeated.md").write_text("# Title\n\nThe tool is very fast.\n\nThe disk is very full.\n", encoding="utf-8")
        _, report = self.run_script("check", "repeated.md")
        very = [item for item in report[0]["warnings"] if item["match"].lower() == "very"]
        self.assertEqual([item["lines"] for item in very], [[3, 5]])

    def test_combined_check_names_the_file_of_a_finding(self) -> None:
        """A line of a source or a record of the ledger is not a line of the document."""
        files = {
            "short.md": "# A\n\nText.\n",
            "notes.md": "One.\n\nTwo.\n\nThe server has 40 GB.\n\nThree.\n\nThe other server also has 40 GB and 7 disks of 90 GB.\n",
            "ledger.json": json.dumps({"facts": [
                {"id": "F1", "text": "The server has 40 GB.", "kind": "number", "values": ["40 GB"], "source": "notes.md:5", "status": "omitted"},
            ]}),
        }
        for name, text in files.items():
            (self.root / name).write_text(text, encoding="utf-8")
        _, report = self.run_script("check", "short.md", "--source", "notes.md", "--ledger", "ledger.json")
        found = {(item["rule"], Path(item["file"]).name) for item in report[0]["errors"] + report[0]["warnings"]}
        self.assertLessEqual({("ledger", "ledger.json"), ("lost", "notes.md")}, found)
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "check.py"), "short.md", "--source", "notes.md", "--ledger", "ledger.json"],
            capture_output=True, text=True, encoding="utf-8", cwd=self.root,
        )
        self.assertIn("  E ledger.json:1: ledger Record F1 is omitted but has no reason", result.stdout)
        self.assertIn("(notes.md:9)", result.stdout)
        self.assertNotIn("(lines 9)", result.stdout)

    def test_combined_check_does_not_join_the_lines_of_two_files(self) -> None:
        """The same warning in two sources: each line has its file."""
        for name, text in {"one.md": "The server has many old disks.\n", "two.md": "# B\n\nThe server has many old disks.\n", "empty.md": "# A\n\nText.\n"}.items():
            (self.root / name).write_text(text, encoding="utf-8")
        _, report = self.run_script("check", "empty.md", "--source", "one.md", "two.md")
        lost = [(Path(item.get("file", "")).name, item["lines"]) for item in report[0]["warnings"] if item["rule"] == "lost-statement"]
        self.assertEqual([("one.md", [1]), ("two.md", [3])], lost)

    def test_combined_check_shows_the_path_if_two_files_have_the_same_name(self) -> None:
        """A rewrite often has the same file name as the old document."""
        for folder, text in (("old", "One.\n\nThe server has 40 GB.\n"), ("new", "# A\n\nText.\n")):
            (self.root / folder).mkdir()
            (self.root / folder / "guide.md").write_text(text, encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "check.py"), "new/guide.md", "--source", "old/guide.md"],
            capture_output=True, text=True, encoding="utf-8", cwd=self.root,
        )
        self.assertIn("(old/guide.md:3)", result.stdout)

    def test_event_after_the_goal_is_not_cut_off(self) -> None:
        """An event after the goal without an arrow from the goal is not an error."""
        code, report = self.run_script("check_graph", "--document", "graph-doc-after-goal.md", "--goal", "E04")
        self.assertEqual((code, report["findings"]), (0, []))
        # Without the order of the IDs the check must fire. Else the zero above proves nothing.
        code, report = self.run_script(
            "check_graph", "--document", "graph-doc-after-goal.md", "--goal", "E04", "--order", "none"
        )
        self.assertEqual(code, 1)
        self.assertEqual([finding["events"] for finding in report["findings"]], [["E05"]])


if __name__ == "__main__":
    unittest.main()
