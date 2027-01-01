# Anti-slop

Categories SLP-01 to SLP-20. The summary is in SKILL.md. Word lists: `slop-lexicon.md` (search it, do not read it in full).

"Slop" is text that looks like writing but gives the reader no fact. It has these forms:

- Hype and emotion
- Filler and rhetoric
- Narrative framing
- Decorative formatting

Language models produce these patterns often. Human writers produce them too. Remove them from all text.

These are style rules, not an AI detector. No single pattern proves that a text is AI-generated. Never state that a text is AI-written.

Each category below has a test, a fix, and examples. "Not" is the incorrect text. "Write" is the correct text.

## Target tone

The text has these qualities:

- It gives facts, instructions, and decisions. It does not give the feelings or opinions of the writer.
- The reader is "you". The organization is "we" when it does the action. In reference documentation, the writer is never "I". In a proposal or a message that a person signs, the author can write "I".
- It has no humor, no drama, no enthusiasm, no apologies, and no praise.
- It does not try to sell. To compare options, it compares facts.

## Slop removal method

Do these steps for each sentence that contains slop:

1. Find the fact: an action, a condition, a value, or a decision.
2. Remove the words that carry no fact: hype, emotion, intensifiers, filler phrases.
3. Replace a judgment ("fast", "secure", "easy") with the measurement or the observable behavior that supports it.
4. If no fact or measurement is available, delete the sentence. Do not invent numbers, sources, examples, or names.
5. If a paragraph has no fact after these steps, delete the paragraph.
6. Examine the result with the sentence and paragraph rules.

Do not over-correct. These items are correct:

- A list of three different facts
- A question in an FAQ heading
- A word in its literal or technical meaning: "API key", "robust regression", "critical section", "test harness", a button with the label **Unlock**
- A word of certainty or a condition that the source gives: "probably", "about", "if the cache is empty". It is a fact (`references/fact-ledger.md`, section "Certainty of a fact").

## Do not hide slop from the check

The linter and the review checklist find slop. A text can pass the check and still contain slop. Do not do these things:

- Do not replace a slop word with a synonym that also gives no fact: "robust" with "solid", "leverage" with "harness". Give the fact, or delete the word.
- Do not put a word in quotation marks, in bold, or in code to hide it. The linter does not check quoted text, bold text, or code.
- Do not divide a sentence only to meet a limit if the parts lose the condition or the relation. "If the check fails, stop the deployment" must not become two sentences without the "if". Change the construction.
- Use the `ctw-ignore` markers only around examples of incorrect text.
- Do not add the keys `disable` or `exclude` to `.controlled-writing.json`, and do not make a baseline file, unless the user agrees.
- Add a word to `extra_abbreviations` only if it is an abbreviation of the project (workflow step 3). Name each change of `.controlled-writing.json` in your reply.

## Lexical patterns

### SLP-01 Hype and promotional words

Words that praise the subject instead of describing it.

- Test: the word states a property that the reader can measure or verify. If it does not, it is hype.
- Fix: delete the word, or give the measured fact.
- Not: "Our robust, cutting-edge caching layer delivers blazing-fast responses." Write: "The caching layer returns cached responses in less than 5 ms."

### SLP-02 LLM-marker vocabulary

Formal or figurative words that language models use much more often than people. Examples: "delve", "leverage", "tapestry", "pivotal", "underscore", "foster".

- Test: a short, literal word can replace the word with no loss of meaning.
- Fix: use the plain, literal word, or delete the word.
- Not: "We leverage Redis to bolster performance." Write: "We use Redis to cache query results."

### SLP-03 Evaluative and emotional words

Words that express feelings, or that judge how difficult something is for the reader. Examples: "unfortunately", "excited", "easy", "simply", "just", "obviously".

- Test: the word reports a feeling or a judgment that the reader did not ask for.
- Fix: delete the word and state the fact.
- Not: "We are excited to announce version 3.0!" Write: "Version 3.0 is available."
- Not: "Simply run the script." Write: "Run the script."

### SLP-04 Intensifiers and filler adverbs

Words that make a statement stronger or softer without a value. Examples: "very", "really", "significantly", "essentially".

- Test: delete the word. If the meaning stays the same, the word was filler.
- Fix: delete the word, or give a number.
- Not: "The new index significantly speeds up queries." Write: "The new index decreases the query time from 2 s to 300 ms."
- If you do not have the values, delete the sentence.

### SLP-05 Hedging, vague quantities, and vague connections

Text that avoids a clear statement. It has these forms:

- Stacked modal verbs: "may potentially"
- Seeming: "it seems", "appears to"
- Quantities without numbers: "various", "numerous"
- Vague relations: "associated with"
- Guesses that fill a gap in the information

Fix: give the condition, the number, or the exact relation. If a fact is not known, say so once. Do not guess.

A hedge that the source gives is not slop. "The cause is probably the cache" tells the reader that the cause is not confirmed. Keep this certainty. Write it once: "The cause is not confirmed. The most likely cause is the cache."

- Not: "This may potentially cause issues in certain environments." Write: "On Windows, this setting stops the file watcher."
- Not: "Various configuration options are available." Write: "The tool has 12 configuration options."

### SLP-06 Stock phrases

Fixed phrases that fill space, and phrases that avoid the simple verbs "is" and "has".

- Fix: delete the phrase, or use the short form. "in order to" becomes "to". "serves as" becomes "is". "boasts" becomes "has".
- Not: "It is important to note that the API is rate-limited." Write: "The API accepts 100 requests per minute for each key."

## Sentence patterns

### SLP-07 Rhetorical and self-answered questions

A question that the text asks and then answers itself. Questions that the reader must answer (in a form, a checklist, or a request) are correct.

- Fix: write the answer as a statement.
- Not: "Why does this matter? Because stale caches return old data." Write: "Stale caches return old data."

### SLP-08 Contrast framing

A sentence that rejects a claim that nobody made, to make the real claim sound bigger. Examples: "not just X, but Y", "not only ... but also", "this is not about X".

- Test: somebody claimed X. If nobody did, the contrast is a device.
- Fix: state Y only. If readers can confuse two options, name the difference as a fact.
- Not: "This is not just a logging library. It is a complete observability platform." Write: "The library collects logs, metrics, and traces."

### SLP-09 Rule of three and synonym pairs

Groups of three adjectives added for rhythm, and pairs of synonyms.

- Test: each item gives a separate fact that the reader can verify.
- Fix: keep the measurable item and give its value.
- Not: "The API is fast, flexible, and reliable." Write: "The API returns 99% of responses in less than 100 ms."
- Not: "Review and examine the logs." Write: "Examine the logs."

### SLP-10 Participle tails and significance claims

A clause at the end of a sentence that says why the fact is important (", ensuring ...", ", highlighting ..."). Also a sentence that only says that something "underscores" or "shaped" something.

- Fix: write the consequence as a separate sentence with its actor and its fact, or delete it.
- Not: "The service caches tokens, ensuring fast and secure authentication." Write: "The service caches tokens. As a result, it does not request a new token for each call."
- Not: "This change underscores our commitment to reliability." Write: "This change adds automatic retries for failed uploads." If the change is already described, delete the sentence.

### SLP-11 Emphatic and dramatic punctuation

Exclamation marks, em dashes for drama, ellipses for suspense, and uppercase words for emphasis.

- Fix: use periods. Use a colon or parentheses for an explanation. Use a risk notice for a risk.
- Not: "Done! Your cluster is ready!" Write: "The cluster is ready."

### SLP-12 Human qualities for software and data

Text that gives feelings, wishes, or intelligence to software or data.

- Fix: use the technical verb: accepts, requires, returns, detects, shows.
- Not: "The function wants a list of IDs." Write: "The function accepts a list of IDs."
- Not: "Git is smart enough to detect renamed files." Write: "Git detects renamed files."

## Document patterns

### SLP-13 Narrative frame

A story instead of facts. It has these forms:

- Scene-setting openings and imagined situations
- Suspense and personal experience
- History that the reader does not need

Test: the first sentence states the purpose, the subject, or the main result.

Fix: start with the purpose or the main fact. Put a chronology in a timeline list or table.

- Not: "Imagine it is Friday evening and your production database goes down." Write: "This runbook tells you how to restore the production database from a backup."
- Not: "At first everything looked normal. But then something strange happened." Write a timeline row: "14:02 UTC: The error rate increased to 12%."

### SLP-14 Meta-commentary and signposting

Sentences about the text instead of about the subject. Examples: "In this guide, we will explore", "Let's dive in", "As mentioned above".

- Fix: delete the sentence. Headings do the navigation. A cross-reference that names and links its target is correct: "For the options, see Configuration."
- Not: "In this guide, we will explore how to configure logging. Let's dive in!" Write: "To configure logging, edit `logging.yaml`."

### SLP-15 Empty conclusions

A closing paragraph that repeats the content, praises it, or wishes the reader success. Also a "challenges and outlook" ending without specific items.

- Test: the last paragraph gives a new fact, a decision, or a next step.
- Fix: delete the paragraph. A long document can have a summary at the start.
- Not: "In conclusion, by following these steps you can easily set up a robust pipeline." Write: nothing. Delete the paragraph.
- Not: "Overall, the migration was a success." Write, at the start of the report: "All 42 services now use the new database."

### SLP-16 Assistant phrases, placeholders, and working notes

Text that speaks to the requester ("Sure! Here is", "I hope this helps"). Also disclaimers about the model, unfilled placeholders ("[insert date]"), and notes to the writer ("add if available").

- Fix: delete the text. Give only the document.
- For a missing fact, ask the user. If the user is not available, use the project marker for open items.
- The marker `TODO:` for an open item is not a placeholder. Use it as SKILL.md describes.

### SLP-17 Unsupported claims and vague attribution

Statements of effect, popularity, or authority without a value or a source. Examples: "studies show", "experts agree", "widely used".

- Fix: give the value and a reference (REF-01), or delete the claim. Never invent a number, a study, or a quotation.
- Not: "The library is widely used." Write: "The library has 2 million weekly downloads on npm (May 2026).[^1]"
- If you do not have the data, delete the sentence.

### SLP-18 Padding and redundancy

Repeated facts, explanations of what the reader already knows, and redundant pairs. Examples: "end result", "future plans", "as the name suggests".

- Test: delete the text. If the reader loses nothing, delete it.
- Fix: keep the first clear statement of each fact.
- Not: "The `timeout` parameter, as the name suggests, sets the timeout." Write: "`timeout` sets the maximum time in seconds that the client waits for a response."

## Formatting patterns

### SLP-19 Decorative formatting

Formatting has one function: navigation. Headings give structure. Lists contain items of the same type. Tables compare items. Obey these rules:

- Do not use emoji or decorative symbols.
- Use bold inside a sentence only for UI labels (PRO-06) and for the signal word of a risk notice. Never use bold for emphasis. A bold label at the start of a paragraph (for example, "**Status:**") is permitted.
- In a key-facts table (AID-01), you can bold the key value of a row: the total, the answer, or the status. Bold not more than one value in each row. The reader then finds the answer when they scan the table. The linter reports a table row with two or more bold values.
- Write headings in sentence case, unless the project uses a different style.
- Use straight quotation marks, not curly ones. Curly quotation marks break commands that the reader copies.
- Not: "Run the script **before** you **deploy**." Write: "Before you deploy the service, run the script."

### SLP-20 List and heading inflation

Lists and headings that break an explanation into fragments, or that look like a slide. Obey these rules:

- Do not start bullets with a bold label and a colon, unless the items are definitions.
- Do not divide an explanation or an argument into bullets. Use a paragraph.
- Do not make a list with one item.
- Do not use question headings outside an FAQ. "What is a webhook?" becomes "Webhooks".
- Do not use slogan titles. "Mastering Kubernetes Deployments: A Comprehensive Guide" becomes "Deploy an application to Kubernetes".
- Do not end a heading with a colon. Use one level-1 heading. Do not skip heading levels.
- Write headings that name the content exactly. "Changes" and "Corrections" are vague. "Changed behavior" and "Fixed problems" are exact.
