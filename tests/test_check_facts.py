"""Tests for scripts/check_facts.py.

Run from the skill directory:
    python -m unittest discover -s tests -v
Only the Python standard library is necessary.
"""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_DIR / "scripts"))

import check_facts  # noqa: E402
from ctw.console import UsageError  # noqa: E402
from ctw.facts.compare import check as compare_texts  # noqa: E402
from ctw.facts.compare import Finding as FactFinding  # noqa: E402
from ctw.facts.ledger import load_ledger  # noqa: E402
from ctw.facts.text import Text  # noqa: E402
from ctw.facts.tokens import extract_tokens  # noqa: E402


def tokens(text: str, pattern: str | None = None) -> set[tuple[str, str]]:
    return {(t.kind, t.key) for t in extract_tokens(Text(text), pattern) if not t.hidden}


def run(source: str, output: str, ledger: list[dict] | None = None, sentences: bool = False) -> list[FactFinding]:
    records = []
    if ledger is not None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ledger.json"
            path.write_text(json.dumps({"facts": ledger}), encoding="utf-8")
            records = load_ledger(path, None)
    return compare_texts([("source.md", source)], ("output.md", output), records, None, sentences)


def checks(findings: list[FactFinding]) -> list[tuple[str, str]]:
    return [(f.check, f.match) for f in findings]


class TokenTest(unittest.TestCase):
    def test_numbers_with_units(self) -> None:
        found = tokens("The restore takes 15 minutes for each 20 GB. The limit is 100MB, about 18%.")
        self.assertTrue({("number", "15 min"), ("number", "20 GB"), ("number", "100 MB"), ("number", "18 %")} <= found)

    def test_numbers_with_currency_and_separators(self) -> None:
        found = tokens("Kafka costs $1,800 per month. The peak is 2,000 events per second.")
        self.assertTrue({("number", "1800 USD"), ("number", "2000")} <= found)

    def test_number_words_with_units(self) -> None:
        self.assertIn(("number", "2 week"), tokens("The team needs two weeks of training."))
        self.assertIn(("number", "7 d"), tokens("Replay the events of the last 7 days, the 7-day window."))

    def test_bare_single_digits_are_not_tokens(self) -> None:
        self.assertEqual(set(), {t for t in tokens("Do step 7 or step 8.") if t[0] == "number"})

    def test_versions(self) -> None:
        found = tokens("Upgrade from v2.4.1 to 3.0.0-rc1.")
        self.assertTrue({("version", "2.4.1"), ("version", "3.0.0-rc1")} <= found)

    def test_dates_and_times(self) -> None:
        found = tokens("The outage on Nov 18, 2026 started at 9:10 UTC. The fix is due 2026-12-05 and 5 December 2026.")
        self.assertTrue({("date", "2026-11-18"), ("time", "09:10"), ("date", "2026-12-05")} <= found)

    def test_identifiers(self) -> None:
        self.assertIn(("identifier", "INC-1042"), tokens("The incident INC-1042 stopped orders."))
        self.assertIn(("identifier", "CR 77"), tokens("Change CR 77 is open.", r"\bCR \d+\b"))

    def test_names_with_capital_letters(self) -> None:
        found = tokens("RabbitMQ and PostgreSQL use the order ID. NOTE: MUST is a keyword. Part II.")
        self.assertTrue({("name", "RabbitMQ"), ("name", "PostgreSQL"), ("name", "ID")} <= found)
        self.assertFalse({("name", "NOTE"), ("name", "MUST"), ("name", "II")} & found)

    def test_urls(self) -> None:
        self.assertIn(("url", "s3://example-backups/orders/"), tokens("Backups go to s3://example-backups/orders/."))

    def test_inline_code_and_fenced_code(self) -> None:
        text = "Run `orders-api migrate --check`.\n\n```sh\n# comment\nsudo systemctl stop orders-api\n```\n"
        found = tokens(text)
        self.assertTrue({("code", "orders-api migrate --check"), ("code", "sudo systemctl stop orders-api")} <= found)
        self.assertNotIn(("code", "# comment"), found)

    def test_mermaid_blocks_are_not_code(self) -> None:
        self.assertEqual(set(), {t for t in tokens("```mermaid\nflowchart LR\n  A --> B\n```\n") if t[0] == "code"})


class CompareTest(unittest.TestCase):
    SOURCE = "The backup runs at 02:00 UTC and is kept for 14 days. Restore with `pg_restore -d orders orders.dump`.\n"

    def test_same_facts_give_no_findings(self) -> None:
        output = "| Item | Value |\n|---|---|\n| Backup time | 02:00 UTC |\n| Retention | 14 days |\n\n```\npg_restore -d orders orders.dump\n```\n"
        self.assertEqual([], checks(run(self.SOURCE, output)))

    def test_invented_value(self) -> None:
        found = checks(run(self.SOURCE, "The backup runs at 03:00 UTC and is kept for 30 days.\n"))
        self.assertIn(("invented", "03:00"), found)
        self.assertIn(("invented", "30 days"), found)

    def test_lost_value(self) -> None:
        found = checks(run(self.SOURCE, "The backup runs at 02:00 UTC.\n"))
        self.assertIn(("lost", "14 days"), found)
        self.assertIn(("lost", "`pg_restore -d orders orders.dump`"), found)

    def test_number_without_unit_matches(self) -> None:
        found = run("Smart Retry retries a request up to 5 times.\n", "| Maximum retries | 5 |\n|---|---|\n")
        self.assertNotIn("lost", [f.check for f in found])

    def test_placeholder_in_code_matches(self) -> None:
        found = run("Restore with `pg_restore -d orders <file>`.\n", "Run `pg_restore -d orders orders.dump`.\n")
        self.assertNotIn("invented", [f.check for f in found])

    def test_relative_date_gives_a_hint(self) -> None:
        found = run("Yesterday someone changed the timeout. The outage was on 2026-11-18.\n", "The change was on 2026-11-17.\n")
        hint = [f for f in found if f.check == "invented"]
        self.assertEqual(1, len(hint))
        self.assertIn("yesterday", hint[0].suggestion.lower())


class SentenceTest(unittest.TestCase):
    SOURCE = (
        "- Stop the API first. If you restore while the API runs, the restore fails with lock errors.\n"
        "- After the restore, run the schema check.\n"
        "- Post a message in the incident channel with the backup time.\n"
    )

    def test_unsupported_statement(self) -> None:
        output = "Stop the API first. Operational risk is higher until the team gets experience with the tool.\n"
        found = run(self.SOURCE, output, sentences=True)
        self.assertEqual(["Operational risk is higher until the team gets experience with the tool."],
                         [f.match for f in found if f.check == "unsupported"])

    def test_condition_needs_more_support(self) -> None:
        # The same content words: 5 of 8 are in one place of the source.
        statement = "The restore fails with lock errors, so start the API and call the owner.\n"
        condition = "If the restore fails with lock errors, start the API and call the owner.\n"
        self.assertNotIn("unsupported", [f.check for f in run(self.SOURCE, statement, sentences=True)])
        self.assertIn("unsupported", [f.check for f in run(self.SOURCE, condition, sentences=True)])

    def test_lost_statement(self) -> None:
        output = "Stop the API first. If the API runs, the restore fails with lock errors. Then run the schema check.\n"
        found = run(self.SOURCE, output, sentences=True)
        self.assertEqual([3], [f.line for f in found if f.check == "lost-statement"])


class LedgerTest(unittest.TestCase):
    SOURCE = "The restore takes 15 minutes for each 20 GB. The database is 60 GB. Try it today!\n"

    def test_calculated_record_hides_the_value(self) -> None:
        output = "The restore takes 15 minutes for each 20 GB. The database is 60 GB, so the restore takes 45 minutes.\n"
        self.assertIn(("invented", "45 minutes"), checks(run(self.SOURCE, output)))
        ledger = [{"id": "F1", "text": "Restore time", "kind": "number", "values": ["45 minutes"],
                   "source": "source.md:1", "status": "calculated", "basis": "60 GB / 20 GB x 15 minutes"}]
        self.assertEqual([], checks(run(self.SOURCE, output, ledger)))

    def test_calculated_record_without_basis_is_an_error(self) -> None:
        ledger = [{"id": "F1", "text": "Restore time", "kind": "number", "values": ["45 minutes"],
                   "source": "source.md:1", "status": "calculated"}]
        found = run(self.SOURCE, self.SOURCE, ledger)
        self.assertEqual(["error"], [f.severity for f in found if f.check == "ledger"])

    def test_omitted_record_hides_the_lost_value(self) -> None:
        output = "The restore takes 15 minutes for each 20 GB.\n"
        self.assertIn(("lost", "60 GB"), checks(run(self.SOURCE, output)))
        ledger = [{"id": "F2", "text": "Size of the database", "kind": "number", "values": ["60 GB"],
                   "source": "source.md:1", "status": "omitted", "reason": "The size changes. The reader checks it."}]
        self.assertNotIn(("lost", "60 GB"), checks(run(self.SOURCE, output, ledger)))

    def test_omitted_record_without_reason_is_an_error(self) -> None:
        ledger = [{"id": "F2", "text": "Slogan", "kind": "other", "values": [], "source": "source.md:1", "status": "omitted"}]
        self.assertIn("error", [f.severity for f in run(self.SOURCE, self.SOURCE, ledger)])

    def test_omitted_record_hides_a_lost_statement(self) -> None:
        source = "Smart Retry waits 200 ms. Say goodbye to flaky network calls with our amazing feature.\n"
        output = "Smart Retry waits 200 ms.\n"
        self.assertIn("lost-statement", [f.check for f in run(source, output, sentences=True)])
        ledger = [{"id": "F3", "text": "Slogan about flaky network calls", "kind": "other", "values": [],
                   "source": "source.md:1", "status": "omitted", "reason": "Marketing text, amazing feature, no fact."}]
        self.assertNotIn("lost-statement", [f.check for f in run(source, output, ledger, sentences=True)])

    def test_used_record_must_be_in_the_output(self) -> None:
        ledger = [{"id": "F4", "text": "Size of the database", "kind": "number", "values": ["60 GB"],
                   "source": "source.md:1", "status": "used"}]
        found = run(self.SOURCE, "The restore takes 15 minutes for each 20 GB.\n", ledger)
        self.assertIn(("ledger", "60 GB"), checks(found))

    def test_general_knowledge_hides_the_value(self) -> None:
        source = "Smart Retry retries only GET, PUT, and DELETE requests.\n"
        output = "Smart Retry retries only GET, PUT, and DELETE requests. It does not retry `POST` requests.\n"
        self.assertIn(("invented", "`POST`"), checks(run(source, output)))
        ledger = [{"id": "F5", "text": "POST is not idempotent", "kind": "other", "values": ["POST"],
                   "source": "general", "status": "used"}]
        self.assertNotIn(("invented", "`POST`"), checks(run(source, output, ledger)))

    def test_bad_ledger_is_a_usage_error(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ledger.json"
            for data in ([], {"facts": [{"id": "F1"}]}, {"facts": [{"id": "F1", "text": "x", "kind": "size", "values": [],
                                                                     "source": "user", "status": "used"}]}):
                path.write_text(json.dumps(data), encoding="utf-8")
                with self.subTest(data=data), self.assertRaises(UsageError):
                    load_ledger(path, None)


class CommandLineTest(unittest.TestCase):
    def run_cli(self, *args: str) -> tuple[int, str]:
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = check_facts.main(list(args))
        return code, out.getvalue()

    def test_exit_codes_and_json(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".git").mkdir()
            source = root / "notes.md"
            output = root / "doc.md"
            ledger = root / "ledger.json"
            source.write_text("The job runs at 02:00 UTC.\n", encoding="utf-8")
            output.write_text("The job runs at 03:00 UTC.\n", encoding="utf-8")
            code, text = self.run_cli("--source", str(source), "--output", str(output), "--format", "json")
            self.assertEqual(0, code)
            data = json.loads(text)
            self.assertEqual(0, data["errors"])
            self.assertGreaterEqual(data["checks"]["invented"], 1)
            ledger.write_text(json.dumps({"facts": [{"id": "F1", "text": "x", "kind": "number", "values": ["03:00"],
                                                     "source": "user", "status": "calculated"}]}), encoding="utf-8")
            self.assertEqual(1, self.run_cli("--source", str(source), "--output", str(output), "--ledger", str(ledger))[0])
            self.assertEqual(2, self.run_cli("--source", str(root / "missing.md"), "--output", str(output))[0])
            ledger.write_text("not json", encoding="utf-8")
            self.assertEqual(2, self.run_cli("--source", str(source), "--output", str(output), "--ledger", str(ledger))[0])


if __name__ == "__main__":
    unittest.main()
