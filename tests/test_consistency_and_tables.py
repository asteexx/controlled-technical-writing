"""Tests of table cells, bold in tables, consistency, ledger draft,
length check, and fewer false findings.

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

import check_consistency  # noqa: E402
import make_ledger  # noqa: E402
from ctw.config import DEFAULT_CONFIG  # noqa: E402
from ctw.facts.compare import check as compare_texts  # noqa: E402
from ctw.facts.compare import Finding as FactFinding  # noqa: E402
from ctw.facts.ledger import load_ledger  # noqa: E402
from ctw.lint.engine import Linter  # noqa: E402
from ctw.lint.lexicon import Lexicon  # noqa: E402
from ctw.lint.report import Finding as LintFinding  # noqa: E402
from ctw.markdown import Document  # noqa: E402


def lint(text: str, config: dict | None = None) -> list[LintFinding]:
    merged = dict(DEFAULT_CONFIG)
    merged.update(config or {})
    return Linter(Lexicon(merged), merged, "standard").run(Path("test.md"), text)


def found(text: str, rule: str, config: dict | None = None) -> list[LintFinding]:
    return [f for f in lint(text, config) if f.rule == rule]


LONG_CELL = " ".join(["word"] * 31)


class TableTest(unittest.TestCase):
    def test_long_cell_is_reported(self) -> None:
        text = f"The table has one row:\n\n| Item | Note |\n|---|---|\n| A | {LONG_CELL} |\n"
        result = found(text, "TBL-01")
        self.assertEqual(1, len(result))
        self.assertIn("31 words", result[0].message)

    def test_short_cells_and_code_are_not_reported(self) -> None:
        code = " ".join(f"`t{n}`" for n in range(20))
        text = f"The table has one row:\n\n| Item | Tables |\n|---|---|\n| A | {code} |\n"
        self.assertEqual([], found(text, "TBL-01"))

    def test_references_in_parentheses_are_not_counted(self) -> None:
        cell = " ".join(["word"] * 28) + " (F005, F006, F021, F030) (S01; C16) (F037 to F068)"
        text = f"The table has one row:\n\n| Item | Note |\n|---|---|\n| A | {cell} |\n"
        self.assertEqual([], found(text, "TBL-01"))
        prose = " ".join(["word"] * 28) + " (see the second report)"
        text = f"The table has one row:\n\n| Item | Note |\n|---|---|\n| A | {prose} |\n"
        self.assertEqual(1, len(found(text, "TBL-01")))

    def test_strict_profile_limit(self) -> None:
        cell = " ".join(["word"] * 27)
        text = f"The table has one row:\n\n| Item | Note |\n|---|---|\n| A | {cell} |\n"
        self.assertEqual([], found(text, "TBL-01"))
        self.assertEqual(1, len(found(text, "TBL-01", {"profile": "strict"})))

    def test_one_bold_value_in_a_row_is_permitted(self) -> None:
        text = "Key facts:\n\n| Metric | Value |\n|---|---|\n| No owner | **24** |\n"
        self.assertEqual([], [f for f in found(text, "SLP-19") if "bold" in f.message.lower()])

    def test_two_bold_values_in_a_row_are_reported(self) -> None:
        text = "Key facts:\n\n| Metric | Value | Share |\n|---|---|---|\n| No owner | **24** | **6 %** |\n"
        self.assertEqual(1, len([f for f in found(text, "SLP-19") if "bold values" in f.message]))


class FalseFindingTest(unittest.TestCase):
    def test_item_that_ends_with_code_is_not_an_open_item(self) -> None:
        text = "The sources are:\n\n- Inventory `Orders` and `Parts`\n- Archive `stock.PartCount` and `stock.Order`\n"
        self.assertEqual([], found(text, "LST-03"))

    def test_item_that_ends_with_and_is_reported(self) -> None:
        text = "The sources are:\n\n- inventory, orders, and\n- shipping\n"
        self.assertEqual(1, len(found(text, "LST-03")))

    def test_label_with_ing_is_not_a_participle_clause(self) -> None:
        text = "The groups are:\n\n- Monitoring: probes, dashboards, and alerts.\n- Networking: Routers 4, Switches 7.\n"
        self.assertEqual([], found(text, "GRM-05"))

    def test_participle_clause_is_still_reported(self) -> None:
        self.assertEqual(1, len(found("Using the CLI, you can export the data.\n", "GRM-05")))

    def test_abbreviation_with_ampersand(self) -> None:
        text = "The team of research and development (R&D) owns the test lab. R&D examines it monthly.\n"
        self.assertEqual([], found(text, "VOC-10"))

    def test_abbreviation_defined_with_means(self) -> None:
        text = "RPO means recovery point objective. The RPO value is 4 hours.\n"
        self.assertEqual([], found(text, "VOC-10"))

    def test_abbreviation_defined_in_a_glossary_table(self) -> None:
        text = "Terms:\n\n| Term | Meaning |\n|---|---|\n| RTO | Recovery time objective |\n\nThe RTO is in the table.\n"
        self.assertEqual([], found(text, "VOC-10"))

    def test_undefined_abbreviation_is_still_reported(self) -> None:
        result = found("The LTO tapes come from the vendor.\n", "VOC-10")
        self.assertEqual(1, len(result))
        self.assertIn("extra_abbreviations", result[0].suggestion)


def consistency(*texts: str, same_file: bool = False) -> list[check_consistency.Finding]:
    docs = [(f"doc{n}.md", Document(text)) for n, text in enumerate(texts, start=1)]
    result = [f for name, doc in docs for f in check_consistency.check_counts(name, doc)]
    return result + check_consistency.check_values(docs, same_file)


class ConsistencyTest(unittest.TestCase):
    def test_count_that_does_not_match_a_table(self) -> None:
        text = "The limits are different for three rows:\n\n| A | B |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |\n| 5 | 6 |\n| 7 | 8 |\n"
        result = consistency(text)
        self.assertEqual(["CON-01"], [f.check for f in result])
        self.assertIn("4 rows", result[0].message)

    def test_count_that_matches_a_list(self) -> None:
        text = "Five clusters have no owner:\n\n- A\n- B\n- C\n- D\n- E\n"
        self.assertEqual([], consistency(text))

    def test_count_that_does_not_match_a_list(self) -> None:
        text = "Five clusters have no owner:\n\n- A\n- B\n- C\n- D\n"
        self.assertEqual(["CON-01"], [f.check for f in consistency(text)])

    def test_count_of_another_set_is_not_reported(self) -> None:
        text = "Some alerts are not among the 12 P1 alerts:\n\n- A\n- B\n"
        self.assertEqual([], consistency(text))

    def test_section_number_is_not_a_count(self) -> None:
        text = "Section 6 gives the details:\n\n- A\n- B\n"
        self.assertEqual([], consistency(text))

    def test_label_with_different_numbers_in_two_files(self) -> None:
        first = "The volumes are Daily Backups 40 and Storage - Archive 12 in June.\n"
        second = "The inventory has Storage - Archive 13 volumes.\n"
        result = consistency(first, second)
        self.assertEqual(["CON-02"], [f.check for f in result])
        self.assertIn("12", result[0].message)
        self.assertIn("13", result[0].message)

    def test_label_with_different_numbers_in_one_file_needs_the_option(self) -> None:
        text = "The rack has Power Zone 8. The plan has Power Zone 3.\n"
        self.assertEqual([], consistency(text))
        self.assertEqual(["CON-02"], [f.check for f in consistency(text, same_file=True)])


def facts(source: str, output: str, max_growth: float | None = None) -> list[FactFinding]:
    return compare_texts([("source.md", source)], ("output.md", output), [], None, False, max_growth)


class FactCheckTest(unittest.TestCase):
    def test_section_references_are_not_facts(self) -> None:
        source = "The disk usage is 48 GB.\n"
        output = "## 3.1 Disk usage\n\nThe disk usage is 48 GB (see Section 4.2 and Sections 1, 4.4, and 6).\n"
        self.assertEqual([], facts(source, output))

    def test_section_reference_does_not_hide_a_date(self) -> None:
        output = "See Section 2, 2026-11-05.\n"
        self.assertIn("2026-11-05", [f.match for f in facts("Nothing.\n", output)])

    def test_code_range_matches_its_long_form(self) -> None:
        source = "The tickets `APP-2…4, 9` are open.\n"
        output = "The tickets `APP-2`, `APP-3`, `APP-4`, and `APP-9` are open.\n"
        self.assertEqual([], facts(source, output))

    def test_slash_group_matches_its_parts(self) -> None:
        source = "The tables `stock.Part/SubPart` exist.\n"
        output = "The tables `stock.Part` and `stock.SubPart` exist.\n"
        self.assertEqual([], facts(source, output))

    def test_date_range_gives_the_second_date(self) -> None:
        source = "The register is from 2026-03-10/12 and the log from 2026-03-10 … 04-02.\n"
        output = "The register is from 2026-03-10 to 2026-03-12. The log ends on 2026-04-02.\n"
        self.assertEqual([], facts(source, output))

    def test_length_growth_is_reported(self) -> None:
        source = "The service has 3 replicas.\n"
        output = "The service has 3 replicas. Each replica runs on its own node. The nodes are in one zone.\n"
        self.assertEqual(["length"], [f.check for f in facts(source, output, max_growth=15)])
        self.assertEqual([], facts(source, output))


class LedgerDraftTest(unittest.TestCase):
    def test_draft_has_one_record_for_each_line_with_facts(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "notes.md"
            source.write_text("The restore takes 15 minutes.\n\nNo facts here.\n\nVersion v2.4.1 was released on 2026-11-20.\n",
                              encoding="utf-8")
            ledger = make_ledger.draft([source], None)
        records = ledger["facts"]
        self.assertEqual(2, len(records))
        self.assertEqual(["15 minutes"], records[0]["values"])
        self.assertEqual("used", records[0]["status"])
        self.assertIn("v2.4.1", records[1]["values"])
        self.assertIn("2026-11-20", records[1]["values"])

    def test_all_lines_adds_narrative_facts(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "facts.md"
            source.write_text(
                "# Facts\n\n**F044.** Silco learned from Deckard who caused the explosion.\n\n"
                "| A | B |\n|---|---|\n\nThe restore takes 15 minutes.\n\n```\ncode line with many words here\n```\n",
                encoding="utf-8",
            )
            default = make_ledger.draft([source], None)
            narrative = make_ledger.draft([source], None, all_lines=True)
        self.assertFalse(any(r["text"].startswith("**F044.**") for r in default["facts"]))
        self.assertEqual(1, default["_lines_without_values"])
        # Only the narrative line is added: not the heading, the table separator, or the code.
        self.assertEqual(len(default["facts"]) + 1, len(narrative["facts"]))
        added = narrative["facts"][0]
        self.assertTrue(added["text"].startswith("**F044.**"))
        self.assertEqual("other", added["kind"])
        self.assertEqual([], added["values"])

    def test_command_line_gives_the_hint_for_narrative_sources(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "facts.md"
            source.write_text("Silco gave the names of the children to Marcus.\n", encoding="utf-8")
            target = Path(directory) / "ledger.json"
            output = io.StringIO()
            with redirect_stdout(output):
                code = make_ledger.main(["--source", str(source), "--output", str(target)])
            self.assertEqual(0, code)
            self.assertIn("--all-lines", output.getvalue())
            self.assertNotIn("_lines_without_values", target.read_text(encoding="utf-8"))

    def test_draft_ledger_reports_a_lost_fact(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "notes.md"
            source.write_text("The restore takes 15 minutes. The backup has 60 GB.\n", encoding="utf-8")
            path = Path(directory) / "ledger.json"
            path.write_text(json.dumps(make_ledger.draft([source], None)), encoding="utf-8")
            records = load_ledger(path, None)
            source_text = source.read_text(encoding="utf-8")
        findings = compare_texts([("notes.md", source_text)], ("out.md", "The restore takes 15 minutes.\n"), records, None, False)
        self.assertTrue(any(f.check == "ledger" and "60 GB" in f.match for f in findings))

    def test_command_line(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "notes.md"
            source.write_text("The restore takes 15 minutes.\n", encoding="utf-8")
            target = Path(directory) / "ledger.json"
            with redirect_stdout(io.StringIO()):
                code = make_ledger.main(["--source", str(source), "--output", str(target)])
            self.assertEqual(0, code)
            self.assertEqual(1, len(json.loads(target.read_text(encoding="utf-8"))["facts"]))

    def test_output_folder_is_created(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "notes.md"
            source.write_text("The restore takes 15 minutes.\n", encoding="utf-8")
            target = Path(directory) / "new" / "folder" / "ledger.json"
            with redirect_stdout(io.StringIO()):
                code = make_ledger.main(["--source", str(source), "--output", str(target)])
            self.assertEqual(0, code)
            self.assertTrue(target.is_file())

    def test_output_that_cannot_be_written(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "notes.md"
            source.write_text("The restore takes 15 minutes.\n", encoding="utf-8")
            errors = io.StringIO()
            with redirect_stdout(io.StringIO()), redirect_stderr(errors):
                code = make_ledger.main(["--source", str(source), "--output", str(source / "ledger.json")])
        self.assertEqual(2, code)
        self.assertIn(f"make_ledger.py: cannot write {source / 'ledger.json'}: ", errors.getvalue())

    def test_console_with_another_encoding(self) -> None:
        """The name of the output file has letters that the console cannot show."""
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "notes.md").write_text("The restore takes 15 minutes.\n", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SKILL_DIR / "scripts" / "make_ledger.py"), "--source", "notes.md", "--output", "отчёт.json"],
                capture_output=True, text=True, encoding="utf-8", cwd=directory, env={**os.environ, "PYTHONIOENCODING": "cp1252"},
            )
        self.assertEqual((0, ""), (result.returncode, result.stderr))
        self.assertIn("отчёт.json", result.stdout)


class TermsOrderTest(unittest.TestCase):
    def test_terms_before_answer_is_reported(self) -> None:
        text = "# Report\n\n## Terms\n\nThe terms are in the table.\n\n## 1. Answer\n\nThe answer is 24.\n"
        self.assertEqual(1, len(found(text, "AID-01")))

    def test_terms_after_answer_is_permitted(self) -> None:
        text = "# Report\n\n## 1. Answer\n\nThe answer is 24.\n\n## Terms\n\nThe terms are in the table.\n"
        self.assertEqual([], found(text, "AID-01"))


if __name__ == "__main__":
    unittest.main()
