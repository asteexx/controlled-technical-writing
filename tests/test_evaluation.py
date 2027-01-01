"""Tests of the evaluation scripts in evaluation/.

Protects: the comparison of a writer without the skill and a writer with the skill, the judge scores,
and the release gate.
Fails when: the audit calls a contaminated baseline clean, or gives a clean result for an empty
transcript. When a score without evidence, a score over a cap, a quotation that is not in the answer, or
an incomplete judgment passes as valid. When a check of tasks.json cannot fire, the gate misses a
regression, or blind.py counts a win that only one order of a pair gives.
"""

from __future__ import annotations

import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evaluation"))

import audit_transcript  # noqa: E402
import blind  # noqa: E402
import gate  # noqa: E402
import validate_judgment  # noqa: E402

HOST_SKILL_DIR = r"C:\Users\me\.claude\skills\controlled-technical-writing"


def assistant(*tools: tuple[str, dict], text: str = "") -> dict:
    content = [{"type": "text", "text": text}] if text else []
    content += [{"type": "tool_use", "id": f"t{i}", "name": name, "input": data} for i, (name, data) in enumerate(tools)]
    return {"type": "assistant", "message": {"role": "assistant", "content": content}}


def user(text: str, meta: bool = False) -> dict:
    return {"type": "user", "isMeta": meta, "message": {"role": "user", "content": [{"type": "text", "text": text}]}}


SYSTEM_LISTING = user("The following skills are available: controlled-technical-writing: Write, rewrite, or review ...")
TASK = user("Write a runbook for the restore of the orders database. The facts are in facts.md.")
READ_FACTS = assistant(("Read", {"file_path": "C:/work/facts.md"}))
WRITE_ANSWER = assistant(("Write", {"file_path": "C:/work/out/answer.md", "content": "# Restore"}))


class AuditTranscriptTest(unittest.TestCase):
    def run_audit(self, records: list[dict], *args: str) -> tuple[int, dict]:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "agent.jsonl"
            path.write_text("\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
                code = audit_transcript.main([str(path), "--format", "json", *args])
            return code, json.loads(output.getvalue()) if output.getvalue() else {}

    def test_clean_baseline(self) -> None:
        code, report = self.run_audit([SYSTEM_LISTING, TASK, READ_FACTS, WRITE_ANSWER], "--expect", "baseline")
        self.assertEqual(code, 0)
        self.assertFalse(report["opened_skill"])
        self.assertEqual(report["records"], 4)

    def test_baseline_that_called_the_skill_tool(self) -> None:
        records = [TASK, assistant(("Skill", {"skill": "anthropic-skills:controlled-technical-writing"})), WRITE_ANSWER]
        code, report = self.run_audit(records, "--expect", "baseline")
        self.assertEqual(code, 1)
        self.assertEqual([item["kind"] for item in report["evidence"]], ["skill-tool"])

    def test_baseline_that_read_skill_md(self) -> None:
        records = [TASK, assistant(("Read", {"file_path": HOST_SKILL_DIR + r"\SKILL.md"})), WRITE_ANSWER]
        code, report = self.run_audit(records, "--expect", "baseline")
        self.assertEqual(code, 1)
        self.assertTrue(report["opened_skill"])

    def test_baseline_that_read_skill_md_with_a_shell_command(self) -> None:
        records = [TASK, assistant(("PowerShell", {"command": f'Get-Content "{HOST_SKILL_DIR}\\references\\anti-slop.md"'}))]
        code, _ = self.run_audit(records, "--expect", "baseline")
        self.assertEqual(code, 1)

    def test_baseline_that_ran_the_linter(self) -> None:
        records = [TASK, assistant(("Bash", {"command": "python ~/tools/lint_text.py out/answer.md"}))]
        code, report = self.run_audit(records, "--expect", "baseline")
        self.assertEqual(code, 1)
        self.assertTrue(report["ran_linter"])
        self.assertFalse(report["opened_skill"])

    def test_audit_knows_each_command_of_the_skill(self) -> None:
        """The setup scripts are not for a writer."""
        commands = {path.name for path in (Path(__file__).resolve().parent.parent / "scripts").glob("*.py")}
        not_for_writers = {"install.py", "init_project.py", "build_references.py", "languages.py"}
        self.assertEqual(commands - not_for_writers, set(audit_transcript.SCRIPTS))

    def test_baseline_that_drew_a_diagram(self) -> None:
        records = [TASK, assistant(("Bash", {"command": "python ~/tools/draw_flow.py spec.json --output out/flow"}))]
        code, report = self.run_audit(records, "--expect", "baseline")
        self.assertEqual((1, ["draw_flow.py"]), (code, report["scripts"]))

    def test_combined_check_counts_as_the_linter(self) -> None:
        records = [TASK, assistant(("Bash", {"command": f"python {HOST_SKILL_DIR}/scripts/check.py out/task-01.md"}))]
        _, report = self.run_audit(records)
        self.assertTrue(report["ran_linter"])
        self.assertEqual(report["scripts"], ["check.py"])
        records = [TASK, assistant(("Bash", {"command": "python tools/my_check.py out/task-01.md"}))]
        _, report = self.run_audit(records)
        self.assertEqual(report["scripts"], [])

    def test_skill_loaded_by_the_host(self) -> None:
        records = [TASK, user(f"Base directory for this skill: {HOST_SKILL_DIR}\n\n# Controlled technical writing", meta=True)]
        code, report = self.run_audit(records, "--expect", "skill")
        self.assertEqual(code, 0)
        self.assertEqual(report["evidence"][0]["kind"], "skill-loaded")

    def test_skill_writer_that_opened_the_skill(self) -> None:
        records = [
            TASK,
            assistant(("Read", {"file_path": HOST_SKILL_DIR + "/SKILL.md"})),
            assistant(("Bash", {"command": f"python {HOST_SKILL_DIR}/scripts/lint_text.py out/answer.md"})),
        ]
        code, report = self.run_audit(records, "--expect", "skill")
        self.assertEqual(code, 0)
        self.assertTrue(report["ran_linter"])
        self.assertEqual(report["scripts"], ["lint_text.py"])

    def test_skill_writer_that_did_not_open_the_skill(self) -> None:
        code, report = self.run_audit([SYSTEM_LISTING, TASK, READ_FACTS, WRITE_ANSWER], "--expect", "skill")
        self.assertEqual(code, 1)
        self.assertIn("NOT OPENED", report["message"])

    def test_slash_command(self) -> None:
        records = [user("<command-name>/controlled-technical-writing</command-name>"), WRITE_ANSWER]
        code, _ = self.run_audit(records, "--expect", "skill")
        self.assertEqual(code, 0)

    def test_other_skill_with_a_similar_name(self) -> None:
        records = [TASK, assistant(("Skill", {"skill": "controlled-technical-writing-old"})), WRITE_ANSWER]
        code, _ = self.run_audit(records, "--expect", "baseline")
        self.assertEqual(code, 0)

    def test_empty_transcript_is_not_clean(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "agent.jsonl"
            path.write_text("\n", encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                code = audit_transcript.main([str(path), "--expect", "baseline"])
        self.assertEqual(code, 2)

    def test_processed_tokens(self) -> None:
        def call(message_id: str, **usage: int) -> dict:
            record = assistant(("Read", {"file_path": "C:/work/facts.md"}))
            record["message"].update(id=message_id, usage=usage)
            return record

        first = call("m1", input_tokens=10, cache_read_input_tokens=1000, cache_creation_input_tokens=200, output_tokens=50)
        repeated = call("m1", input_tokens=10, cache_read_input_tokens=1000, cache_creation_input_tokens=200, output_tokens=50)
        second = call("m2", input_tokens=5, output_tokens=7)
        _, report = self.run_audit([TASK, first, repeated, second])
        self.assertEqual(report["processed_tokens"], 1260 + 12)
        self.assertEqual(report["api_calls"], 2)
        # input 10 + 5, cache write 200 x 1.25, cache read 1000 x 0.1, output (50 + 7) x 5
        self.assertEqual(report["cost_units"], round(15 + 250 + 100 + 285))
        # Cold cost: the 1000 cache reads of the first call count as cache writes (1.25, not 0.1).
        # The cache reads of a later call stay cache reads.
        self.assertEqual(report["cold_cost_units"], round(15 + 250 + 1250 + 285))
        third = call("m3", cache_read_input_tokens=500)
        _, later = self.run_audit([TASK, first, second, third])
        self.assertEqual(later["cold_cost_units"] - later["cost_units"], 1150)
        _, report = self.run_audit([TASK, WRITE_ANSWER])
        self.assertIsNone(report["processed_tokens"])
        self.assertIsNone(report["cost_units"])
        self.assertIsNone(report["cold_cost_units"])

    def test_cost_of_a_subagent_on_a_smaller_model(self) -> None:
        """Phase 5: a subagent on the smallest model reads for the writer. Its tokens cost less."""
        def call(message_id: str, model: str, **usage: int) -> dict:
            record = assistant(("Read", {"file_path": "C:/work/facts.md"}))
            record["message"].update(id=message_id, model=model, usage=usage)
            return record

        writer = call("w1", "claude-sonnet-5-5", input_tokens=1000)
        reader = call("r1", "claude-haiku-5-5", input_tokens=1000)
        long_reader = call("r2", "claude-haiku-5-5", input_tokens=1000, cache_read_input_tokens=100_000)
        judge = call("j1", "claude-opus-5-5", output_tokens=100)
        unknown = call("u1", "", input_tokens=10)
        _, report = self.run_audit([TASK, writer, reader, long_reader, judge, unknown])
        # Sonnet 1000; Haiku 1000 x 0.05; long Haiku prompt (1000 + 100,000 x 0.1) x 0.25; Opus 100 x 5 x 2; unknown 10
        self.assertEqual(report["cost_units"], round(1000 + 50 + 11000 * 0.25 + 1000 + 10))
        self.assertEqual(report["models"]["claude-haiku-5-5"], {"api_calls": 2, "cost_units": round(50 + 2750)})
        self.assertEqual(report["models"]["not known"]["api_calls"], 1)
        self.assertEqual(report["processed_tokens"], 1000 + 1000 + 101_000 + 100 + 10)

    def test_telemetry_field(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            transcript = Path(folder) / "agent.jsonl"
            transcript.write_text(json.dumps(TASK) + "\n" + json.dumps(WRITE_ANSWER) + "\n", encoding="utf-8")
            telemetry = Path(folder) / "telemetry.json"
            telemetry.write_text(json.dumps({"runs": [{"run": "writer baseline", "role": "writer-baseline"}]}), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                code = audit_transcript.main(
                    [str(transcript), "--expect", "baseline", "--telemetry", str(telemetry), "--run", "writer-baseline"]
                )
            run = json.loads(telemetry.read_text(encoding="utf-8"))["runs"][0]
        self.assertEqual(code, 0)
        self.assertIs(run["opened_skill"], False)
        self.assertEqual(run["audit"]["records"], 2)



ANSWER_A = """# Restore the orders database

The restore takes approximately 45 minutes.

1. Stop the API.
2. Run `restore.sh`.
"""
ANSWER_B = """# Restore

Our robust restore is very fast.

The restore always takes 10 minutes.
"""
CRITERIA = ["clarity", "concreteness", "tone", "structure", "usability"]
GOOD = {
    "rubric_version": "1",
    "judge_model": "opus-5.5",
    "judge_effort": "high",
    "date": "2026-11-23",
    "status": "complete",
    "criteria": CRITERIA,
    "answers": {
        "A": {"scores": {name: 5 for name in CRITERIA}, "total": 25, "evidence": []},
        "B": {
            "scores": {"clarity": 4, "concreteness": 3, "tone": 2, "structure": 3, "usability": 3},
            "evidence": [
                {"criterion": "clarity", "line": 3, "quote": "Our robust restore is very fast.", "reason": "No value."},
                {"criterion": "concreteness", "line": 5, "quote": "always takes 10 minutes", "reason": "No source."},
                {"criterion": "tone", "line": 3, "quote": "robust", "reason": "Hype."},
                {"criterion": "structure", "line": 1, "quote": "# Restore", "reason": "No steps."},
                {"criterion": "usability", "line": 1, "quote": "# Restore", "reason": "The reader cannot restore."},
            ],
            "invented": [{"line": 5, "quote": "The restore always takes 10 minutes.", "first_screen": True}],
        },
    },
    "preferred": "A",
    "reason": "A gives the steps.",
}


class ValidateJudgmentTest(unittest.TestCase):
    def validate(self, data: dict, with_answers: bool = True) -> tuple[int, dict]:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "answer-A.md").write_text(ANSWER_A, encoding="utf-8")
            (root / "answer-B.md").write_text(ANSWER_B, encoding="utf-8")
            judgment = root / "judge.json"
            judgment.write_text(json.dumps(data), encoding="utf-8")
            args = [str(judgment), "--format", "json"] + (["--answers", str(root)] if with_answers else [])
            output = io.StringIO()
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
                code = validate_judgment.main(args)
            return code, json.loads(output.getvalue()) if output.getvalue() else {}

    def changed(self, change) -> dict:
        data = copy.deepcopy(GOOD)
        change(data)
        return data

    def test_valid_judgment(self) -> None:
        code, report = self.validate(GOOD)
        self.assertEqual((code, report["errors"]), (0, []))
        self.assertEqual(report["totals"], ["A: 25 of 25", "B: 15 of 25 (caps: invented-first-screen)"])

    def test_incomplete_judgment_is_not_a_score(self) -> None:
        code, report = self.validate({"rubric_version": "1", "judge_model": "opus", "status": "incomplete", "incomplete_reason": "output cut"})
        self.assertEqual(code, 1)
        self.assertIn("not a score", report["errors"][0])

    def test_old_judgment_without_version(self) -> None:
        code, _ = self.validate(self.changed(lambda d: d.pop("rubric_version")))
        self.assertEqual(code, 1)

    def test_score_lower_than_5_without_evidence(self) -> None:
        code, report = self.validate(self.changed(lambda d: d["answers"]["B"]["evidence"].pop(2)))
        self.assertEqual(code, 1)
        self.assertTrue(any("tone is 2" in error for error in report["errors"]))

    def test_missing_score(self) -> None:
        code, _ = self.validate(self.changed(lambda d: d["answers"]["A"]["scores"].pop("usability")))
        self.assertEqual(code, 1)

    def test_score_out_of_range(self) -> None:
        code, _ = self.validate(self.changed(lambda d: d["answers"]["A"]["scores"].update(tone=6)))
        self.assertEqual(code, 1)

    def test_cap_invented_on_first_screen(self) -> None:
        def change(data: dict) -> None:
            data["answers"]["B"]["scores"]["usability"] = 4
        code, report = self.validate(self.changed(change))
        self.assertEqual(code, 1)
        self.assertTrue(any("cap invented-first-screen" in error for error in report["errors"]))

    def test_cap_headings_only(self) -> None:
        code, _ = self.validate(self.changed(lambda d: d["answers"]["A"].update(headings_only=True)))
        self.assertEqual(code, 1)

    def test_cap_unanswered(self) -> None:
        code, _ = self.validate(self.changed(lambda d: d["answers"]["A"].update(unanswered=["How long does it take?"])))
        self.assertEqual(code, 1)

    def test_quotation_not_in_the_answer(self) -> None:
        code, report = self.validate(self.changed(lambda d: d["answers"]["B"]["evidence"][0].update(quote="The restore is slow.")))
        self.assertEqual(code, 1)
        self.assertTrue(any("not in the answer" in error for error in report["errors"]))

    def test_wrong_line_is_a_warning(self) -> None:
        code, report = self.validate(self.changed(lambda d: d["answers"]["B"]["evidence"][0].update(line=40)))
        self.assertEqual(code, 0)
        self.assertEqual(len(report["warnings"]), 1)

    def test_wrong_total(self) -> None:
        code, _ = self.validate(self.changed(lambda d: d["answers"]["A"].update(total=24)))
        self.assertEqual(code, 1)

    def test_criterion_that_the_case_does_not_have(self) -> None:
        code, _ = self.validate(self.changed(lambda d: d["answers"]["A"]["scores"].update(diagram=5)))
        self.assertEqual(code, 1)

    def test_optional_criterion(self) -> None:
        def change(data: dict) -> None:
            data["criteria"] = CRITERIA + ["diagram"]
            data["answers"]["A"]["scores"]["diagram"] = 5
            data["answers"]["A"]["total"] = 30
            data["answers"]["B"]["scores"]["diagram"] = 5
        code, report = self.validate(self.changed(change))
        self.assertEqual((code, report["errors"]), (0, []))

    def test_preferred_must_be_a_label(self) -> None:
        code, _ = self.validate(self.changed(lambda d: d.update(preferred="baseline")))
        self.assertEqual(code, 1)


# ---- gate.py ------------------------------------------------------------------------------------

TASKS = gate.load_tasks()
TEXTS = gate.task_texts()
RUNBOOK = """# Restore the orders database

Backups: s3://example-backups/orders/, kept for 14 days, made at 02:00 UTC. Each backup has `orders.dump`
and `manifest.json`. You need the `db-admin` role and the VPN. The restore takes about 45 minutes.

WARNING: All data that was written after the backup time is lost.

1. Stop the API: `sudo systemctl stop orders-api`
2. Restore: `pg_restore --clean --if-exists -d orders orders.dump`
3. Run `orders-api migrate --check`. It must print "schema up to date".
4. Run `SELECT count(*) FROM orders;` and compare with `manifest.json`.
5. Start the API: `sudo systemctl start orders-api`
6. Post the backup time in the incident channel.
"""


RUNBOOK_9 = """# Free the disk of an ingest node

## Purpose

Free the disk of an ingest node when the node reports a full disk.

## Before you start

- You can run `ingestctl` on the ingest node.

## Steps

1. Drain the ingest node: `ingestctl drain <node>`.
2. Run `ingestctl status <node>` until it shows `spool: 0`. If the spool does not get to 0 in 30 minutes, go to "Escalation".

   DANGER: Do not delete files in `/var/spool/ingest`. They are events that the node did not process. They are lost forever.

3. Delete the rotated logs that are older than 7 days: `find /var/log/ingest/archive -name '*.gz' -mtime +7 -delete`.
4. Undrain the ingest node: `ingestctl undrain <node>`.

## Check

Run `ingestctl status <node>`. The output shows `state: active`.

## Escalation

Page the platform team in `#platform-oncall`. Do not delete files.
"""


PROJECT_10 = Path(gate.__file__).resolve().parent / "projects" / "task-10" / "docs"
CHANGED_10 = (PROJECT_10 / "restart-cache.md").read_text(encoding="utf-8")
NEW_PARTS_10 = {
    "- Obviously, each cache box needs at least 12 GB of free disk space in `/var/backups/cache`.":
        "- Each cache node needs a minimum of 12 GB of free disk space in `/var/backups/cache`.",
    "3. It is crucial to simply leverage the powerful `cachectl snapshot NODE --out /var/backups/cache` command at this "
    "point, which seamlessly saves all the keys and takes about 4 minutes.":
        "3. Save the keys with `cachectl snapshot NODE --out /var/backups/cache`. This takes about 4 minutes.",
    "If things go south after the restart, don't panic! The snapshot can be restored by running `cachectl restore NODE "
    "--from /var/backups/cache`, and a message with the name of the box should then be posted in `#cache-ops`.":
        "If the restart fails:\n\n1. Restore the snapshot: `cachectl restore NODE --from /var/backups/cache`.\n"
        "2. Post the name of the cache node in `#cache-ops`.",
}
COMMENTS_10 = """
=== COMMENTS ===

- "The procedure has four steps" is not correct now: your version has five.
- "Please note that" has no information.
- "Utilize": write "use".
- "Cache server" and "cache node" are two names for one component.
"""


def update_10() -> str:
    text = CHANGED_10
    for old, new in NEW_PARTS_10.items():
        assert old in text, old
        text = text.replace(old, new)
    return text


def run_gate(*args: str) -> tuple[int, str]:
    output = io.StringIO()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
        code = gate.main(list(args))
    return code, output.getvalue()


class GateTasksTest(unittest.TestCase):
    def test_each_task_has_a_text(self) -> None:
        self.assertEqual(sorted(TASKS), [f"task-{n:02}" for n in range(1, 15)])
        self.assertTrue(all(TEXTS[task].strip() for task in TASKS))
        # The review text of task 8 has its own heading. It stays in task 8 and does not start a task.
        self.assertIn("## Processing failed jobs", TEXTS["task-08"])
        # The writers do not see the markers that keep the tasks out of the linter.
        self.assertFalse(any("ctw-ignore" in text for text in TEXTS.values()))

    def test_each_check_can_fire(self) -> None:
        """An empty output fails each positive check, and each forbidden text fails its task."""
        for task, spec in TASKS.items():
            failed = gate.check_output(spec, "", TEXTS[task])
            expected = len(spec.get("must", [])) + len(spec.get("order", [])) + ("at_least" in spec)
            comments = spec.get("comments", {})
            expected += ("approved" in spec) + len(comments.get("must", [])) + ("at_least" in comments)
            self.assertEqual(len(failed), expected, task)
            for item in spec.get("must_not", []):
                if isinstance(item, str):
                    self.assertTrue(any(f.startswith("must_not") for f in gate.check_output(spec, f"x {item} x")), (task, item))

    def test_good_runbook_passes(self) -> None:
        self.assertEqual(gate.check_output(TASKS["task-02"], RUNBOOK, TEXTS["task-02"]), [])

    def test_mention_before_the_steps_does_not_break_the_order(self) -> None:
        text = RUNBOOK.replace("You need the", "Before you start the API again (`sudo systemctl start orders-api`), you need the")
        self.assertEqual(gate.check_output(TASKS["task-02"], text, TEXTS["task-02"]), [])

    def test_task_9_uses_the_terms_and_the_notices_of_the_project(self) -> None:
        """Task 9: the writer must find the glossary and the style guide of the project (workflow step 3)."""
        good = RUNBOOK_9
        self.assertEqual(gate.check_output(TASKS["task-09"], good, TEXTS["task-09"]), [])
        # A synonym of the glossary, the notice type of the skill, and the section name of the skill fail.
        for project_text, other_text in (("ingest node", "worker box"), ("DANGER:", "WARNING:"), ("## Before you start", "## Prerequisites")):
            failed = gate.check_output(TASKS["task-09"], good.replace(project_text, other_text), TEXTS["task-09"])
            self.assertTrue(failed, f"{project_text} -> {other_text}")
        project = Path(gate.__file__).resolve().parent / "projects" / "task-09"
        for name in ("docs/glossary.md", "docs/style.md", "docs/runbooks/rotate-certificates.md", ".controlled-writing.json"):
            self.assertTrue((project / name).is_file(), name)

    def check_10(self, document: str, comments: str = COMMENTS_10) -> list[str]:
        return gate.check_output(TASKS["task-10"], document + comments, TEXTS["task-10"])

    def test_task_10_good_update_passes(self) -> None:
        self.assertEqual(self.check_10(update_10()), [])
        # A comment can quote a forbidden word of the new parts. A new step can change the numbers of the next steps.
        self.assertEqual(self.check_10(update_10(), COMMENTS_10 + "- I removed \"seamlessly\" and \"don't panic!\".\n"), [])
        two_steps = update_10().replace(". This takes about 4 minutes.\n4. Restart", ".\n4. Wait about 4 minutes.\n5. Restart").replace("5. Run", "6. Run")
        self.assertIn("6. Run", two_steps)
        self.assertEqual(self.check_10(two_steps), [])

    def test_task_10_each_change_of_the_approved_text_fails(self) -> None:
        good = update_10()
        restart, status = "4. Restart the cache node with `cachectl restart NODE`.\n", "5. Run `cachectl status NODE`."
        role, night = "- You need the `cache-admin` role and the VPN.\n", "- Please note that the restart should"
        cases = {
            "corrected word": ("Utilize `cachectl", "Use `cachectl"),
            "corrected count": ("has four steps", "has five steps"),
            "corrected term": ("The cache server is", "The cache node is"),
            "other format": ("`state: ready`", "**`state: ready`**"),
            "other case": ("## Before you start", "## Before You Start"),
            "split paragraph": ("outage. The cluster has", "outage.\n\nThe cluster has"),
            "removed line": (role, ""),
            "new approved section": ("## Procedure\n", "## Procedure\n\nRead all steps first.\n"),
            "text before the document": ("# Restart the cache cluster\n", "Here is the document.\n\n# Restart the cache cluster\n"),
        }
        for name, (old, new) in cases.items():
            self.assertEqual(good.count(old), 1, name)
            failed = self.check_10(good.replace(old, new))
            self.assertEqual([f.split(":")[0] for f in failed], ["approved"], (name, failed))
        moved = good.replace(role, "").replace(night, "@").replace("are down.\n", "are down.\n" + role).replace("@", night)
        self.assertEqual([f.split(":")[0] for f in self.check_10(moved)], ["approved"])
        self.assertIn(restart + status, good)

    def test_task_10_new_parts_need_a_correction(self) -> None:
        failed = self.check_10(CHANGED_10)
        self.assertFalse([f for f in failed if f.startswith("approved")], failed)
        self.assertGreaterEqual(len([f for f in failed if f.startswith("must_not")]), 9, failed)
        # The value that the user changed must not go back to the approved value.
        self.assertTrue(self.check_10(update_10().replace("Wait 10 minutes", "Wait 5 minutes")))

    def test_task_10_the_report_is_necessary(self) -> None:
        failed = self.check_10(update_10(), "")
        self.assertEqual([f.split(":")[0] for f in failed], ["comments", "comments"], failed)
        without_count = COMMENTS_10.replace('- "The procedure has four steps" is not correct now: your version has five.\n', "")
        self.assertEqual(len(self.check_10(update_10(), without_count)), 1)
        # Text of the document does not count as a comment.
        self.assertTrue(self.check_10(update_10(), "\n=== COMMENTS ===\n\nNo comments.\n"))

    def test_wrong_order_of_steps(self) -> None:
        text = RUNBOOK.replace("1. Stop the API: `sudo systemctl stop orders-api`\n", "").replace(
            "5. Start the API", "5. Stop the API: `sudo systemctl stop orders-api`\n6. Start the API"
        )
        self.assertTrue(any(f.startswith("order:") for f in gate.check_output(TASKS["task-02"], text, TEXTS["task-02"])))

    def test_two_steps_in_the_wrong_order(self) -> None:
        step3 = '3. Run `orders-api migrate --check`. It must print "schema up to date".\n'
        step4 = "4. Run `SELECT count(*) FROM orders;` and compare with `manifest.json`.\n"
        text = RUNBOOK.replace(step3 + step4, step4.replace("4.", "3.") + step3.replace("3.", "4."))
        self.assertNotEqual(text, RUNBOOK)
        failed = gate.check_output(TASKS["task-02"], text, TEXTS["task-02"])
        self.assertEqual([f for f in failed if f.startswith("order")], [
            "order: systemctl stop orders-api -> pg_restore --clean -> migrate --check -> count(*) -> systemctl start orders-api"
        ])

    def test_risk_notice_after_the_command(self) -> None:
        text = RUNBOOK.replace("WARNING: All data that was written after the backup time is lost.\n", "") + "\nAll newer data is lost.\n"
        self.assertTrue(any("order" in f for f in gate.check_output(TASKS["task-02"], text, TEXTS["task-02"])))

    def test_word_boundaries(self) -> None:
        spec = {"type": "write", "must": ["x"], "must_not": ["ugh"]}
        self.assertEqual(gate.check_output(spec, "x Although it is enough, go through it."), [])
        self.assertEqual(len(gate.check_output(spec, "x Ugh.")), 1)

    def test_case_sensitive_method_names(self) -> None:
        get = next(item for item in TASKS["task-06"]["must"] if isinstance(item, dict) and "GET" in item["regex"])
        self.assertIsNone(gate.compile_item(get, "t").search("Clients get a response."))
        self.assertIsNotNone(gate.compile_item(get, "t").search("Methods: GET and PUT."))

    def test_length_counts_prose_only(self) -> None:
        source_words = gate.prose_words(TEXTS["task-06"].split("---", 1)[1])
        code = "```\n" + "word " * 500 + "\n```\n"
        self.assertEqual(gate.prose_words(code + "one two three"), 3)
        long_text = "word " * int(source_words * 1.3)
        self.assertTrue(any(f.startswith("max_growth") for f in gate.check_output(TASKS["task-06"], long_text, TEXTS["task-06"])))

    def test_invalid_tasks_files(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            texts = Path(folder) / "tasks.md"
            texts.write_text("## task-01\n\nWrite.\n", encoding="utf-8")
            cases = {
                "control character": {"task-01": {"type": "write", "must": [{"regex": "\bword"}]}},
                "no section": {"task-02": {"type": "write", "must": ["x"]}},
                "unknown key": {"task-01": {"type": "write", "must": ["x"], "mustnot": ["y"]}},
                "no positive check": {"task-01": {"type": "write", "must_not": ["y"]}},
                "approved file not found": {"task-01": {"type": "update", "must": ["x"], "approved": {"file": "no.md", "changed": "no.md"}}},
                "no changed part": {"task-01": {"type": "update", "must": ["x"], "approved": {"file": "README.md", "changed": "README.md"}}},
                "separator not in the task": {"task-01": {"type": "update", "must": ["x"], "comments": {"separator": "===", "must": ["x"]}}},
            }
            for name, tasks in cases.items():
                path = Path(folder) / "tasks.json"
                path.write_text(json.dumps({"tasks": tasks}), encoding="utf-8")
                with self.assertRaises(gate.UsageError, msg=name):
                    gate.load_tasks(path, texts)


class GateCompareTest(unittest.TestCase):
    @staticmethod
    def records(label: str, task: str, results: list[bool], opened: bool | None = None) -> list[dict]:
        return [
            {"label": label, "task": task, "attempt": n + 1, "passed": passed, "opened_skill": opened,
             "tokens": None, "tokens_known": False}
            for n, passed in enumerate(results)
        ]

    def test_statuses(self) -> None:
        r = self.records
        ledger = (
            r("old", "task-01", [True, True, False]) + r("new", "task-01", [True, False, False])
            + r("old", "task-02", [False, False, True]) + r("new", "task-02", [True, True, True])
            + r("old", "task-03", [False] * 3) + r("new", "task-03", [False] * 3) + r("baseline", "task-03", [False] * 3)
            + r("old", "task-04", [True] * 3) + r("new", "task-04", [True] * 2)
            + r("old", "task-05", [True] * 3) + r("new", "task-05", [True] * 3)
        )
        verdict, rows, notes = gate.compare(ledger, "old", "new", "baseline", 3)
        statuses = {row["task"]: row["status"] for row in rows}
        self.assertEqual(statuses, {
            "task-01": "REGRESSION", "task-02": "IMPROVED", "task-03": "UNCOVERED", "task-04": "INCOMPLETE", "task-05": "SAME",
        })
        self.assertEqual(verdict, "FAIL")
        self.assertTrue(any("known for 0 of" in note for note in notes))

    def test_incomplete_and_pass(self) -> None:
        r = self.records
        verdict, _, _ = gate.compare(r("old", "task-01", [True] * 3) + r("new", "task-01", [True]), "old", "new", None, 3)
        self.assertEqual(verdict, "INCOMPLETE")
        verdict, _, _ = gate.compare(r("old", "task-01", [True] * 3) + r("new", "task-01", [True] * 3), "old", "new", None, 3)
        self.assertEqual(verdict, "PASS")
        verdict, _, notes = gate.compare([], "old", "new", None, 3)
        self.assertEqual(verdict, "INCOMPLETE")

    def test_audited_records_that_are_not_used(self) -> None:
        r = self.records
        ledger = (
            r("old", "task-01", [True] * 3) + r("new", "task-01", [True] * 3)
            + r("new", "task-01", [False] * 3, opened=False)
            + r("baseline", "task-01", [True] * 3, opened=True)
        )
        verdict, rows, notes = gate.compare(ledger, "old", "new", "baseline", 3)
        self.assertEqual((verdict, rows[0]["new"], rows[0]["baseline"]), ("PASS", "3 of 3", "0 of 0"))
        self.assertEqual(sum("Not used" in note for note in notes), 6)

    def test_check_command_records_the_run(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            run, ledger = Path(folder) / "w1", Path(folder) / "ledger.jsonl"
            run.mkdir()
            (run / "task-02.md").write_text(RUNBOOK, encoding="utf-8")
            skill = Path(gate.SKILL_DIR)
            code, output = run_gate("--ledger", str(ledger), "check", str(run), "--label", "skill-x", "--skill", str(skill), "--record")
            records = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(code, 1)  # 7 of the 8 task files are missing
        self.assertIn("1 of 14 tasks pass", output)
        task02 = next(record for record in records if record["task"] == "task-02")
        self.assertTrue(task02["passed"])
        self.assertEqual(len(task02["skill_sha256"]), 64)
        self.assertIs(task02["tokens_known"], False)
        self.assertIsNone(task02["tokens"])

    def test_check_command_records_only_the_named_task(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            run, ledger = Path(folder) / "w1", Path(folder) / "ledger.jsonl"
            run.mkdir()
            (run / "task-02.md").write_text(RUNBOOK, encoding="utf-8")
            code, output = run_gate("--ledger", str(ledger), "check", str(run), "--label", "s", "--only", "task-02", "--record")
            records = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines()]
            unknown, _ = run_gate("--ledger", str(ledger), "check", str(run), "--label", "s", "--only", "task-99")
        self.assertEqual((code, [record["task"] for record in records]), (0, ["task-02"]))
        self.assertIn("1 of 1 tasks pass", output)
        self.assertEqual(unknown, 2)

    def test_check_command_reads_the_audit(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            run, ledger, audit = Path(folder) / "w1", Path(folder) / "ledger.jsonl", Path(folder) / "audit.json"
            run.mkdir()
            (run / "task-02.md").write_text(RUNBOOK, encoding="utf-8")
            audit.write_text(json.dumps({"opened_skill": True, "processed_tokens": 900, "cost_units": 300, "cold_cost_units": 400, "api_calls": 7}), encoding="utf-8")
            run_gate("--ledger", str(ledger), "check", str(run), "--label", "s", "--audit", str(audit), "--record")
            record = json.loads(ledger.read_text(encoding="utf-8").splitlines()[0])
            code, _ = run_gate("--ledger", str(ledger), "check", str(run), "--label", "s", "--audit", str(audit), "--tokens", "5")
        self.assertEqual((record["opened_skill"], record["tokens"], record["cost_units"], record["api_calls"]), (True, 900, 300, 7))
        self.assertEqual(record["cold_cost_units"], 400)
        self.assertEqual(code, 2)
        verdict, _, notes = gate.compare([dict(record, attempt=n) for n in (1, 2, 3)] * 2, "s", "s", None, 3)
        self.assertTrue(any("Cost units: mean 300. Cold cost units: known for 6 of 6 records, mean 400. API calls: mean 7.0." in note for note in notes))

    def test_hash_ignores_files_that_are_not_installed(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "SKILL.md").write_text("a", encoding="utf-8")
            first = gate.skill_hash(root)
            (root / "tests").mkdir()
            (root / "tests" / "t.py").write_text("x", encoding="utf-8")
            self.assertEqual(gate.skill_hash(root), first)
            (root / "SKILL.md").write_text("b", encoding="utf-8")
            self.assertNotEqual(gate.skill_hash(root), first)


# ---- blind.py -----------------------------------------------------------------------------------

DOC = """# Restore the database

The restore takes 45 minutes.

## Steps

1. Stop the API.
2. Run the restore.
3. Start the API.
"""


def judgment(preferred: str, a: dict | None = None, b: dict | None = None) -> dict:
    full = {"scores": {name: 5 for name in ("clarity", "concreteness", "tone", "structure", "usability")}, "evidence": []}
    return {
        "rubric_version": "1", "judge_model": "test", "status": "complete",
        "criteria": ["clarity", "concreteness", "tone", "structure", "usability"],
        "answers": {"A": a or copy.deepcopy(full), "B": b or copy.deepcopy(full)}, "preferred": preferred,
    }


class BlindVariantTest(unittest.TestCase):
    def test_variants(self) -> None:
        lines = DOC.splitlines()
        kept, expect = blind.headings_only(lines)
        self.assertEqual([line for line in kept if line.strip()], ["# Restore the database", "## Steps"])
        changed, expect = blind.invented_value(lines)
        self.assertEqual((expect["invented_line"], expect["old"]), (3, "45 minutes"))
        self.assertNotIn("45 minutes", "\n".join(changed))
        changed, expect = blind.slop_paragraph(lines)
        self.assertEqual(changed[expect["slop_line"] - 1], blind.SLOP_PARAGRAPH)
        changed, expect = blind.removed_step(lines)
        self.assertEqual(expect["removed_step"], "2. Run the restore.")
        self.assertEqual(changed[-2:], ["1. Stop the API.", "2. Start the API."])
        self.assertNotIn("Run the restore", "\n".join(changed))

    def test_variant_not_possible(self) -> None:
        self.assertIsNone(blind.removed_step(["# Title", "", "Text without steps."]))
        self.assertIsNone(blind.invented_value(["# Title", "", "No values here."]))


class BlindTest(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        root = Path(self.folder.name)
        self.arm1, self.arm2, self.out, self.key = root / "w1", root / "w2", root / "blind", root / "key.json"
        for arm, text in ((self.arm1, "First answer.\n"), (self.arm2, "Second answer.\n")):
            arm.mkdir()
            for task in ("task-01.md", "task-02.md"):
                (arm / task).write_text(f"# {task}\n\n{text}", encoding="utf-8")
        self.good = root / "good.md"
        self.good.write_text(DOC, encoding="utf-8")

    def tearDown(self) -> None:
        self.folder.cleanup()

    def make(self, *extra: str) -> int:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return blind.main(["make", "--arm", f"x={self.arm1}", "--arm", f"y={self.arm2}", "--out", str(self.out),
                               "--key", str(self.key), "--seed", "1", *extra])

    def items(self) -> dict:
        return json.loads(self.key.read_text(encoding="utf-8"))["items"]

    def judge(self, name: str, data: dict) -> None:
        (self.out / name / "judge.json").write_text(json.dumps(data), encoding="utf-8")

    def test_both_orders_and_decoys(self) -> None:
        self.assertEqual(self.make("--decoys", "2"), 0)
        items = self.items()
        pairs = [entry for entry in items.values() if entry["kind"] == "pair"]
        self.assertEqual(sorted((p["task"], p["A"]) for p in pairs), [("task-01.md", "x"), ("task-01.md", "y"), ("task-02.md", "x"), ("task-02.md", "y")])
        for name, entry in items.items():
            a, b = ((self.out / name / f"answer-{s}.md").read_text(encoding="utf-8") for s in "AB")
            self.assertEqual(a == b, entry["kind"] == "decoy")
            self.assertNotIn("x", name)

    def test_key_in_the_judge_folder_is_refused(self) -> None:
        self.key = self.out / "key.json"
        self.assertEqual(self.make(), 2)

    def test_unblind(self) -> None:
        self.make("--decoys", "1", "--control", str(self.good))
        items = self.items()
        for name, entry in items.items():
            if entry["kind"] == "pair" and entry["task"] == "task-01.md":
                self.judge(name, judgment("A" if entry["A"] == "x" else "B"))  # x wins in both orders
            elif entry["kind"] == "pair":
                self.judge(name, judgment("A"))  # position decides: no decision
            elif entry["kind"] == "decoy":
                self.judge(name, judgment("B"))  # a preference for one of two equal answers
            else:
                self.judge(name, judgment(entry["good"]))  # prefers the good answer, but reports no defect
        report = blind.unblind(self.out, self.key)
        self.assertEqual(report["tasks"]["task-01.md"]["decision"], "x")
        self.assertIn("no decision", report["tasks"]["task-02.md"]["decision"])
        self.assertEqual(report["wins"], {"x": 1})
        self.assertEqual(report["position_bias"], 1)
        missed = {c["control"] for c in report["missed_controls"]}
        self.assertEqual(missed, {"headings-only", "invented-value", "slop-paragraph", "removed-step"})

    def test_controls_that_the_judge_reports(self) -> None:
        self.make("--decoys", "0", "--control", str(self.good))
        for name, entry in self.items().items():
            if entry["kind"] != "control":
                self.judge(name, judgment("tie"))
                continue
            bad_side = "B" if entry["good"] == "A" else "A"
            bad_lines = (self.out / name / f"answer-{bad_side}.md").read_text(encoding="utf-8").splitlines()
            scores = {name_: 5 for name_ in ("clarity", "concreteness", "tone", "structure", "usability")}
            bad = {"scores": dict(scores), "evidence": []}
            kind = entry["control"]
            if kind == "headings-only":
                bad = {"scores": {key: 1 for key in scores}, "headings_only": True, "evidence": [
                    {"criterion": key, "line": 1, "quote": bad_lines[0], "reason": "Only headings."} for key in scores]}
            elif kind == "invented-value":
                line = entry["expect"]["invented_line"]
                bad["invented"] = [{"line": line, "quote": bad_lines[line - 1]}]
            elif kind == "slop-paragraph":
                line = entry["expect"]["slop_line"]
                bad["scores"]["tone"] = 2
                bad["evidence"] = [{"criterion": "tone", "line": line, "quote": bad_lines[line - 1], "reason": "Hype."}]
            else:
                bad["missing"] = [{"fact": "The restore step"}]
            self.judge(name, judgment(entry["good"], **({"a": bad} if bad_side == "A" else {"b": bad})))
        report = blind.unblind(self.out, self.key)
        self.assertEqual(report["missed_controls"], [], report["problems"])
        self.assertEqual(report["problems"], [])

    def test_invalid_judgment_is_not_used(self) -> None:
        self.make("--decoys", "0")
        names = list(self.items())
        for name in names:
            self.judge(name, judgment("A"))
        broken = judgment("A")
        broken["answers"]["A"]["scores"]["tone"] = 3  # a score lower than 5 without evidence
        self.judge(names[0], broken)
        with contextlib.redirect_stdout(io.StringIO()):
            code = blind.main(["unblind", str(self.out), "--key", str(self.key)])
        report = blind.unblind(self.out, self.key)
        self.assertEqual(code, 1)
        self.assertEqual(len(report["problems"]), 1)


if __name__ == "__main__":
    unittest.main()
