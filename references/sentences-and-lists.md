# Sentences, lists, and punctuation

Rules SEN-01 to SEN-08, LST-01 to LST-06, TBL-01, CON-01 to CON-02, and PUN-01 to PUN-04. The summary is in SKILL.md. This file gives the details, the tests, and the examples.

Format of the examples: "Not" is the incorrect text. "Write" is the correct text.

## Limits

The limits of all rules. Count words with PUN-04. The linter checks the limits of the sentences, the paragraphs, the table cells, the list nesting, the headings, and the diagrams.

| Item | Standard profile | Strict profile |
|---|---|---|
| Sentence in an instruction or a risk notice | 25 words | 20 words |
| Sentence in information text or a note | 30 words | 25 words |
| Paragraph | 6 sentences | 6 sentences |
| Noun stack | 3 words | 3 words |
| New term | 3 words | 3 words |
| Instructions per sentence | 1, except actions done at the same time | 1 |
| List nesting | 1 sub-level | 1 sub-level |
| Table cell | 30 words | 25 words |
| Boxes in a diagram | 15 | 15 |
| Boxes in one row of a flowchart | 4 | 4 |
| Links in a diagram | 1.2 for each box | 1.2 for each box |
| Edge label in a diagram | 4 words | 4 words |
| Participants in a sequence diagram | 6 | 6 |
| Steps in a diagram of `draw_flow.py` | 8 | 8 |
| Lines in a card of `draw_flow.py` | 6 | 6 |
| Length of a rewrite | 115 % of the source words | 115 % of the source words |
| Level-1 headings | 1 | 1 |

References in parentheses, for example "(F044, F091)" or "(S01)", do not count in a table cell. A diagram has no references (AID-08).

## Sentences

### SEN-01 Keep sentences short

| Text type | Standard profile | Strict profile |
|---|---|---|
| Instruction | 25 words | 20 words |
| Risk notice | 25 words | 20 words |
| Information text | 30 words | 25 words |
| Note | 30 words | 25 words |

These are maximums. Most sentences can be shorter. Count words with PUN-04.

To divide a long sentence:

1. Find the facts or the actions in it.
2. Write one sentence for each fact or action.
3. Connect the sentences with a simple connector (SEN-07) or make a list (LST-01).

- Not: "The service reads the configuration file at startup and, if the file is missing or contains invalid values, falls back to the default settings, which are stored in the image." (31 words)
- Write: "The service reads the configuration file at startup. If the file is missing or not valid, the service uses the default settings. The default settings are in the image."

### SEN-02 Write one instruction per sentence

Give one action in each instruction sentence. Two actions in one sentence are permitted only when the reader does them at the same time.

- Permitted: "Hold Shift and click the file."
- Not: "Stop the service, back up the database, and run the migration."
- Write three steps: "1. Stop the service." "2. Back up the database." "3. Run the migration."

### SEN-03 Write one topic per sentence in information text

Each sentence in information text gives one fact about one subject. If a sentence has two subjects or two facts that are not directly related, divide it.

### SEN-04 Write complete sentences

Keep the subject, the verb, and the articles. Do not write note-style fragments in prose.

- Not: "Not supported on Windows." Write: "The tool does not support Windows."
- Exceptions: headings, table cells, UI labels, and list items that complete a lead-in.

### SEN-05 Do not use contractions

In documentation, write all words in full: "do not", "it is", "cannot". Contractions are difficult for non-native readers and for translation. In a message to colleagues, contractions are acceptable. The linter reports contractions as warnings, and as errors in the strict profile.

### SEN-06 Be concrete

Each sentence gives a concrete action, condition, fact, or value. If a statement is abstract, replace it with a measurable fact or remove it. Do not state an effect without a value or a source.

- **Test.** The reader can verify the statement or act on it. The text says who, what, when, and how many, where these facts are known.
- Not: "The new version significantly improves performance." Write: "In the new version, the median response time decreased from 400 ms to 120 ms."
- Not: "Different settings affect the build time." Write: "When you enable parallel builds, the build time decreases."
- If you do not have the value, delete the claim. Do not invent a value.

### SEN-07 Connect sentences with simple words

Use these connectors: "and", "but", "or", "so", "then", "as a result", "because", "if", "when", "at the same time", "for example".

Do not use the decorative connectors "moreover", "furthermore", "additionally", "notably", and "importantly". Usually you can delete them. In the strict profile, also avoid "however", "therefore", "consequently", "hence", and "nevertheless". Use "but" and "as a result" instead.

### SEN-08 Use the same wording for the same content

When the same type of content occurs again, use the same sentence pattern and the same words. The reader then recognizes the pattern and reads faster.

- Not: Step 2 "Restart the API service." and step 5 "Do a restart of the worker."
- Write: Step 2 "Restart the API service." and step 5 "Restart the worker service."

## Lists

### LST-01 Use a list for series and steps

Use a vertical list for a series of three or more items, or for more than one step. For two items, a sentence is usually enough. Use a list for two items only for steps, or when the skeleton of the document type has a list.

- Not: "The archive contains the binary, the configuration file, the license, and a checksum."
- Write: "The archive contains these files:" followed by a list of four items.

### LST-02 Write a lead-in that the items complete

Put a lead-in before the list. Make the lead-in a complete sentence and end it with a colon. A list directly under a heading needs no lead-in if the heading names the items (for example, "Prerequisites"). Each item must connect correctly to the lead-in. Do not write a lead-in that is a broken sentence that only the items complete. Such lists are difficult to translate.

- Not: "This command lets you:" followed by "Export data" and "Delete old logs".
- Write: "This command has these functions:" followed by "Export of data" and "Deletion of old logs".

### LST-03 Make list items parallel

- All items in one list have the same grammatical form: all noun phrases, all commands, or all full sentences.
- Start each item with an uppercase letter.
- End an item with a period only if it is a full sentence.
- Do not end an item with a comma, a semicolon, "and", or "or".
- The project style guide has priority for list punctuation.

### LST-04 Use numbers only for sequences

When the order is important (steps, ranked items), use a numbered list. Use a bulleted list for all other lists.

### LST-05 Limit list nesting to one sub-level

Use not more than one sub-level. If you need more levels, divide the list or use a table.

### LST-06 Repeat "Do not" in a list of prohibitions

In a list of prohibitions, start each item with "Do not". Do not put "do not" only in the lead-in.

- Not: "Do not:" followed by "Run the script as root" and "Edit the lock file".
- Write: "Obey these rules when you run the script:" followed by "Do not use the root account." and "Do not edit the lock file."

## Tables

### TBL-01 Keep table cells short

A table cell holds a value or a short phrase: not more than 30 words, 25 in the strict profile. Count words with PUN-04. References in parentheses, for example "(F044, F091)" or "(S01; C16)", do not count: they help the reader check the cell, and the reader does not read them as text. The linter reports longer cells.

- A cell is not a paragraph. A cell does not need a full sentence (SEN-04).
- If a cell needs a long list, put the list under the table, or divide the row into more rows.
- If a cell needs an explanation, put the explanation in a footnote or in the text after the table.
- Prefer a table to a list when three or more items have the same attributes. In a rewrite, a table is usually shorter than the list of sentences that it replaces.

Not: a cell "Supported for upload and download. The 4 archive functions belong to the backup service and have no owner. The 7 search functions (filter, sort, preview, export, history, tags, saved queries) belong to the index service and are Partial." (38 words)

Write: three rows, one for each group of functions, with the status "Supported", "No owner", and "Partial" in the status column.

## Consistency

### CON-01 Make each count match its items

When a sentence says how many items follow ("five clusters", "for three rows", "ten tickets"), the list or the table after it has that number of items. Check the count again after each change to the list or the table.

- Count the items yourself. Do not copy a count from the source without a check.
- If the source has a count that does not match, and you can see the items, write the correct count. Report the correction to the user.
- Do not replace a wrong count with a vague word. Not: "The limits are different for some rows." Write: "The limits are different for the five rows of the table."
- `scripts/check_consistency.py` reports a lead-in with a count that does not match the next list or table. Run it on the source and on your document.

### CON-02 Give each value the same number everywhere

The same value has the same number in all places of a document and of its related documents. For example, if one document says "12 volumes" and the related document says "13 volumes" for the same archive, one number is wrong or the dates differ.

- If the numbers come from different dates or sources, say so: "12 volumes on 2026-03-02, 13 volumes on 2026-05-18".
- If the document itself proves the correct number, correct the wrong place. Proof is the visible items of a list or a table, a revision note, or a definition in the same document. Example: a revision note says that the test ran for 14 days, but the limits section still says "7-day test". Correct the limits section.
- If nothing proves the correct number, keep both numbers and report the difference to the user.
- `scripts/check_consistency.py` compares labels with numbers between files. With `--same-file`, it also compares inside one file. That check has more false findings.

## Punctuation and word count

### PUN-01 Do not use semicolons

Write two sentences, or make a list. A semicolon lets a sentence become too long. Also, readers often use it incorrectly.

### PUN-02 Hyphenate compound modifiers

Use a hyphen between words that together describe the next noun: "read-only file", "high-availability cluster", "two-factor authentication", "out-of-memory error". Do not use a hyphen after an adverb that ends in "-ly": "fully qualified domain name".

### PUN-03 Use parentheses for few purposes

Use parentheses only for:

- An abbreviation after its full term: "time to live (TTL)"
- A reference: "(see Configuration)"
- An identifier: "the disk (sdb)"
- A short explanation of a word or a value: "the timeout (in seconds)"
- An alternative: "the left (right) panel"

Do not put full sentences or important information in parentheses. Do not write "(s)" for plurals. Write "one or more files".

### PUN-04 Count words with these conventions

For sentence length:

- Count each group of characters between spaces as one word.
- Count each of these as one word:
  - A number, or a number with its unit: "10 ms"
  - An abbreviation, an identifier, or a version: "ERR-42", "v2.3.1"
  - Inline code, a URL, a file path
  - A quoted UI label or message
  - The title of a document or a section
  - A proper name of a product, an organization, or a person
  - A hyphenated group
- Text in parentheses counts as one word in its sentence. Count it again as a separate sentence.
- In a list, the colon ends the lead-in sentence. Each list item is a separate sentence.
- Do not count step numbers and list markers.

Example: "Make sure that `max_connections` in `postgresql.conf` is more than 100 (the default is 100)." This sentence has 11 words: 10 words and the text in parentheses.
