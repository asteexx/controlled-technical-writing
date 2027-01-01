# Words and terms

Rules VOC-01 to VOC-15. The summary is in SKILL.md. This file gives the details, the tests, and the examples. Word lists: `word-replacements.md` (search it, do not read it in full).

Format of the examples: "Not" is the incorrect text. "Write" is the correct text.

## VOC-01 Use short, common words

If a short, common word has the same meaning as a long or formal word, use the short word.

- **Test.** A reader with basic English knows the word without a dictionary.
- **Examples.** "use", not "utilize". "help", not "facilitate". "start", not "commence" or "initiate". "do", not "perform". "show", not "demonstrate". "get", not "obtain". "make sure", not "ensure".
- **If the replacement does not fit.** Rewrite the sentence and keep the meaning. Example: "The lock ensures that one process writes at a time" becomes "The lock lets only one process write at a time."
- **Linter.** List "Plain words". Some entries are errors, others are warnings.

## VOC-02 Use each word with one meaning

In one document, use each word with one meaning. Do not use a word in an abstract meaning if it also has a physical or literal meaning that can fit the context.

- Not: "CPU usage above 80%". Write: "CPU usage of more than 80%". ("Above" is a position.)
- Not: "See if the service restarts." Write: "Make sure that the service restarts." ("See" is with the eyes, or a cross-reference.)
- Not: "The error rate goes down." Write: "The error rate decreases."
- Not: "Since the cache is old, clear it." Write: "Because the cache is old, clear it." ("Since" is for time.)
- Not: "Once the job finishes, ..." Write: "After the job finishes, ..." ("Once" means one time.)
- **Linter.** List "Words with one permitted meaning".

## VOC-03 Use one term for one thing

Select one term for each item, concept, and action. Use that term every time. Do not replace it with a synonym to avoid repetition. This rule also applies to the key phrases that connect sentences.

- Not: "the worker" in one paragraph, "the job runner" in the next, "the executor" in a third, for the same component.
- Write: "the worker" in all places.
- **Test.** Make a list of all names for each item in the document. Each item has one name.
- **Why.** A reader who sees a new word expects a new item. A translator or a translation engine also gives each word its own translation.
- **Linter.** Only if `.controlled-writing.json` lists forbidden synonyms for glossary terms.

## VOC-04 Use project terms first

Take terms from these sources, in this order:

1. The project glossary
2. The project style guide
3. UI labels and messages
4. Code identifiers
5. Existing documents of the project

If two sources do not agree, use the glossary term and tell the user about the conflict.

## VOC-05 Make new terms short and define them

If no project term exists, select a term of not more than three words. Define it at first use. Then use it without changes.

Example: "A shadow deployment is a deployment that receives a copy of production traffic but does not send responses to users."

## VOC-06 Domain terms are correct

You can use the technical nouns and verbs of the subject field (for example: repository, commit, cache, deploy, click, debug). Use a domain verb only when no common verb gives the same meaning.

- Not: "If you detect a failed job, restart it." Write: "If you find a failed job, restart it." (A common verb gives the meaning.)
- Correct: "The scanner detects secrets in commits." ("Detect" is the domain verb for this function.)

## VOC-07 Do not change the part of speech of a word

Do not use a noun as a verb or a verb as a noun when a standard form exists.

- "config the service" becomes "configure the service".
- "an ask" becomes "a request".
- "do the install" becomes "install".
- "a quick deploy" becomes "a quick deployment".
- "Slack the team" becomes "send a message to the team in Slack".
- **Linter.** List "Words used as the wrong part of speech".

## VOC-08 Do not use slang, idioms, or jargon

Use words that all readers know. Do not use slang, idioms, metaphors, regional words, or in-group jargon. Idioms do not translate.

- "spin up a cluster" becomes "create a cluster".
- "out of the box" becomes "by default".
- "nuke the folder" becomes "delete the folder".
- "under the hood" becomes "internally".
- "sunset the API" becomes "remove the API" or "stop support for the API".
- **Linter.** List "Slang, idioms, and jargon".

## VOC-09 Use one spelling variant

Use the spelling variant of the project. If the project has no clear variant, use American English. Do not change the spelling of quoted text, UI labels, or code.

Linter: list "US and UK spelling". Set the variant in `.controlled-writing.json` (`"variant": "en-GB"` for UK spelling).

## VOC-10 Define abbreviations and use few of them

- At first use, write the full term, then the abbreviation in parentheses: "time to live (TTL)". Then use "TTL".
- If the text is clear without the abbreviation, do not use it.
- Do not abbreviate a term of three words or less only to save space.
- In procedures, prefer full terms.
- Well-known abbreviations (API, URL, HTTP, CPU, JSON) need no definition. The list is in `word-replacements.md`.
- If the project has a list of permitted abbreviations, use only the abbreviations in that list.
- **Linter.** Reports an uppercase abbreviation that has no definition before it and is not in the known list.

## VOC-11 Keep noun stacks short

Do not put more than three nouns or noun modifiers in a row. Use "of", "for", "in", or a relative clause to divide a longer stack. A hyphenated group counts as one word. For a longer official name, write it in full at first use. Then use a short form.

- Not: "the database connection pool timeout value"
- Write: "the timeout value of the database connection pool"
- **Why.** In a long stack, the reader cannot see which word describes which.

## VOC-12 Use neutral and inclusive language

Do not use gender-specific words for a person in general. Use "you", "they", or the name of the role (the operator, the administrator). Use neutral technical terms.

- Not: "When the user logs in, he sees the dashboard." Write: "When users log in, the dashboard opens."
- "whitelist" becomes "allowlist". "blacklist" becomes "denylist" or "blocklist". "sanity check" becomes "quick check".
- If a setting or a command has one of these names, write the name exactly (PRO-06).
- A pronoun for a specific person is correct: "Leonard asks Penny out. She says yes."
- **Linter.** List "Inclusive language". The linter does not report "he", "she", "his", or "her" after a name, if no role ("the user", "an engineer") comes before the pronoun. The name must be in the same line, in the 300 characters before the pronoun, or in the heading of the section. A name is a word with a capital letter in the middle of a sentence that the document never writes with a small letter.

## VOC-13 Do not use Latin abbreviations

Write English words.

| Not | Write |
|---|---|
| "e.g." | "for example" |
| "i.e." | "that is", or rewrite the sentence |
| "etc." | the full list, or "for example" before the list |
| "vs." | "or", "compared with" |
| "via" | "through", "with", "by" |
| "as per", "per the" | "as specified in" |
| "et al.", "cf." | "and others", "compare with" |

"Per" in a rate is correct: "100 requests per second".

## VOC-14 Check false friends

When you write from sources in a different language, examine each word that looks like a word of that language. Use the English meaning.

| English word | English meaning | Not this meaning |
|---|---|---|
| actual | "real" | "current" |
| eventually | "in the end" | "possibly" |
| realize | "understand" | "implement" |
| control | "direct", "manage" | "check", "test" |
| accurate | "correct" | "careful", "neat" |
| complex | "complicated" | "complete", "integrated" |

## VOC-15 Explain internal identifiers in words

Do not let an internal identifier replace the explanation. Internal identifiers are ticket numbers, record IDs, finding numbers, names of checks, and code names. Write in words what the item is or what it means. Put the identifier in a footnote (REF-01) or in parentheses after the words.

- Not: "Fixes F-19: validator A knows 9 types, validator B knows 14."
- Write: "The two validators use different lists of event types: nine in the first and fourteen in the second. One shared list is necessary.[^1]" The footnote gives "Finding F-19".
- **Exception.** Identifiers that the reader must type, select, or search for (commands, error codes in messages). For these, use PRO-06.
- **Linter.** Uses the identifier pattern in `.controlled-writing.json` if it exists.
