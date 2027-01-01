# Fact ledger and fact check

The fact ledger is a list of the facts of the source. For each fact, it records how the document uses the fact. The script `scripts/check_facts.py` compares the sources, the document, and the ledger. It reports values and statements that are not in the sources, and facts of the sources that are not in the document.

The ledger is mandatory in each Write and Rewrite task that is not small (workflow step 6): the sources have more than 20 values or more than 1000 words. This rule applies to a new document from notes, from a request, or from research results, and to a rewrite. For a small task, make no ledger. `scripts/check.py --source` then reports each value and each statement of the source that is not in the document. Examine each of these findings.

Before you write, make the ledger. `scripts/make_ledger.py` makes a draft: one record with the status `used` for each source line that has values (numbers, dates, versions, identifiers, names, code). A narrative source gives many facts without values, for example "Silco gave the names to Marcus." For such a source, add `--all-lines`: the script then makes a record also for each text line without values. If the draft has much fewer records than the source has facts, the script tells you to use this option. Then, before you write:

1. Read each record. Decide the status: `used` or `omitted`. Give the reason for each `omitted` record.
2. Mark `used` each fact that answers a question of the user or meets a requirement (workflow step 2). In the field `answers`, you can write the question or the requirement.
3. If the source gives a label to a fact (for example Stated or Inferred), copy it to the field `label`. The document must keep this label (REF-03).
4. Keep the words of certainty and the conditions of the source in the field `text`: "probably", "about", "planned", "if the cache is empty". The section "Certainty of a fact" gives the rules.

While you write, add a `calculated` record for each value that you calculate. If you decide to leave out a `used` fact, change its status to `omitted`. Give the reason in the same record.

```
python <skill-directory>/scripts/make_ledger.py --source notes.md --output <scratch-directory>/ledger.json
```

Why before: a ledger that you make after the writing only lists what you kept. A ledger that you make from the source shows what you lost. For the same reason, do not set the statuses after the writing from the facts that the document cites.

Keep the ledger in the scratch directory of the session. Do not put it in the repository or in the document.

## Large sources

A source can have more facts than the document needs, for example a research file with 200 facts for an answer to two questions. Then:

- Copy to the scratch directory the sections of the source that the requirements need. Make the ledger from this copy.
- In your reply, list the sections that you did not use, and the reason.
- Read all facts of the selected sections. A writer often loses a fact in the middle of a long section. A ledger record for the fact makes you decide on it.

## Certainty of a fact

A fact has a value and a certainty. "The cache probably caused the outage" and "The cache caused the outage" have the same values, but they are different facts. The anti-slop rules remove hedges and intensifiers without a value (SLP-04, SLP-05, GRM-08). They do not remove the certainty of the source.

- Give each fact the certainty of its source. Write the certainty once, as a fact: "The cause is not confirmed. The most likely cause is the cache." If the document uses confidence labels, use the label (REF-03).
- Keep the conditions of the source: "in the test environment", "for files larger than 2 GB", "if the cache is empty".
- Do not make a fact stronger in a summary. The key facts, the title, and the first paragraph give the same certainty as the body.
- Do not make a fact weaker. Do not add "probably" to a fact that the source states without doubt.
- A status word ("ready", "passed", "fixed", "done") gives its source and its date: "The tests passed on 2026-11-20 (CI run 4512)." If the source gives no result, write what was done: "The tests ran on 2026-11-20."
- An estimate stays an estimate: "about 45 minutes", not "45 minutes".

Example. The source says: "In the test environment, the cache probably caused the outage."

<!-- ctw-ignore-start -->
- Not: "The cache caused the outage." The certainty is lost.
- Not: "The cache may have caused the outage." "May" does not tell the reader how certain the source is (GRM-08).
- Not: "The cache probably caused the outage." The condition "in the test environment" is lost.
- Not: "The root cause is confirmed: the cache." The key facts are stronger than the source.
<!-- ctw-ignore-end -->

Write: "In the test environment, the most likely cause of the outage is the cache. The cause is not confirmed."

`scripts/check_facts.py` compares values and words. It does not find a change of certainty. Check by hand each record whose text has a word of certainty or a condition.

## Sources with causal links

A research file can have a table of causal links. Each row has a link ID (D01), the earlier event, and the later event, with event IDs (E01). If the user asks for causes, for dependencies, or for the events that led to a result, check this graph before you give the statuses. The goal is the event that the question asks about.

```
python <skill-directory>/scripts/check_graph.py --facts facts.md --goal E46
```

The script gives these results:

| Result | Meaning | Action |
|---|---|---|
| Parents of the goal | Events with a link into the goal | Give them the status `used`. |
| Ancestors of the goal | Events with a path to the goal | Decide on each record. A path to the goal is a reason for `used`, not a proof. |
| Break | An event before the goal whose links stop before the goal. The finding lists the events that the break cuts off. | Read the facts of the event. Add a bridge, or tell the user why the chain stops. |
| Path share | The part of all paths to the goal that go through the event | Put the events with a high share first in the document. |
| Core events | The goal, the parents of the goal, and each event with a share of 1.0 | Give them the status `used`. The main text and the main diagram show them. |
| Outcome row | A link to an outcome without an event ID | Check the link by hand. |

A research file often gives only the links that a page states. Then a chain can stop before the goal, but its events lead to the goal in time. Example: the last event of a line of action has no link to the goal, but the goal comes next in time. Then add a bridge with `--bridge E44:E46`, and run the script again. Rules for a bridge:

- Add a bridge only between neighboring events of one line of action, in the order of the source. If the source has a section "Events by line of action", the finding of a break gives the next event of the same line. Make sure that the facts support the bridge.
- Record each bridge in the ledger as a `calculated` record. Give the label `Inferred (sequence)` and the basis, for example "sequence: E44, then E46, line 3.3".
- In the document, a bridge is an inference of the document, not of the source (REF-03). Give it the label "Inferred (sequence)". In the legend or in the terms table, say that the source gives the two events in this order, but no link between them. In a diagram, draw it as a dashed line.
- If the script reports a bridge as redundant, remove it.

Do not use the path share as a limit. A bridge changes the shares of all events before it. Use the share to put the events in order. Do not omit a fact only because its share is low. The requirements of workflow step 2 decide.

The script also checks the dependency diagrams of the document (AID-08):

```
python <skill-directory>/scripts/check_graph.py --facts facts.md --goal E46 --bridge E44:E46 --document answer.md
```

The script checks the flowcharts with the line `%% dependencies`. If no flowchart has this line, it checks all flowcharts, also family trees and other diagrams of relations. It joins the checked flowcharts by box ID.

Use the event ID of the source as the box ID, for example `E46["The Ring is destroyed"]`. The box ID does not show in the diagram. Then the script also reports each arrow without a path in the links of the source. If the boxes have other IDs, give the goal with `--goal-node K34` or `--goal-label "Ring is destroyed"`.

A box comes after the goal if it has a path from the goal. With `--order id`, a box also comes after the goal if its ID has the prefix of the goal ID and a higher number. These are errors:

- No box is the goal.
- No arrow goes into the goal.
- A box has no path to the goal and does not come after the goal.

The script finds event IDs with the pattern `E\d+` and link IDs with the pattern `D\d+`. For other IDs, use `--event-pattern` and `--link-pattern`. With `--order id` (default), an event with a higher number than the goal comes after the goal. If the numbers do not follow the time, add `--order none`.

Limits: the script follows only links with event IDs. It does not read the meaning of a link. A path in the graph does not prove that an event was necessary. Read the facts.

Exit code 0: no errors. Exit code 1: errors. Exit code 2: the command or an input file is not correct.

### Key events

A question about the key events or the causes of an event needs a selection. After the repair of the graph, most events have a path to the goal. A path to the goal alone does not make an event a key event. Select not more than 15 key events, in this order:

1. The goal and the core events of the script
2. The events that the question or the requirements of workflow step 2 name
3. The events with the highest path share. If two events have the same share, select a decision or an action before a state.

The main text and the main diagram show only the key events. Put each other event with a path to the goal in a table "Other events" after the main text. The table gives the event with its date, its effect, and the references. The facts of these events stay `used`. Write the list of the key events in `plan.md`.

Get the arrows of the main diagram:

```
python <skill-directory>/scripts/check_graph.py --facts facts.md --goal E46 --bridge E44:E46 --key E01,E04,E09,E21,E44
```

An arrow A -> B means that B has a path from A and that no other key event lies between them. If the arrow goes through other events, the script names them after "via". Cite the links of these events in the line "Facts:" under the diagram. An arrow with an Inferred link or a bridge is a dashed line.

The script prints a draft of the diagram in Mermaid. Shorten the labels, and give each arrow a label of not more than 4 words. The script reports more than 15 key events, a key event without a path to the goal, and a core event that is not a key event.

## Format

The ledger is a JSON file with the list `facts`. Each record has these fields:

| Field | Required | Content |
|---|---|---|
| `id` | Yes | `F1`, `F2`, and so on |
| `text` | Yes | The fact in one sentence. Use the words of the source. |
| `kind` | Yes | `number`, `name`, `version`, `date`, `owner`, `decision`, or `other` |
| `values` | Yes | The exact tokens of the fact, for example `15 minutes`, `v2.4.1`, `INC-1042`. Use `[]` if the fact has no token. |
| `source` | Yes | File and line, for example `notes.md:4`. `user` for a fact from the chat. `general` for general technical knowledge. |
| `status` | Yes | `used`, `omitted`, or `calculated` |
| `reason` | With `omitted` | Why the document does not use the fact |
| `basis` | With `calculated` | The facts and the calculation |
| `label` | No | The confidence label of the source, for example `Stated` or `Inferred` |
| `answers` | No | The question or the requirement of the user that the fact answers |

Statuses:

| Status | Meaning | Effect in the check |
|---|---|---|
| `used` | The document uses the fact. | The script reports a value of the record that is not in the document. |
| `omitted` | The document does not use the fact. | The script does not report the values and the words of the record as lost. |
| `calculated` | You calculated the value from other facts. | The script does not report the values of the record as invented. |

A record with the source `user` or `general` adds a fact that is not in the source files. The script does not report its values and words as invented.

Example:

```json
{
  "facts": [
    {"id": "F1", "text": "The restore takes 15 minutes for each 20 GB.", "kind": "number",
     "values": ["15 minutes", "20 GB"], "source": "notes.md:3", "status": "used"},
    {"id": "F2", "text": "The restore of the 60 GB database takes about 45 minutes.", "kind": "number",
     "values": ["45 minutes"], "source": "notes.md:3", "status": "calculated",
     "basis": "60 GB / 20 GB x 15 minutes"},
    {"id": "F3", "text": "The team was very unhappy about the outage.", "kind": "other",
     "values": [], "source": "notes.md:7", "status": "omitted", "reason": "Emotion. No fact for the reader."},
    {"id": "F4", "text": "The option --clean drops the objects before the restore.", "kind": "other",
     "values": ["--clean"], "source": "general", "status": "used"}
  ]
}
```

## Run the check

Give all source texts and the document:

```
python <skill-directory>/scripts/check_facts.py --source notes.md request.md --output docs/restore.md --ledger <scratch-directory>/ledger.json
```

Options: `--format json` for a machine-readable result, `--tokens-only` to skip the comparison of sentences, `--config PATH` for the project settings, `--max-growth PERCENT` for a rewrite (LEN-01). Without `--ledger`, the script compares the sources and the document only.

The script always prints the length of the sources and of the document. With `--max-growth 15`, it reports a document that has more than 15 % more words than the sources. A rewrite gets longer when it turns tables into lists or repeats labels. Reader aids that add facts (a terms table, a calculated value) can justify more words. Then keep the warning and say why in your reply.

The script does not report these forms as new or lost facts:

- References to sections of the document: "Section 4.2", "Sections 1, 4.4, and 6", "§3", and numbers of numbered headings
- Short forms in code and their long forms: `APP-2…7` and `APP-2` to `APP-7`, `stock.Part/SubPart` and `stock.Part`, `stock.SubPart`
- Date ranges: "2026-03-10/12" also gives 2026-03-12

Exit code 0: no errors. Exit code 1: errors in the ledger. Exit code 2: the command or an input file is not correct.

## Findings

The script finds these tokens: numbers with units, currency values, dates, times, versions, identifiers, names with two or more capital letters, URLs, and code. It finds the identifiers with `identifier_pattern` of `.controlled-writing.json`, or with a default pattern such as `INC-1042`.

| Check | Meaning | Action |
|---|---|---|
| `invented` | A token of the document is not in the sources. | If you calculated it, add a `calculated` record. If it is general knowledge, add a `general` record. Else, remove it or ask the user. |
| `lost` | A token of the sources is not in the document. | Use the fact, or add an `omitted` record with the reason. |
| `unsupported` | Most content words of a sentence are not in one place of the sources. | Make sure that the statement follows from the sources. Else, remove it, or record it as `general` or `calculated`. |
| `lost-statement` | Most content words of a source sentence are not in the document. | Use the fact, or add an `omitted` record with the reason. |
| `ledger` | A record is not complete, or a used value is not in the document. | Correct the record or the document. |

A condition and its action are one fact: "If the check fails, do not start the API." The script needs more support in the sources for a sentence that starts with "if", "when", or "unless". An invented failure action is a common error.

When the source has a relative date such as "yesterday", the script adds it to the finding for each date that is not in the sources. Make sure that you calculated the date correctly.

## Limits

The script compares values and words. It does not understand meaning. Thus:

- A correct paraphrase can give an `unsupported` or a `lost-statement` finding.
- A wrong relation between correct facts can give no finding. Example: the document names a contributing factor as the root cause.
- A change of certainty gives no finding. Example: "probably caused" in the source becomes "caused" in the document.
- A table cell or a heading can give a finding because it has few words of the source.

All findings except ledger errors are warnings. Examine each warning. Do not remove a correct fact only to remove a warning. Record the fact in the ledger.
