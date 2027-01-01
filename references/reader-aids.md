# Reader aids

Rules AID-01 to AID-10. The summary is in SKILL.md.

The other rules of the skill tell you what to remove. These rules tell you what to add. A reader aid is any element that helps the reader find a fact, check a value, or do a task faster. Reader aids are facts, not padding. When the sources support them, add them.

## AID-01 Start with the key facts

Put the facts that most readers need at the top of the document: a summary of two or three sentences, or a small table. In the table, you can bold the key value of each row (not more than one value in each row). Bold helps the reader who scans the page to find the answer. Nothing comes before the key facts except the title and a short status: put a terms table, a table of contents, or a revision history after them.

| Document | Key facts at the top |
|---|---|
| Incident report | Date, duration, effect on users, status |
| Status report | Status (on schedule, at risk, late) and the reason |
| Release notes | The most important changes and the upgrade steps |
| Proposal | What changes, for whom, and what you want from the reader |
| Runbook | When to use it, how long it takes, what the reader loses |

## AID-02 Put options and settings in a table

When a tool, a command, a file, or an API has options, put them in a table. If the sources give the values, use these columns:

| Option | Meaning | Default | Example |
|---|---|---|---|
| `--max-size` | Rotate a file when it is larger than this size | `100MB` | `--max-size 50MB` |
| `--dry-run` | Show the actions, but change no files | Off | `--dry-run` |

## AID-03 Give working examples

- For each main task, give one complete example: the command in a code block, then the result.
- For an option, give one example value.
- For a format (a file, a message, a request), give one complete example.

An example must work if the reader copies it. Use the values of the sources. If the sources give no value, use a value that readers recognize as an example, for example `example.org` or `my-service`.

## AID-04 Calculate useful values

If the sources give the facts for a value that the reader needs, calculate the value. Show the basis of the calculation.

- Retry schedule: "Waits before each retry: 200 ms, 400 ms, 800 ms, 1.6 s, 3.2 s (200 ms, doubled after each retry)."
- Duration: "The restore takes approximately 45 minutes (15 minutes for each 20 GB, 60 GB)."
- Incident times: "Time to detect: 14 minutes (09:10 to 09:24 UTC)."
- Change: "3 times faster (42 s before, 14 s after)."

A calculated value is not an invented fact. Check each calculation.

### Measured values

A measured value is a fact only with its method. For each measured value, give:

- the method: what was measured, and how
- the number of runs or the size of the sample. For one measurement, write "one run".
- the spread, if there is more than one run: "12.1 to 14.0 s in 5 runs"

Write a share as a count and a percentage: "41 of 50 runs (82 %)". If a difference is smaller than the spread, write "No measurable change", not "slightly faster". If the source does not give the method, write "Method: Not known". If nobody measured a value, write "Not measured". Do not estimate it.

## AID-05 Tell the reader how to undo a change

For a procedure that changes a system or data, add a section "Rollback" or "Undo". Give the steps that return the system to the state before the procedure. Use the facts of the sources. Add general technical steps that are true in all setups, for example "Keep the old key until the new key works." Before a step overwrites a value (a key, a setting, a file), tell the reader to save the old value. The rollback needs it.

If an action cannot be undone, say so in a risk notice before the step (SAF-01).

## AID-06 List the known problems and their solutions

When the sources name failures, error messages, or checks that can fail, add a table "Troubleshooting". A person or an agent must be able to act on each row without the other text:

| Message or code | Cause | Action | Safe to repeat | State after the failure |
|---|---|---|---|---|
| `could not obtain lock on relation "orders"` | The API is running. | Run `sudo systemctl stop orders-api`. Then start the restore again. | Yes | Nothing restored |

Fill the columns in this way:

- Message or code: the exact text of the message, or the exit code, in code format. Not a description of the symptom. If the system gives no message, describe the symptom that the reader sees.
- Action: the exact command or the exact UI action.
- Safe to repeat: "Yes", "No", or "Not known". If the answer is "No", add a risk notice before the action (SAF-01).
- State after the failure: what the failed step left. "Nothing changed", "Partial: <what remains>", or "Not known".
- If the project gives each problem a permanent code (for example `ERR-42`), put the code in the first column, with a link to its page.

Add a row only if you know the cause and the action. Do not add rows with open items.

## AID-07 Compare options in a table

When a document compares options or explains a decision, put the comparison in a table. Use one row for each requirement and one column for each option. Put the reasons for the decision and the costs of the decision in the text after the table.

## AID-08 Add a simple diagram

A diagram helps when the text describes one of these structures:

- A process or a workflow with four or more stages
- The statuses of an item and the transitions between them
- A decision with conditions
- Components and the connections between them
- Relations between people, teams, or items: family, reporting lines, who did what to whom
- Changes of people, relations, or items over time: the start, the steps, and the end

Rules for all diagrams:

- Give each diagram one message. Leave out each element that the message does not need.
- Show what goes from one box to the next, not only the names of the boxes: "report", "errors".
- Draw one main path. A way back is a side path with its own label.
- Give each color one meaning. Show this meaning also with a text or a shape.
- Look at the drawn diagram before you give the document. If you cannot, say so in your reply.
- In Markdown documents, use Mermaid, or `scripts/draw_flow.py` for a process in which something changes. If the project uses a different tool, use that tool. GitHub, GitLab, and other documentation tools show Mermaid diagrams.
- Use not more than 15 boxes in a diagram. The reader sees a larger diagram scaled down.
- Draw a chain of more than 4 boxes from top to bottom (`flowchart TD`). From left to right, a chain of 5 boxes is wider than the page, and the reader sees small text. A star from left to right is not a chain.
- Use not more than 1.2 links for each box. A diagram with fewer than 8 links can have more. With more links, the lines cross, and the labels lie on other lines.
- Use not more than 4 words in an edge label. Put the details in the text or in a table under the diagram.
- Do not put references (fact IDs, source IDs) in a diagram. Give each relation with its reference in the text before the diagram, or in a line "Facts:" under the diagram.
- Put a label with parentheses, a colon, or a quotation mark in quotation marks: `A["Start (step 1)"]`. The linter checks the syntax of each Mermaid block, the number of boxes and links, the length of the edge labels, and the references.
- Use the same names in the diagram and in the text (VOC-03). Write the labels in sentence case.
- Put one sentence before the diagram that says what it shows.
- The text must be complete without the diagram. Some readers and translation tools cannot use diagrams.
- Before you draw, list the items and the relations that the text uses (workflow step 7). Give each item its own box. Do not delete or merge items only to meet a limit: an edge to a merged box points at two items.

### Diagrams of a process

A chain of boxes with only the names of the steps repeats the list of the steps. If something changes from step to step, follow one example, and show the result of each step. `scripts/draw_flow.py` draws this diagram: the steps at the left, and the result of each step in a card at the right. For the order alone, for statuses, or for a decision, use Mermaid (`flowchart TD`).

1. Take the example from the sources. If you can run the commands of the process, use their real output. If you invent the example, say so in the text.
2. Write the content in a JSON file. The option `--help` gives the format and an example.
3. Draw the diagram in the folder of the document:

   ```
   python <skill-directory>/scripts/draw_flow.py diagrams/import.json --output diagrams/import
   ```

4. Look at the two SVG files (light and dark).
5. Copy the printed `<picture>` element to the document.
6. Give the steps in a table or a list under the diagram.

Rules for the content:

- Mark the values that the reader follows with `[[value]]` in each card in which they occur. Use not more than 4 values.
- If the process finds errors, show one error and its correction. Mark the error with `[!error!]`.
- Show a way back with `loop`: the action, and the limit in the note ("Correct", "up to 3 rounds").
- Use not more than 6 lines in a card and not more than 8 steps. Divide a longer process into two diagrams.
- Keep the JSON file next to the SVG files, for the next change.

### Diagrams of relations

One diagram answers one question of the reader and shows one kind of relation. Select the type of the diagram from the question:

| The reader wants to know | Diagram | Mermaid |
|---|---|---|
| The family of a person | Family tree. Parents above children. A frame around brothers and sisters. | `flowchart TD` with `subgraph` |
| The relations of one main person | Star. The person in the center, not more than 10 links. | `flowchart LR` |
| The events in their order | Sequence. One column for each person, time from top to bottom. | `sequenceDiagram` |
| The members of each group | Table, or frames with boxes and no links | Table, or `subgraph` |
| The relations between more than 10 people | Table with one row for each relation | Table |

Do not make one diagram of all relations between all people. Such a diagram has more than 1.2 links for each box, and Mermaid draws the links across each other. Make one star for each main person. Put the other relations in a table.

Rules for a diagram of relations:

- Write each edge label so that it reads as a sentence along the arrow: `Silco -->|killed| Vander` reads "Silco killed Vander". Do not write a label that reads against the arrow, for example "persuaded by" or "replaced by". Turn the arrow.
- Write the label as a verb phrase. Not: `Jinx -->|bomb killed| Mylo`. Write: `Jinx -->|killed with a bomb| Mylo`.
- Give one link to each pair of persons. If a pair has two relations, show the relation that the question of the diagram needs. Give the other relation in the text or in another diagram.
- Show a mutual relation (sisters, partners) with an arrow at both ends: `Vi <-->|sisters| Jinx`. Some Mermaid versions draw a line without arrows (`---`) with an arrow.
- Show the members of a group with a frame (`subgraph`), not with links. A link to the frame goes to all members: `Vander -->|raised| Children`.
- In a family tree, a frame shows brothers and sisters. Do not add a link between the members of the frame.
- In a star, each link touches the person in the center. Do not link two outer persons. Do not put the center in a frame: Mermaid then draws the links across the frame. Give the members of a group in the text or in a table.
- In a sequence, use not more than 6 participants. Each participant is a column of about 200 px. For more participants, divide the events into two diagrams. Each message reads as a sentence along the arrow: `Marcus->>Ekko: shot` reads "Marcus shot Ekko".
- Give each kind of relation a color of line with `linkStyle`. For example, use red for harm, green for family and allies, and amber for money and service. Use not more than three colors.
- Use a dashed line (`-.->`) only for a relation that the source labels as an inference (REF-03). Do not use it for other meanings.
- Give the color of a box from the group of the person with `classDef`, for example one color for each city or team.
- Under the diagram, give a legend in one line: the meaning of each color and of the dashed line. Then give the line "Facts:" with the references.
- Put each relation that the text uses in at least one diagram or in a table.

Example: the relations of one supplier in an investigation report. The supplier is in the center.

```mermaid
flowchart LR
    S(["Supplier A"])
    Buyer["Purchasing team"] -->|pays| S
    Audit["Audit team"] -->|investigates| S
    S -->|supplies| Store["Warehouse 2"]
    S <-->|shares staff with| T["Supplier B"]
    S -.->|owns| U["Transport firm C"]
    linkStyle 0 stroke:#c98a00,stroke-width:2px
    linkStyle 1 stroke:#c0392b,stroke-width:2px
```

Legend: amber line is money, red line is an investigation, dashed line is an inference.
Facts: pays and supplies (contract 12), investigates (audit memo 3), shares staff with (staff list), owns (Inferred: the same address).

Example: the statuses of a software package. The chain has 7 boxes, so it goes from top to bottom.

```mermaid
flowchart TD
    A[Created] --> B[In the queue] --> C[Built] --> D[Tested]
    D --> E[Signed] --> F[Uploaded] --> G[Released]
```

Example: a decision with a condition.

```mermaid
flowchart TD
    A[Alert received] --> B{Do users see errors?}
    B -- Yes --> C[Call the on-call engineer]
    B -- No --> D[Create a ticket]
    D --> E[Examine the ticket on the next workday]
```

If the target cannot show Mermaid, use a numbered list of the stages. Do not use ASCII art.

### Diagrams of change

A diagram of change shows how a person, a relation, or an item changed between two points in time, for example between version 1 and version 2. First put the start and the end of each person or item in a table. Give one row for each person, with the columns "At the start", "At the end", and "Did not change". The table is the answer. A diagram shows the steps of one main change. Select the type of the diagram from the question:

| The reader wants to know | Diagram | Mermaid |
|---|---|---|
| How one person or one relation changed, step by step | Timeline. One period for each episode, date, or version. | `timeline` |
| The statuses of a relation, and the events that changed them | Statuses. The event is the label of the transition. | `stateDiagram-v2` |
| Which persons changed, and which did not, at a glance | Mind map. One branch for each person, with the branches "Changed" and "Same". | `mindmap` |

Rules for a diagram of change:

- Make one timeline or one diagram of statuses for each main change. Do not join the changes of all persons in one chain.
- In a timeline, use not more than 8 periods and not more than 3 events in a period. Write each event in not more than 6 words.
- In a mind map, use not more than 6 persons and not more than 3 leaves on a branch. A mind map has no crossing lines, so it can have more than 15 boxes. Do not use a mind map if the table above it says the same thing in fewer words.
- A timeline and a mind map cannot show a dashed line. If a step is an inference, say so in the line under the diagram: "Inferred: the step of March".
- Under the diagram, give the line "Facts:" with the references.

Example: the changes of the role of one team member in one year.

```mermaid
timeline
    title Role of Dana in 2025
    January : Joins as a developer
    March : Leads the code reviews
    June : Plans the sprints
    October : Leads the team
```

Facts: January and October (staff list), March (review log), June (sprint notes).

### Diagrams of dependencies

A diagram of dependencies shows which event made a later event possible or necessary. The question names a goal, for example "Which events led to the destruction of the Ring?". Rules for a diagram of dependencies:

- Put the goal in the main diagram. At least one arrow goes into the goal.
- The main diagram shows the goal and the key events: not more than 15 boxes. Draw it top-down (`flowchart TD`). Put the other events in a table under the main text (`references/fact-ledger.md`, section "Key events"). `scripts/check_graph.py --key` gives the arrows of the main diagram.
- Give each arrow a label of not more than 4 words that says what the earlier event did: `E21 -->|sent the Ring| E44`.
- Each box has a path to the goal, or comes after the goal. The reader cannot see how a box without a path leads to the goal.
- Add the line `%% dependencies` after the first line of each diagram of dependencies. The check then ignores the other diagrams, for example family trees.
- If you divide the dependencies into more diagrams, give the same box ID to the same event in each diagram. Repeat the box of the event that connects two diagrams. Do not delete an arrow between two diagrams.
- If the source gives event IDs, use them as box IDs: `E46["The Ring is destroyed"]`. The box ID does not show in the diagram.
- Draw a link that you add by inference (a bridge) as a dashed line (REF-03).

Check the diagrams with `scripts/check_graph.py` (`references/fact-ledger.md`, section "Sources with causal links"):

```
python <skill-directory>/scripts/check_graph.py --document answer.md --goal-node E46
```

## AID-09 Give the reason for a rule or a step

When the reader can doubt a rule or a step, give the reason in one sentence. A reader who knows the reason follows the rule more often.

- "Refine each request in the sprint before the work starts. Then the team works with a fresh context."
- "Stop the API before the restore. If the API runs, the restore fails with lock errors."

## AID-10 Say what you want from the reader

In a proposal, a review request, or a message to a team, say what you want from the reader and by when. Put this request at the start or at the end, not in the middle.

- "Please review the process by 27 November and add your comments to the ticket."
- "Decision necessary by 1 December: launch on 15 March, or launch on 1 March without historical data."
