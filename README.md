# Controlled technical writing

Version 1.2.1, 2027-01-01. The changes are in `CHANGELOG.md`.

This skill makes Claude write English, Spanish, and German documents that readers understand at the first reading. The documents have these qualities:

- Short sentences, one term for each thing, active voice, and numbered steps
- No filler, hype, emotion, or narrative
- Aids for the reader: key facts at the top, option tables, working examples, calculated values, rollback steps, and simple diagrams

A linter checks the result.

## How it works

Claude writes or rewrites a document in four phases. The diagram follows one note about an incident through the phases. It shows what Claude does in each phase, the script that helps, and the result.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/how-it-works-dark.svg">
  <img src="assets/diagrams/how-it-works-light.svg" width="854" alt="One note goes through four phases. The fact ledger keeps three facts and omits an opinion. The first draft loses the value 18%. The check finds the lost value, and the finished document has all three facts.">
</picture>

| Phase | What Claude does | Script |
|---|---|---|
| 1. Study the task | Lists the requirements, reads the glossary and the style guide of the project, and gets the rules for the document type | `brief.py` |
| 2. Make the fact ledger | Decides for each fact of the sources if the document uses it, and plans the sections | `make_ledger.py` |
| 3. Write the document | Writes with the rules for words, grammar, sentences, and structure | None |
| 4. Check the document | Corrects the problems that the script reports, in not more than three rounds, and examines the result with a checklist | `check.py` |

The example is short, to show the principle. A small task has no fact ledger. A review gives a list of problems and does not change the text. An update of an approved document changes only the new and changed parts.

## Status of Spanish and German

**No native speaker validated the support for Spanish and German.** The rules in `references/es/rules.md` and `references/de/rules.md`, the word lists in `lexicons/es/` and `lexicons/de/`, and the word forms in `scripts/ctw/languages/` can have errors. The tests and the checks on real documentation do not replace a review by a native speaker.

I am glad to get comments from native speakers of all countries. Open an issue in this repository. Give the word or the rule, what is wrong, a better text, and your country.

> Ningún hablante nativo validó todavía las reglas ni las listas de palabras en español. Agradezco los comentarios de hablantes nativos de todos los países. Abra una incidencia en este repositorio.

> Noch keine Person mit Deutsch als Muttersprache hat die Regeln und die Wortlisten für Deutsch geprüft. Kommentare aus allen deutschsprachigen Ländern sind willkommen. Öffnen Sie ein Issue in diesem Repository.

## Contents

| Path | Content |
|---|---|
| `SKILL.md` | Instructions for Claude: workflow, core rules, limits, linter, reference map |
| `references/` | Details and examples for each rule group, document skeletons, generated word tables |
| `lexicons/` | Word lists as JSON data. The linter and the generated tables use them. |
| `lexicons/es/`, `references/es/` | Word lists, rules, and word tables for Spanish |
| `lexicons/de/`, `references/de/` | Word lists, rules, and word tables for German |
| `scripts/lint_text.py` | Linter for Markdown and text files, with a check of Mermaid diagrams (Python standard library only) |
| `scripts/check_facts.py` | Fact check: compares the facts of the sources, the document, and the fact ledger. Reports a rewrite that is too long. |
| `scripts/make_ledger.py` | Makes a draft fact ledger from the source texts |
| `scripts/check_consistency.py` | Finds counts that do not match their items, and labels with different numbers in related documents |
| `scripts/draw_flow.py` | Draws a process diagram that follows one example through the steps (SVG, light and dark) |
| `scripts/check_graph.py` | Checks the causal links of a fact file and the dependency diagrams of a document |
| `scripts/brief.py` | Prints only the sections of the reference files that a task needs |
| `scripts/check.py` | Runs the linter, the consistency check, the fact check, and the diagram check with one command, and prints a short report |
| `CHANGELOG.md` | Changes for each version |
| `scripts/init_project.py` | Project setup: creates `.controlled-writing.json` and adds a block about the skill to `AGENTS.md` |
| `scripts/install.py` | Installs the skill for Claude Code, Codex, GitHub Copilot, or Cursor |
| `scripts/build_references.py` | Validates the word lists and generates the word tables |
| `scripts/ctw/` | The code that the scripts share. The main parts: Markdown, Mermaid, the project configuration, the rules of the linter, the fact check, and the graph check. |
| `scripts/ctw/languages/` | One module for each language: word forms, numbers, and the rules of the language. The detection of the language is in `registry.py`. |
| `assets/` | Review checklist, an example of a project configuration, CI templates (`assets/ci/`), and the diagram of this file (`assets/diagrams/`) |
| `tests/` | Unit tests and sample texts. `tests/test_skill_structure.py` gives the size ceilings of `SKILL.md`. |
| `evaluation/` | Rules and scripts for a test of the skill with writer agents and a judge |
| `SOURCES.md` | Public sources, licenses, and attribution statements |
| `LICENSE.md` | License of the skill: PolyForm Perimeter License 1.0.1 |

Requirements: an agent host that supports Agent Skills, for example Claude Code. For the scripts: Python 3.9 or later (tested with Python 3.14). For `--changed-since`: git.

## Install

The script `scripts/install.py` copies the skill without the folders `tests/` and `evaluation/` to the skills folder of an agent host. Default: user level, so that the skill is available in all your projects.

1. Get the files of the skill:

   ```shell
   git clone https://github.com/asteexx/controlled-technical-writing.git
   ```

   If you do not have git, select **Code** > **Download ZIP** on the page of the repository. Then extract the file.

2. Open a terminal in the new folder.
3. Install the skill:

   ```shell
   python scripts/install.py --host claude
   ```

4. Start a new session of the host. The host loads skills at the start of a session.

The commands in this file work in PowerShell on Windows, and in bash and zsh on macOS and Linux. If macOS or Linux does not find `python`, use `python3`.

| Host | `--host` | User level | Project level (`--project PATH`) |
|---|---|---|---|
| Claude Code | `claude` | `~/.claude/skills` | `.claude/skills` |
| OpenAI Codex | `codex` | `~/.agents/skills` | `.agents/skills` |
| GitHub Copilot | `copilot` | `~/.copilot/skills` | `.github/skills` |
| Cursor | `cursor` | `~/.cursor/skills` | `.cursor/skills` |

The folders come from the documentation of each host, read on 2026-11-20. For Claude Code, the variable `CLAUDE_CONFIG_DIR` replaces `~/.claude`. The documentation of Codex and Cursor gives no Windows path. On Windows, the script uses the home folder of the user for them.

Options:

| Option | Meaning |
|---|---|
| `--host HOST [HOST ...]` | One or more hosts |
| `--project PATH` | Install in the repository at `PATH`, not at user level |
| `--uninstall` | Remove the skill |
| `--dry-run` | Show the actions and change nothing |

To update the skill, run the same command again. The script replaces the earlier installation of this skill. It does not change a folder that has a different skill.

## Use

Claude uses the skill when you ask for an English, Spanish, or German document or for a rewrite of a text. The skill has skeletons for these document types:

- README, tutorial, how-to guide, and runbook
- Concept explanation, architecture decision record (ADR), decision request, and API reference
- Incident report, status report, investigation report, experiment report, and meeting summary
- Release notes, pull request description, commit message, and process proposal

To start the skill directly, type `/controlled-technical-writing` in Claude Code.

Examples of requests:

- "Write a runbook for restoring the orders database. Here are the facts: ..."
- "Rewrite this product text as neutral documentation."
- "Review this page and list the problems. Do not rewrite it."
- "Escribe un runbook en español para restaurar la base de datos."
- "Schreib eine Anleitung für die Wiederherstellung der Datenbank."

### Languages

The scripts find the language of each document from its words. English is the default for a very short text. To set the language, use one of these ways. The first one that is present decides. The codes are `en`, `es`, and `de`:

1. The option `--language es` of `lint_text.py`, `check.py`, `check_facts.py`, or `check_consistency.py`
2. The comment `<!-- ctw-language: es -->` in the document
3. The key `"language": "es"` in `.controlled-writing.json`

If the source is in one language and the document in another, the fact check compares the values: numbers, dates, names, versions, and code. It does not compare the sentences and the length.

The rules for Spanish are in `references/es/rules.md`. The rules for German are in `references/de/rules.md`.

### Profiles

| Profile | Sentence limits | Use it for |
|---|---|---|
| `standard` (default) | 25 words in an instruction, 30 words in other text | Most documents |
| `strict` | 20 and 25 words, all grammar rules | Safety instructions, regulated documents, text for machine translation |

For Spanish, the limits are 28 and 33 words in the standard profile, and 22 and 28 words in the strict profile. Spanish needs more words for the same content. German has the English limits.

### Run the linter yourself

```shell
python "$HOME/.claude/skills/controlled-technical-writing/scripts/lint_text.py" docs/guide.md
```

Give files or folders. For a folder, the linter checks all `.md`, `.markdown`, `.mdx`, and `.txt` files in it, except files in hidden folders. Exit code 0 means no errors.

| Option | Meaning |
|---|---|
| `--profile strict` | 20 and 25 words, all grammar rules |
| `--language en`, `--language es`, or `--language de` | Language of the documents. Default: automatic |
| `--mode specification` | Requirement keywords of RFC 2119 |
| `--format json` or `--format github` | Machine-readable result, or annotations for GitHub Actions |
| `--errors-only` | Do not show warnings |
| `--mermaid mmdc` | Also parse each diagram with the Mermaid CLI |
| `--changed-since REF` | Check only the text files that changed since the git reference `REF`, with uncommitted and untracked files |
| `--write-baseline FILE` | Write the current findings to a file |
| `--baseline FILE` | Hide the findings of the file. A finding matches by file, rule ID, matched text, and the text of its line, not by line number. |

### Check an existing repository

On the first run, an existing repository gets findings for all its old documents. To see only the new problems:

1. On the default branch, write the old findings to a baseline, and commit the file:

   ```shell
   python <skill-directory>/scripts/lint_text.py . --write-baseline .controlled-writing-baseline.json
   ```

2. In a branch, check the changed files only:

   ```shell
   python <skill-directory>/scripts/lint_text.py --changed-since origin/main --baseline .controlled-writing-baseline.json
   ```

To exclude generated files, vendor documents, or change logs, use the key `exclude` of `.controlled-writing.json`, for example `["CHANGELOG.md", "vendor/**", "!vendor/our-notes.md"]`.

### Continuous integration

The folder `assets/ci/` has templates for GitHub Actions (`github-actions.yml`) and GitLab CI (`gitlab-ci.yml`). They check the documents that a pull request or a merge request changes. Errors fail the job. On GitHub, each finding is an annotation on its line in the pull request. The templates expect the skill in the repository: `python scripts/install.py --host claude --project <repository>`.

### Run all checks with one command

```shell
python "$HOME/.claude/skills/controlled-technical-writing/scripts/check.py" docs/guide.md --source notes.md --ledger ledger.json
```

The script runs the linter, the consistency check, the fact check (with `--source`), and the check of a dependency diagram (with `--goal-node`). It gives each error with its line, and one line for each group of equal warnings. For a finding in a source or in the ledger, the name of the file is before the line: `notes.md:5`. The last line names the checks that did not run. Exit code 1 means errors.

### Get the rules for a task

```shell
python "$HOME/.claude/skills/controlled-technical-writing/scripts/brief.py" --type runbook --risk --ledger
```

The script prints only the sections of the reference files that the task needs: the skeleton of the document type, the rules for its content, and the checklist. Claude reads this output instead of the full files. Thus each task has less context, and each call of the model costs less. The output has not more than 24,000 characters, because a shell tool can cut a longer output. If the sections are longer, the script names the sections that it did not print.

### Check the facts of a rewrite

1. Make a draft fact ledger from the source:

   ```shell
   python "$HOME/.claude/skills/controlled-technical-writing/scripts/make_ledger.py" --source notes.md --output ledger.json
   ```

2. After the rewrite, compare the facts and the length:

   ```shell
   python "$HOME/.claude/skills/controlled-technical-writing/scripts/check_facts.py" --source notes.md --output docs/guide.md --ledger ledger.json --max-growth 15
   ```

The script reports values and statements of the document that are not in the sources, and facts of the sources that are not in the document. With `--max-growth 15`, it also reports a rewrite that has more than 15 % more words than the source. The reports are warnings. The format of the fact ledger is in `references/fact-ledger.md`.

### Check the causal links and the dependency diagrams

1. Before you write, check the graph of causal links in the fact file. The goal is the event that the question asks about:

   ```shell
   python "$HOME/.claude/skills/controlled-technical-writing/scripts/check_graph.py" --facts facts.md --goal E46
   ```

2. Get the arrows of the main diagram for the key events (not more than 15):

   ```shell
   python "$HOME/.claude/skills/controlled-technical-writing/scripts/check_graph.py" --facts facts.md --goal E46 --key E01,E04,E09,E21,E44
   ```

3. After the writing, check the dependency diagrams of the document:

   ```shell
   python "$HOME/.claude/skills/controlled-technical-writing/scripts/check_graph.py" --facts facts.md --goal E46 --document answer.md
   ```

The first command reports the breaks: chains of causes that stop before the goal. Add a missing link with `--bridge FROM:TO`. The second command gives the arrows between the key events and a draft of the diagram in Mermaid.

The third command checks the flowcharts with the line `%% dependencies`. It reports a goal without an arrow into it, and boxes without a path to the goal. These are errors (exit code 1). The details are in `references/fact-ledger.md`, section "Sources with causal links".

### Draw a process diagram

1. Write the steps, the example, and the marks in a JSON file. The file `assets/diagrams/how-it-works.json` is an example. The option `--help` gives the format.
2. Draw the diagram:

   ```shell
   python "$HOME/.claude/skills/controlled-technical-writing/scripts/draw_flow.py" docs/import.json --output docs/import
   ```

3. Copy the printed `<picture>` element to the document.

The script writes `docs/import-light.svg` and `docs/import-dark.svg`. GitHub shows the file that fits the theme of the reader. The diagram of the section "How it works" comes from this script.

### Check the consistency of related documents

```shell
python "$HOME/.claude/skills/controlled-technical-writing/scripts/check_consistency.py" report.md companion-report.md
```

The script reports a lead-in with a count that does not match the list or the table after it ("three rows" before a table with five rows). It also reports a label with different numbers in different files ("Storage - Archive 12" and "Storage - Archive 13"). The reports are warnings.

### Project settings

To set up a repository, run the setup script in its root. The script creates `.controlled-writing.json` and adds a short block about the skill to `AGENTS.md` (and to `CLAUDE.md` if it exists). The option `--dry-run` shows the changes and writes nothing.

```shell
python "$HOME/.claude/skills/controlled-technical-writing/scripts/init_project.py" --dry-run
```

To set the rules for a repository manually, put a file `.controlled-writing.json` in its root. The file can set the language, the spelling variant, the profile, and the permitted abbreviations. It can also add project words and the pattern of internal ticket numbers. The keys are in `lexicons/README.md`. Example: `assets/controlled-writing.example.json`.

## Maintain

1. Change a word list in `lexicons/`.
2. Generate the word tables:

   ```shell
   python scripts/build_references.py
   ```

3. Run the tests:

   ```shell
   python -m unittest discover -s tests
   ```

4. Install the new version (see "Install").

A new check script, or a new check of a script, gets a bad sample and a good sample in `tests/test_oracles.py`. The bad sample proves that the check can fire. Without it, a result of zero findings proves nothing.

### Add a language

1. Write the module `scripts/ctw/languages/<language>.py`. Use `spanish.py` as the example. `base.py` describes each field. If a field is missing, Python stops with an error.
2. Add the language to `ALL` in `scripts/ctw/languages/registry.py`.
3. Add the word lists in `lexicons/<code>/`. The lists of `abbreviations.json` have the IDs `<code>_known_abbreviations` and `<code>_not_abbreviations`.
4. Add the rules in `references/<code>/rules.md`. `brief.py` prints the section "Rules for <name> documents".
5. Generate the word tables with `python scripts/build_references.py`.
6. Add tests. Use `tests/test_spanish.py` as the example.

No other module in `scripts/` has a branch for one language. `tests/test_languages.py` checks this.

### Change a rule

SKILL.md has a budget of 250 lines. `tests/test_skill_structure.py` checks the size. To correct a fault, use the first step of this list that solves it:

1. Correct the tool: a message, an option, or a check of a script.
2. Correct an existing line of SKILL.md. Do not add a line.
3. Put the text in the reference file that the workflow tells the writer to read. Add a line to SKILL.md only if a test of a writer shows that the line is necessary.

Write the rule in the skill. Write the history and the reasons in `CHANGELOG.md`. Each version in `CHANGELOG.md` has a line "Size:" with the size of SKILL.md, and a line "Evidence:" with the result of the gate (`evaluation/README.md`).

## Sources and license

The rules and examples are written in own words. The word lists use public sources with open licenses. The list of sources and the attribution statements are in `SOURCES.md`. The skill is not affiliated with or endorsed by any author or owner of these sources.

The license of the skill is the PolyForm Perimeter License 1.0.1. The full text is in `LICENSE.md`. If this summary and the license differ, the license applies:

- You can use, change, and distribute the skill, also at work and in a company.
- You must not provide to others a product that competes with the skill, also if the product is free of charge.
- If you distribute a copy, include the license and the line that starts with "Required Notice:".

Copyright 2026 asteexx.
