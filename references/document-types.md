# Document types

Skeletons for frequent document types. If the project has its own template, use the project template. Remove each section that has no content. Do not fill a section with general text.

Exception: keep the sections "Not done or not verified" and "Limits" also when they are empty, and write "None." in them. Then the reader knows that the author checked them.

The column "Type" gives the text type of each section:

- P: procedural text (instructions, not more than 25 words per sentence, 20 in the strict profile)
- D: descriptive text (information, not more than 30 words per sentence, 25 in the strict profile)

## Select the type

Select the type by the need of the reader. Do not mix two needs in one document. Link to the other document.

| Need of the reader | Type |
|---|---|
| Learn: do a first task with help | Tutorial |
| Do: complete a known task | How-to guide and runbook |
| Look up: find an option, a value, or a code | API and component reference, README |
| Understand: know how a system works and why | Concept explanation, architecture decision record (ADR) |
| Decide: select an option | Decision request |
| Know the state or the result of work | Status report, incident report, investigation report, experiment report, release notes, pull request description |

## README

| Section | Type | Content |
|---|---|---|
| Title | - | Name of the project |
| Summary | D | One or two sentences: what the project does and for whom |
| Requirements | D | List: runtime, versions, access |
| Installation | P | Numbered steps |
| Usage | P | One complete example for each main task: the command in a code block, then the result |
| Command-line options | D | Table: option, meaning, default |
| Configuration | D | Table: option, values, default, description |
| Documentation | D | Links to other documents |
| License | D | One sentence and a link |

Do not start with a story about the project, a list of advantages, or badges that the reader does not need.

## Tutorial

A tutorial teaches a new reader one task. The reader does the task with the tutorial. A tutorial gives one way, not all options. A how-to guide is for a reader who knows the system and has a task.

| Section | Type | Content |
|---|---|---|
| Title | - | The result: "Deploy a first service to the test cluster" |
| Result | D | One or two sentences: what the reader makes, and what the reader learns |
| Prerequisites | D | List: access, tools, versions. The tutorial starts from a clean system with these items. |
| Steps | P | Numbered steps. Each step gives a result that the reader can see and check. No options and no background in the steps. |
| Check | P | How the reader confirms that the result works |
| Next | D | Links to how-to guides, reference pages, and concept explanations |

If the sources do not show that each step works on a clean system, tell the user in your reply that nobody tested the steps.

## How-to guide and runbook

| Section | Type | Content |
|---|---|---|
| Title | - | Starts with a verb: "Restore the database from a backup" |
| Purpose | D | One sentence: what the procedure does, and when to use it |
| Prerequisites | D | List: access, tools, versions, conditions |
| Risk notices | - | Notices that apply to the full procedure (SAF) |
| Steps | P | Numbered steps, one action each, with results and limits. Each command in a code block (PRO-07). |
| Result | D | How the reader knows that the procedure is complete |
| Rollback | P | Steps to undo the procedure (AID-05). If the procedure cannot be undone, say so in a risk notice. |
| Troubleshooting | P | Table: message or code, cause, action, safe to repeat, state after the failure (AID-06). Only for failures that the sources name. |

Engineers use a runbook during an incident. Put the most frequent case first. Give exact commands.

## Concept explanation

A concept explanation tells the reader how a part of a system works, and why. It gives no steps.

| Section | Type | Content |
|---|---|---|
| Title | - | The concept: "How the ingest queue keeps events" |
| Summary | D | Two or three sentences: what the concept is, and what it means for the reader |
| How it works | D | The parts and their relations, in the order of the flow. A diagram for four or more parts (AID-08). |
| Limits and trade-offs | D | What the design does not do, and the reasons (AID-09) |
| Related documents | D | Links to the how-to guides and to the reference |

If the reader must do something, link to a how-to guide. Do not put steps in the explanation.

## Architecture decision record (ADR)

| Section | Type | Content |
|---|---|---|
| Title | - | The decision, as a short statement: "Use PostgreSQL for order data" |
| Status | - | Proposed, accepted, rejected, or replaced by ADR-<number> |
| Date | - | Date of the decision |
| Context | D | The problem and the constraints, as facts. No history that the decision does not need. |
| Options | D | Table: each option against each requirement of the context, and the cost. Facts and values, not opinions. |
| Decision | D | The selected option, in one sentence. Then the reasons. |
| Consequences | D | What changes, including the costs and the risks of the decision. What the team must do. What risks remain. |

Compare each option against each requirement in the context. Use the facts of the sources and the values that you calculate from them. If the sources give only the reasons for the decision, write these reasons in the table. You can use general technical knowledge about the options if it is true in all setups. Write "Not evaluated" only for a requirement that nobody evaluated.

## Decision request

A decision request asks a person or a group for a decision. An ADR records a decision after the team takes it. When the team takes the decision, write an ADR and link the request.

| Section | Type | Content |
|---|---|---|
| Title | - | The decision that is necessary: "Select the database for order data" |
| Request | P | Who must decide, and by when (AID-10) |
| Recommendation | D | The option that you recommend and the main reason, in one or two sentences |
| Options | D | Table: each option against each requirement, with the cost and the risk (AID-07) |
| Effect of no decision | D | What happens if nobody decides by the date |
| Context | D | Only the facts that the decision needs |
| Open questions | D | List: the question and the person who will answer it |

Put the request and the recommendation first. Then the reader can decide from the first screen.

## API and component reference

| Section | Type | Content |
|---|---|---|
| Name | - | Name of the endpoint, command, or component, exactly as in the code |
| Description | D | One sentence: what it does |
| Request or syntax | - | Code block |
| Parameters | D | Table: name, type, required (yes/no), default, description |
| Response or output | D | Table or code block, with each status or exit code |
| Errors | D | Table: code, cause, action |
| Example | - | One complete, working example |

In a table, a description can be a phrase (SEN-04). It must start with the same word type in all rows.

## Incident report

| Section | Type | Content |
|---|---|---|
| Summary | D | What failed, when, for how long, and the effect on users, in two to four sentences |
| Impact | D | Numbers: affected users, failed requests, duration, data loss. Also the time to detect and the time to restore, calculated from the timeline (AID-04). |
| Timeline | D | Table: time (UTC), event. Facts only, no narrative. |
| Cause | D | The direct cause and the contributing causes, with evidence (REF-01). Use the cause that the sources state. If you see a different cause, add it as a contributing cause. |
| Resolution | D | What the team did to restore the service |
| Actions | D | Table: action, owner, due date, status |

Do not blame persons. Name roles and systems. Do not guess a cause. If the cause is not known, write that it is not known and what the team will examine.

## Release notes

| Section | Type | Content |
|---|---|---|
| Version and date | - | "Version 3.2.0, 2026-11-20" |
| Summary | D | One or two sentences about the most important changes |
| Action of the reader | P | One sentence: what the reader must do for this version, with a link to the upgrade steps. If nothing: "You do not need to do anything." |
| Breaking changes and upgrade steps | P | Each change that breaks compatibility, and the steps that the reader must do before or after the upgrade. Put this section after the action. Do not repeat these items. |
| New features | D | One item for each feature: what the reader can do now, with an example command |
| Changed behavior | D | One item for each change in behavior |
| Performance | D | Each improvement with the measured values (AID-04, "Measured values"). If nobody measured it, write "Not measured". |
| Fixed problems | D | One item for each corrected problem: the old behavior, then the new behavior. Not the code change. |
| Deprecations | D | What the team will remove, in which version, and what to use instead |
| Changes for maintainers | D | Changes to the build, the tests, and the internal code. Put this section last. |

Rules for release notes:

- Describe the released system, not the work of the team. Use the simple present: "The CLI accepts a `--dry-run` option." Not "We have added". No "We are excited to announce".
- Each item says what changed, what it gives the reader, and how to use it.
- The first sentence of each item is complete alone. A reader who reads only the first sentences knows all changes.
- Put ticket and pull request codes at the end of the item, in parentheses: "(#1423)".
- If the release has no change that users can see, write one sentence: "This release changes only the build. You do not need to do anything."
- Do not estimate a value that nobody measured. Write "Not measured".

## Status report

| Section | Type | Content |
|---|---|---|
| Summary | D | Status in one sentence: on schedule, at risk, or late, and why |
| Completed | D | List of completed items, with dates |
| Next | D | List of planned items, with owners and dates |
| Risks and issues | D | Table: item, effect, action, owner |
| Not done or not verified | D | List: the planned items that are not done, and the results that nobody verified. Keep this section also when it is empty: write "None." |
| Decisions necessary | D | List: the decision, the options, the date by which it is necessary |

## Pull request description and commit message

A pull request description tells the reviewer what the change does, why, and how the author tested it.

| Section | Type | Content |
|---|---|---|
| Title | - | The change in the imperative, not more than 72 characters: "Retry failed uploads with backoff" |
| Summary | D | What the change does and why, in one to three sentences. A link to the issue. |
| Changes | D | List of the changes that the reviewer must know. Not a list of files. |
| Tests | D | What you tested, how, and the result |
| Not done or not verified | D | What you did not test or did not check. Keep this section also when it is empty. |
| Risk and rollback | D | What can fail after the merge, and how to undo the change (AID-05) |

Rules for a commit message, if the project has no rules of its own (for example Conventional Commits):

- First line: the change in the imperative, not more than 50 characters, no period: "Add retry to the upload client".
- Then an empty line, then the body: what changed and why, not how. Not more than 72 characters in a line.
- One logical change in one commit.
- Put references to issues at the end of the body: "Refs: #123".

## Experiment report

An experiment report gives the result of a test of a hypothesis, a version, or a setting. Readers use it to take the next step or to stop.

| Section | Type | Content |
|---|---|---|
| Title | - | The question and the date: "Effect of the brief script on the cost of a writer, 2026-11-23" |
| Result | D | The answer first, with the measured values, the number of runs, and the spread (AID-04, "Measured values") |
| Question and criterion | D | The question, and the success criterion that you recorded before the runs |
| Method | D | The conditions, the versions, the models, the number of runs, and what you measured and how |
| Results | D | Table: condition, runs, value, spread |
| Cost | D | The tokens, the time, or the money that the experiment used |
| Not done or not verified | D | What the experiment did not test or did not measure. Keep this section also when it is empty. |
| Conditions to continue | D | What must be true before the next run or the next step: "Run again when the long tasks exist." |
| Sources | D | List: runs, logs, and files, with dates |

Do not change the success criterion after the runs. If the result does not meet the criterion, say so in the section "Result".

## Meeting summary

| Section | Type | Content |
|---|---|---|
| Meeting, date, participants | - | Roles or names, as the project prefers |
| Decisions | D | List: each decision in one sentence |
| Actions | D | Table: action, owner, due date |
| Open questions | D | List: the question and the person who will answer it |
| Discussion | D | Only the facts that are necessary to understand the decisions |

Put decisions and actions first. Do not retell the discussion in the order in which it occurred.

## Process proposal

A proposal describes a new or changed process and asks the team for a review or a decision. The author can write "I" and "we".

| Section | Type | Content |
|---|---|---|
| Title | - | The change, as a short statement: "Process for reservations of the test environment" |
| Request to the reader | P | What you want from the reader, and by when (AID-10) |
| Context | D | The problem with the current process, in two or three sentences. Facts, not feelings. |
| Goal | D | What the change improves, and for whom (AID-09) |
| Process | P | Numbered steps. For each step: who does it, and what the result is. |
| Diagram | - | The stages or the statuses of the process (AID-08) |
| Roles | D | Table: role, responsibility |
| Example | D | One item that goes through all the steps |
| Open questions | D | List: the question and the person who will answer it |

`examples.md` has a complete example of a process proposal.

## Investigation report

An investigation report answers one question with evidence: a coverage analysis, a usage analysis, a data audit, a comparison of two systems. Readers use it to take a decision or to ask the next question.

| Section | Type | Content |
|---|---|---|
| Title | - | The subject and the date: "Causes of the slow search requests, 2026-11-09" |
| Status and question | D | The status of the document (draft, final) and its readers. The question in one sentence. |
| Confidence labels | D | The labels that the document uses, for example Confirmed, Inferred, Unknown, with one-line definitions (REF-03) |
| Answer | D | The answer first. Then a key-facts table with the main figures (AID-01). Bold the key value of a row. |
| Terms | D | Table: term or abbreviation, meaning. Put it after the answer, or at the end. Never before the answer. |
| Method and sources | D | What was compared and how. Table: source, unit, date. What the method does not prove. |
| Findings | D | One subsection or one table row for each finding: the figure, its source (REF-01), and its label. Use tables for parallel findings (TBL-01). |
| Differences and inconsistencies | D | Differences between the sources, and inconsistencies inside them (CON-01, CON-02). Do not correct them without a source. |
| Questions or requests | P | Table: request, to whom, why it matters, reference. Write requests ("Decide which team ..."), not rhetorical questions. |
| Limits | D | List: snapshots and dates, and what nobody read, ran, or verified ("Not done or not verified"). Keep this section also when it is empty. |
| Sources | D | List of files, exports, and queries, with dates |

Rules for this type:

- Give a label to each figure and each inference (REF-03).
- Answer each question of the user in the "Answer" section, in the order of the request.
- If the question asks about relations (who did what, who is responsible, who reports to whom), add diagrams of the relations (AID-08). Use a family tree, a star for each main person, or a sequence of events. Put the other relations in a table.
- If the question asks how persons or items changed, give the start and the end of each in a table. Add a timeline or a diagram of statuses for each main change (AID-08, section "Diagrams of change").
- Keep the same number for the same value in all sections and in companion reports (CON-02).
- Put long lists of tables, fields, or names under a table, not in a cell (TBL-01).
- Define the abbreviations in a terms table, or at first use. The terms table does not delay the answer.
- Correct an inconsistency that the document itself proves (CON-01, CON-02). Keep and report an inconsistency that nothing proves.
