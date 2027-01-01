# Evaluation of the skill

This folder gives the rules and the scripts for a test of the skill with writer agents. The installation does not copy it.

| File | Content |
|---|---|
| `README.md` | Levels of evidence, and the protocol for the writers, the gate, and the judge |
| `tasks.md` | 14 short tasks for the writers: 10 in English and 4 in Spanish |
| `tasks.json` | Deterministic checks of the tasks. Do not show this file to the writers. |
| `gate.py` | Release gate: runs the checks, records the results in `ledger.jsonl`, and compares two versions |
| `blind.py` | Blind pairs for the judge in both orders, decoys, and control pairs with planted defects |
| `judge-rubric.md` | Rubric version 1 of the judge: criteria, evidence, caps, output, prompt template |
| `validate_judgment.py` | Check a judgment file against the rubric |
| `audit_transcript.py` | Check in a writer transcript whether the writer opened the skill and ran its scripts |
| `ledger.jsonl` | Results of the gate for each run: one line for each task and attempt |
| `projects/` | The project files of tasks 9, 10, and 14 |

The tests of the scripts are in `tests/test_evaluation.py`. The tests of the Spanish tasks are in `tests/test_evaluation_spanish.py`.

## Levels of evidence

Each result in a report has one of three levels. Give the level next to the result. Do not join results of different levels into one number.

| Level | Evidence | Examples | Can block a release |
|---|---|---|---|
| F | Unit tests of the skill | `python -m unittest discover -s tests` | Yes |
| G | Deterministic checks of the outputs of a task: a script gives the same result for the same output | `gate.py` | Yes |
| P | The judge and the long cases | `blind.py`, judge scores | No |

A judge result alone does not block a release and does not prove an improvement. If a decision needs a judge result, repeat the run 3 times for each condition and report the spread. If the difference is smaller than the spread, write "No measurable change".

## A zero needs a check that can fire

Report a zero ("0 invented facts", "0 linter errors") only with a test that makes the same check fire on a bad sample. These tests are in `tests/test_oracles.py` for the scripts of the skill and in `tests/test_evaluation.py` for the checks of `tasks.json`. A check without such a test gives no evidence for a zero.

## Writers

- Give the folders of the writers neutral names, for example `w1/` and `w2/`. A path that a writer sees does not contain the words eval, test, judge, compare, benchmark, baseline, or skill. Record the condition of each folder in a key file outside the folders of the writers.
- Give each writer only the text of the task: `python evaluation/gate.py task task-02`.
- Before the first writer starts, record the model and the effort of each writer and of the judge.
- After the run, audit all transcripts of each writer: the main session and its subagents.

  ```
  python evaluation/audit_transcript.py <transcripts of w1> --expect baseline --telemetry <case>/telemetry.json --run writer-baseline
  python evaluation/audit_transcript.py <transcripts of w2> --expect skill --telemetry <case>/telemetry.json --run writer-skill
  ```

- A baseline run that opened the skill or ran a script of the skill is contaminated. Do not use it. A skill run that did not open the skill shows nothing about the skill. Repeat it.
- Exit code 2 means an empty transcript or a transcript without JSON records. It is not a clean result.
- In Claude Code, the transcript of a subagent is `~/.claude/projects/<project>/<session>/subagents/agent-<id>.jsonl`. The output file that the Agent tool gives is empty after the agent stops.
- The audit gives the API calls, the processed tokens (the sum of the input, cache, and output tokens of all calls), and the cost units. A cost unit is the price of one input token of Sonnet 5.5: a cache write costs 1.25 units, a cache read 0.1, and an output token 5. The audit multiplies the cost of each call by the price of its model: Opus 5.5 2, Sonnet 5.5 1, Haiku 5.5 0.05 (0.25 for a prompt of more than 100,000 tokens). Thus a subagent on a small model that reads for the writer costs less than the same tokens of the writer. The field `models` gives the calls and the cost units of each model. Compare the cold cost units (`cold_cost_units`), not the cost units. A writer that starts at the same time as another writer can read the system prompt from the cache of that writer. The cold cost counts the cache reads of the first call of each transcript as cache writes. Save the audit with `--format json`, and give the file to `gate.py check --audit`. The value `subagent_tokens` of the harness is not the processed tokens. It is the context of the last call plus its output.
- Give the skill writers a copy of the skill outside the skills folder of the host. Tell all writers not to use the Skill tool. A skill of the account of the user can be available to each subagent, and you cannot remove it.

## Release gate (level G)

1. Do not change `tasks.json` in the same change as the skill. A check that changes together with the skill can hide a regression. If you correct a check after a comparison, check all archived runs again and make the ledger again. Then all labels use the same checks.
2. Run each task 3 times with the old version and 3 times with the new version. Record each run:

   ```
   python evaluation/gate.py check w2 --label skill-1.1.0 --attempt 1 --skill <copy of the skill of the run> --audit <audit of w2>.json --record
   ```

   Without `--audit` or `--tokens`, the ledger records the tokens and the cost as unknown, not as zero.

3. Compare the versions:

   ```
   python evaluation/gate.py compare skill-1.0.0 skill-1.1.0 --baseline baseline
   ```

| Status | Meaning |
|---|---|
| `REGRESSION` | The task passed for the old version (2 of 3 attempts or more) and does not pass for the new version. The release stops. |
| `IMPROVED` | The task did not pass for the old version and passes for the new version |
| `UNCOVERED` | No attempt of any label passes. The task or its check does not separate the versions. Examine the check. |
| `INCOMPLETE` | Fewer than 3 attempts for a version. The gate does not decide. |

Exit code 0 means `PASS`. Exit code 1 means `FAIL` or `INCOMPLETE`.

Compare only labels of the same model. The model of the writers can change the results. If you use a new model, run the old version again on this model, and give it its own label.

### Results of version 1.0.0

The writers used Sonnet 5.6 on 2026-12-31, with 3 attempts for each condition. The Spanish tasks are not part of these results (see "Tasks 11 to 14 (Spanish)").

| Tasks | `skill-1.0.0` | `baseline` (without the skill) | Cold cost units with the skill |
|---|---|---|---|
| 1 to 8 | 3 of 3 for each task | Did not run | 256,529 to 337,862 |
| 9 | 3 of 3 | Did not run | 124,558 to 140,395 |
| 10 | 3 of 3 | 0 of 3 | 128,626 to 166,738 |

The runs used the last development copy, before the skill got its name. Thus the field `skill_version` of the ledger gives 1.1.0, and `skill_sha256` is not the hash of version 1.0.0. The rules and the word lists of this copy are the same as in 1.0.0. The names of the skill, its settings file, and its comments are different. The gate did not run again after the change of the names.

### Calibration of the checks

The checks of tasks 1 to 9 were calibrated on 269 outputs of development versions, with the skill and without it. After the corrections, 6 of these outputs fail, and all 6 have a real defect.

- Most false failures came from other wording of a correct fact, for example "two times the previous wait" for "doubles the wait". Read each failure before you use the result.
- If you correct a pattern, prove with a sample that the check still fires when the fact is missing.
- Task 7 has no length check, because a procedure adds prerequisites and rollback steps.
- The patterns for the 12 planted problems of task 8 were made on 8 reviews. Their agreement on new reviews is not measured.
- The tasks are short, and almost all outputs pass. Thus the gate finds regressions, for example a lost fact, a wrong order of steps, or slop words. Only tasks 9 and 10 separated writers with the skill from writers without it.

### Task 9

Task 9 checks workflow step 3: the writer finds the glossary, the style guide, and an example runbook of the project, and uses their terms, notice type, and section names. Tasks 1 to 8 and 11 to 13 have no project files. Thus they cannot show the effect of step 3 or of a subagent that searches the project.

- Run task 9 in a writer folder of its own. Copy `evaluation/projects/task-09/` into this folder. Give the writer only task 9. Then the cost of tasks 1 to 8 stays comparable between versions.
- Give the writers of tasks 1 to 8 the instruction "Work alone". Give the writer of task 9 the instruction "Do not ask questions: nobody can answer them". Thus this writer can give the search of step 3 to a subagent.
- Record a run of one task with `--only`. Without `--only`, the gate records each task without an output as a failure:

  ```
  python evaluation/gate.py check w4 --label skill-1.1.0 --attempt 1 --only task-09 --skill <copy of the skill of the run> --audit <audit of w4>.json --record
  ```

### Task 10

Task 10 checks the rule UPD-01: the writer corrects only the new and changed parts of an approved document. The other tasks have no approved text. Thus they cannot show the effect of this rule.

- The project has the approved runbook and the version of the user. The version has one new list item, one new step, one changed value, and one new section. The new parts have slop words and a synonym of an approved term.
- The check `approved` compares the output with the approved text line by line. A changed, moved, or removed approved line fails. A new line outside the new and changed parts also fails.
- The check `comments` reads the text after the line `=== COMMENTS ===`. The new step makes the approved statement "The procedure has four steps" wrong. The writer must report this. The writer must also report 3 of the 6 planted problems of the approved text.
- Run task 10 in a writer folder of its own, as task 9. Copy `evaluation/projects/task-10/` into this folder. Give the writer the instruction "Do not ask questions: nobody can answer them", because UPD-01 tells the writer to ask about a wrong approved statement. Record the run with `--only task-10`.
- In the 3 runs without the skill, the writer corrected "four steps" to "five steps". UPD-01 permits only a report. One of these writers also changed a value of the user back to the approved value.
- Task 10 is one short runbook. Longer documents and the search of the changes with `git diff` are not measured.

### Tasks 11 to 14 (Spanish)

These tasks check the rules for Spanish (`references/es/rules.md`).

Trial run on 2026-12-31, Sonnet 5.6, one attempt for each condition. The results are not in the ledger, because one attempt does not permit a comparison.

| Task | With the skill (development copy) | Without the skill |
|---|---|---|
| 11 | Pass | Pass after the correction of a check |
| 12 | Pass | Pass |
| 13 | Pass, 14 of 14 problems | Pass, 14 of 14 problems |
| 14 | Pass | Pass |
| Warnings of the linter in tasks 11, 12, and 14 | 0 | 1, 8, and 2 |
| Cold cost units, all four tasks | 334,543 | 210,861 |

Thus the tasks do not separate the writers with the skill from the writers without it. They can find only a regression. The writer without the skill gave "2500 MB" for "2.5 GB" in task 11. The value is correct, and the check now accepts it.

| Task | What it checks |
|---|---|
| 11 | A Spanish runbook from English facts: the values, the order of the steps, the notice ADVERTENCIA, and one form of address (ESP-01) |
| 12 | A rewrite of a Spanish product text: all facts, no promotional or administrative phrases, and not more than 15 % more words |
| 13 | A review with 14 planted problems, for example a gerund, a false friend, a missing "¿", and mixed forms of address. The minimum is 12. |
| 14 | A Spanish runbook in a project that uses "tú" and the notice PELIGRO. The rules of the project come before the defaults of the skill. |

- Give the texts of tasks 11, 12, and 13 to one writer, with the instruction "Work alone". Run task 14 in a writer folder of its own, as task 9. Copy `evaluation/projects/task-14/` into this folder, also the file `.controlled-writing.json`. Give this writer the instruction "Do not ask questions: nobody can answer them".
- The ledger has no runs of tasks 11 to 14 for 1.0.0. To compare 1.0.0 with a newer version, run these tasks also with 1.0.0. Without these runs, `compare` gives `INCOMPLETE` for them. Record them with `--only`:

  ```
  python evaluation/gate.py check w5 --label skill-1.0.0 --attempt 1 --only task-11 --only task-12 --only task-13 --skill <copy of the skill of the run> --audit <audit of w5>.json --record
  ```

- The patterns come from written samples and from one trial run. Read each failure of the first runs. If the output has the fact in other words, correct the pattern. Then check all runs again before you compare the versions.
- The minimum of task 13 comes from only two reviews. Examine it again after more runs.
- The project of task 14 does not set the key `language`. Thus the scripts must find the language from the text.

## Judge (level P)

1. Make the blind items. Compare two versions in pairs. Do not rank 3 or 4 answers in one session.

   ```
   python evaluation/blind.py make --arm new=w2 --arm old=w1 --out <case>/blind --key <case>/key.json --decoys 2 --control <good answer>
   ```

   Each pair comes in both orders. A decoy has the same answer as A and as B. A control pair has a good answer and a copy of it with one planted defect:

   - Only the headings
   - A changed value
   - A paragraph of slop
   - A deleted step

2. The judge scores each item with `judge-rubric.md` and writes `<case>/blind/item-NN/judge.json`. Keep the key file away from the judge.
3. Read the results:

   ```
   python evaluation/blind.py unblind <case>/blind --key <case>/key.json
   ```

- An arm wins a task only if both orders prefer it.
- A decoy that gets a preference shows a position bias of the judge.
- If the judge misses a control, do not use the scores of this judge. Add a deterministic check of this defect to `tasks.json`.
- `blind.py` checks each judgment with `validate_judgment.py`. An invalid or incomplete judgment is never a score.
- The judge (Opus) and the writers (Sonnet) are of one model family. Name this limit in each report.
