# Verbs and grammar

Rules GRM-01 to GRM-13. The summary is in SKILL.md. This file gives the details, the tests, and the examples.

Format of the examples: "Not" is the incorrect text. "Write" is the correct text.

## GRM-01 Use simple verb forms

Profile: the linter checks this rule only in the strict profile. In the standard profile, it is a recommendation.

Use only these forms:

- Imperative: "Restart the service."
- Simple present: "The service restarts."
- Simple past: "The service restarted."
- Future with "will": "The service will restart."
- Infinitive: "to restart"
- Past participle as an adjective (GRM-02): "the restarted service"

Do not use perfect forms ("has changed", "had changed") or progressive forms ("is changing", "was running").

- Not: "The job has failed." Write: "The job failed."
- Not: "The script is checking the files." Write: "The script checks the files."
- Not: "We are migrating the database." Write: "We will migrate the database on 3 March."
- **Why.** Each extra form is one more construction that a reader or a translation engine must decode.
- **Linter.** Reports "has/have/had" + past participle and "is/are/was/were" + "-ing" as warnings.

## GRM-02 Use a past participle only to show a condition

You can use a past participle as an adjective before a noun ("the deleted branch") or after "be", "become", or "stay" when it shows a condition ("the branch is deleted").

- **Test.** If the sentence answers "by whom?", it is passive voice. Then use GRM-04.
- Condition: "Make sure that the volume is mounted."
- Passive (rewrite it): "The volume is mounted by the init script." becomes "The init script mounts the volume."

## GRM-03 Do not build verb chains

Do not combine a modal verb or "be to" with a passive verb. Write who does the action, or use the imperative.

- Not: "The token must be rotated every 90 days."
- Write (instruction): "Rotate the token every 90 days."
- Write (information): "The administrator must rotate the token every 90 days."
- Not: "The port can be changed in `config.yaml`." Write: "You can change the port in `config.yaml`."
- Not: "The index is to be rebuilt." Write: "Rebuild the index."

## GRM-04 Use the active voice

Make the actor the subject of the sentence. In instructions, use the imperative. In information text, passive voice is permitted only when the actor is not known or not relevant.

- **Test.** Ask "by whom or by what?". If the text gives the answer, or you know it, rewrite the sentence.
- **Methods.**
  1. Move the actor to the subject: "The request is validated by the gateway" becomes "The gateway validates the request".
  2. Use the imperative: "The cache must be cleared" becomes "Clear the cache".
  3. Use "you" for the reader: "The value can be changed" becomes "You can change the value".
  4. Use the name of the component: "Logs are sent to the collector" becomes "The agent sends logs to the collector".
- **Permitted.** "The log files were corrupted during the upgrade." (The cause is not known.)

## GRM-05 Limit "-ing" words

Use an "-ing" word only:

- In a heading or the name of a process: "Troubleshooting", "Load balancing"
- In an established term: "logging level", "routing table"
- When the project glossary contains it

Do not use "-ing" clauses or progressive forms.

- Not: "Using the CLI, you can export the data." Write: "You can export the data with the CLI."
- Not: "The update failed, causing a restart loop." Write: "The update failed. As a result, the service went into a restart loop."
- **Why.** An "-ing" word can be a verb, an adjective, or a noun. The reader must guess which. Language models also produce "-ing" clauses much more often than human writers. Tail clauses such as ", ensuring that ..." are slop (SLP-10).

## GRM-06 Use verbs for actions

If a verb describes the action, use the verb. Do not hide the action in a noun.

| Not | Write |
|---|---|
| "Perform an installation of the agent." | "Install the agent." |
| "make a decision" | "decide" |
| "provide an explanation of" | "explain" |
| "The script gives an indication of the status." | "The script shows the status." |
| "Before the removal of the node, ..." | "Before you remove the node, ..." |
| "have an effect on" | "affect", or say what changes |

Linter: list "Actions hidden in nouns".

## GRM-07 Avoid multi-word verbs

Profile: the linter checks this rule only in the strict profile. In the standard profile, it is a recommendation. Corporate jargon such as "reach out" and "kick off" is reported in both profiles (VOC-08).

If one exact verb exists, do not use a verb + particle combination with a figurative meaning.

| Not | Write |
|---|---|
| "find out" | "find", "learn" |
| "carry out" | "do" |
| "look into" | "examine" |
| "get rid of" | "remove" |
| "go over" | "examine" |
| "run into (an error)" | "get", or "If an error occurs, ..." |
| "pick up (new settings)" | "load" |

These established computing verbs are correct. Write their nouns as one word.

| Verb | Noun |
|---|---|
| log in, log out | login, logout |
| sign in, sign out, sign up | sign-in, sign-out, sign-up |
| back up | backup |
| set up | setup |
| roll back | rollback |
| shut down | shutdown |
| check out (version control) | checkout |
| clean up | cleanup |
| opt in, opt out | opt-in, opt-out |

## GRM-08 Use "must", "can", and "do not"

In standard mode:

- "must": an obligation or a requirement
- "can": a possibility or a permission
- "do not" and "must not": a prohibition

Avoid "should", "may", "might", "could", "would", "shall", "ought to", "need to", and "have to". In the standard profile, the linter reports "should", "may", and "shall". In the strict profile, it reports all of them.

- Not: "You should restart the service." Write: "Restart the service."
- Not: "The request may fail." Write: "The request can fail." Better: give the condition. "If the token expired, the request fails."
- For an optional step, write "This step is optional."
- For a recommendation, write "We recommend that you ..." or give the recommended value.
- If the source uses "should" for a rule or a regular task ("Keys should be rotated every 90 days"), write "must". If the source uses "should" for advice, write "We recommend that you ...". If you cannot tell which, ask the user.
- Specification mode (SKILL.md): uppercase `MUST`, `SHOULD`, and `MAY` with the meanings of RFC 2119 and RFC 8174.
- **Why.** "Should" and "may" have more than one meaning. The reader cannot tell if the action is necessary.

## GRM-09 Keep articles and determiners

Use "the", "a", "an", "this", or "these" before a noun where normal English needs them. Do not remove them to save words. Do not use an article before an identifier.

- Not: "Examine log for errors." Write: "Examine the log for errors."
- Correct: "Restart node 3." "Open port 443."
- In a series, an article before the first noun only can change the meaning: "Install the new key and certificate" (both new) is different from "Install the new key and the certificate" (only the key is new).

## GRM-10 Keep "that"

Keep "that" after verbs such as "make sure", "show", "recommend", "mean", "confirm", and "specify". It shows where the second clause starts. Thus, the word "that" helps readers and translation.

- Not: "Make sure the port is open." Write: "Make sure that the port is open."
- Not: "The output shows the job failed." Write: "The output shows that the job failed."

## GRM-11 Make each pronoun clear

Use a pronoun only when it can refer to one noun. If it can refer to two nouns, repeat the noun. Do not use "this", "that", or "it" alone to refer to a full idea. Write "this" + noun.

- Not: "The client sends the token to the server. Then it validates it." Write: "Then the server validates the token."
- Not: "This makes builds faster." Write: "This cache makes builds faster."
- Not: "It is necessary to restart the service." Write: "Restart the service."

## GRM-12 Examine each "with"

"With" can mean "that has", "together with", or "by means of". Read each sentence with "with" again. If two meanings are possible, rewrite the sentence. In instructions, start with the primary action verb, not with "use".

- Not: "Delete the branch with the old tag." Write: "Delete the branch that has the old tag."
- Not: "Use the CLI to export the report." Write: "Export the report with the CLI."

## GRM-13 Use the possessive "'s" with care

Use "'s" mainly with persons, teams, and organizations. For things, use "of" when the possessive is long or not clear. Do not use two possessives in a row. Do not use the possessive form of a product name.

Not: "the cluster's primary node's disk". Write: "the disk of the primary node in the cluster"
