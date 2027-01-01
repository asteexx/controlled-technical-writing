# Change log

## 1.2.1, 2027-01-01

Corrections of the scripts, and a new structure of their code. The rules and the word lists did not change.

Corrected:

- All scripts find code blocks with the same rules, those of CommonMark. Before, an example with a code block in a code block gave false findings in the linter, and the fact check ignored the text after it.
- A line that starts with text between three backticks is not the start of a code block.
- If a code fence is not closed before the next fence, the linter names both lines (GEN-02). Before, it named the last fence of the file.
- `scripts/make_ledger.py` makes no records for the lines of a diagram in a quotation. It creates the folder of the output file.
- `scripts/check_graph.py` finds diagrams in a quotation and diagrams with front matter. Before, it reported that the document has no flowchart.
- `scripts/check_graph.py` and `scripts/make_ledger.py` write UTF-8 to each console. Before, they stopped on a Windows console with a different encoding.
- `scripts/check.py` names the file of a finding in a source or in the ledger. Before, its line looked like a line of the document.
- `scripts/check_consistency.py` uses the language of the project configuration.
- An incorrect value in `.controlled-writing.json` gives a message and exit code 2, also in a word list of the project. Before, some values gave a Python error, and the scripts ignored others.
- `scripts/build_references.py` writes the word tables with Python 3.9.
- `evaluation/audit_transcript.py` counts `scripts/draw_flow.py` as a script of the skill.

Changed:

- The scripts share their code in the package `scripts/ctw/`. The commands and their options did not change.
- Each language has one module. `README.md` describes how to add a language.

Evidence:

- Level F: all unit tests pass with Python 3.9 and 3.13. Each correction has a test that failed before.
- Level G: the gate did not run. SKILL.md did not change. The report of `check.py` has the file name for findings in other files.
- After the corrections, the new structure gave the same output as the code before it for 845 recorded commands, 1500 random graphs, and 900 random documents.

Size: SKILL.md 258 lines (193 not empty), 27,670 bytes. Description: 845 characters.

Known limits:

- The correction for Windows consoles ran only with a simulated encoding on macOS.
- The scripts do not find a code fence on the same line as a list marker. Version 1.2.0 has the same limit.

## 1.2.0, 2027-01-01

Process diagrams show what changes in each step.

Added:

- `scripts/draw_flow.py` draws a process diagram from a JSON file. The diagram follows one example through the steps, and shows the result of each step in a card. The script writes a light and a dark SVG file.
- The section "Diagrams of a process" in `references/reader-aids.md` (AID-08). `brief.py --diagram process` prints it.
- Rules for all diagrams (AID-08): one message, the thing that moves between the boxes, one main path, one meaning for each color, and a look at the drawn diagram.
- The section "How it works" in `README.md`, with a diagram of the script.
- `tests/test_draw_flow.py`, and two limits in `references/sentences-and-lists.md`.

Changed:

- New examples for the diagram of statuses and the diagram of a decision.

Evidence:

- Level F: all unit tests pass.
- Level G: the gate did not run. One sentence of SKILL.md about diagrams changed.
- The example in `README.md` is the output of the scripts for a note of 25 words. `check.py` found the word without a value and the lost number.

Size: SKILL.md 258 lines (193 not empty), 27,670 bytes. Description: 845 characters.

Known limits:

- No writer agent made a diagram with the script in a test.
- On a small screen, the reader must enlarge the diagram.

## 1.1.1, 2027-01-01

Corrections before the first public release. The rules and the word lists did not change.

Changed:

- New examples for the process proposal, the table cells, the consistency rules, and the labels of inferences.
- `README.md` gives the download of the skill, and commands for Windows, macOS, and Linux.

Corrected:

- `scripts/install.py` accepts a source folder with a different name. Before, the installation from the ZIP file of GitHub stopped with an error.
- `scripts/init_project.py` always writes the correct name of the skill to `AGENTS.md`.
- The test of the source folder uses a temporary folder. Before, in a folder with a different name, the test installed the skill next to this folder.

Evidence:

- Level F: all unit tests pass.
- Level G: the gate did not run. SKILL.md did not change.

Size: SKILL.md 258 lines (193 not empty), 27,519 bytes. Description: 845 characters.

## 1.1.0, 2027-01-01

German is the third language of the skill.

Added:

- German documents, with automatic detection of the language and the option `--language de`. The rules are in `references/de/rules.md`, and the word lists are in `lexicons/de/`.
- Three rules for German only: one form of address (DEU-01), compounds as one word or with hyphens (DEU-02), and one number format (DEU-03).
- Linter checks for German steps (SEN-02, PRO-02), headings, lists, notices, abbreviations in compounds, and quotations with „ “ and » «. The period of "12. November" or "z. B." does not end a sentence.
- Fact check for German dates, times, units, numbers, and number words. The name "API" of an English source matches "API-Schlüssel".
- Consistency check for German counts ("drei neue Dienste").
- `tests/test_german.py` with 32 tests, and two German samples.

Changed:

- `scripts/build_references.py` makes the word tables of each language from one template. The tables for English and Spanish did not change.

Evidence:

- Level F: all unit tests pass.
- Level G: the gate did not run. The change of SKILL.md is only the text about the languages. `evaluation/` has no German task.
- The linter ran on 37 German pages of the Kubernetes documentation (41,439 words). The language was correct for all 37 pages. The false findings that a review of the output showed are corrected and have tests.

Size: SKILL.md 258 lines (193 not empty), 27,519 bytes. Description: 845 characters.

Known limits:

- **No native speaker validated the support for German.** Comments from native speakers are welcome (`README.md`, section "Status of Spanish and German").
- No writer agent made a German document with the skill in a test.
- The linter does not find a long distance between the two parts of a verb ("Schalten Sie ... aus"). The rule is in `references/de/rules.md`.

## 1.0.0, 2027-01-01

First release of the skill.

Content:

- `SKILL.md`: a workflow for four tasks (write, rewrite, review, and update of an approved document), the core rules, the limits, and a map of the reference files.
- English and Spanish documents, with automatic detection of the language. The Spanish rules are in `references/es/rules.md`, and the Spanish word lists are in `lexicons/es/`.
- Two profiles (standard and strict), and a specification mode with the requirement keywords of RFC 2119.
- `references/`: the rules with examples, skeletons for the document types, and the word tables.
- `lexicons/`: the word lists as JSON data.
- `scripts/`: the linter, the checks of facts, consistency, and causal links, the brief for a task, the project setup, and the installer for Claude Code, Codex, GitHub Copilot, and Cursor.
- `tests/`: the unit tests.
- `evaluation/`: 14 tasks for writer agents, a release gate with deterministic checks, and a protocol for a blind judge.
- `LICENSE.md`: the PolyForm Perimeter License 1.0.1.

Evidence (level G, `evaluation/ledger.jsonl`, writers on Sonnet 5.6, 2026-12-31):

- All 10 English tasks pass in 3 of 3 attempts with the skill.
- Without the skill, task 10 passes in 0 of 3 attempts. Tasks 1 to 9 did not run without the skill on this model.
- The four Spanish tasks (11 to 14) had one trial run: the writers with the skill and the writers without it passed all four.
- The runs used the last development copy, before the skill got its name. Its rules and word lists are the same as in 1.0.0. The gate did not run again after the change of the names.

Size: SKILL.md 258 lines (193 not empty), 27,333 bytes. Description: 827 characters.

Known limits:

- **No native speaker validated the support for Spanish.** Comments from native speakers are welcome (`README.md`, section "Status of Spanish").
- SKILL.md is above its budget of 250 lines.
