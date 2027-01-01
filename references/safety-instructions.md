# Risk notices

Rules SAF-01 to SAF-04. A risk notice tells the reader about a risk before an action. The summary is in SKILL.md.

## SAF-01 Select the notice type by the consequence

If the project has notice types, use them. If not, use these types:

| Type | Use it for |
|---|---|
| WARNING | Risk of injury, a security breach, permanent data loss, or an action that you cannot reverse |
| CAUTION | Risk of damage that you can repair: a service interruption, data that you must restore from a backup, or extra cost |
| NOTE | Information only (PRO-05). A note is not a risk notice. |

Also obey these rules:

- If two types apply, use the higher type.
- Use a risk notice only for a real risk. If each step has a notice, readers start to ignore the notices.
- Do not put two notices directly after each other. Combine them or put them at the correct steps.
- In Markdown, use the admonition format of the project. If there is none, start the paragraph with the signal word in uppercase and bold: `**WARNING:**`.

## SAF-02 Start with the command or the condition

The first sentence tells the reader what to do or not to do, or the condition in which the risk occurs.

- Write: "WARNING: Do not run `db reset` on a production database."
- Write: "CAUTION: When you resize the volume, the service stops for approximately 5 minutes."

## SAF-03 State the consequence

Tell the reader what can occur if they do not obey the notice. Be specific. A general statement such as "This can cause problems" does not help the reader.

- Not: "WARNING: Be careful with this command."
- Write: "WARNING: Do not run `db reset` on a production database. The command deletes all tables. Without a backup, you cannot restore them."

## SAF-04 Put the notice before the risk

Put the risk notice before the step or the information that it applies to. Never put it after the step. If the risk applies to the full procedure, put the notice before step 1. In a numbered procedure, indent the notice under the previous step, or put it between the steps and continue the numbering.

## Sentence rules for risk notices

- Not more than 20 words per sentence (SEN-01).
- Use the imperative and "do not" (PRO-01, GRM-08).
- In a list of prohibitions, start each item with "Do not" (LST-06).
- No emotional words, no exclamation marks, no uppercase text for emphasis outside the signal word (SLP-03, SLP-11).

## Examples

> **WARNING:** Do not store the API key in the repository. Anyone with read access can use the key to change your data.

> **CAUTION:** Before you upgrade the cluster, make a snapshot of each volume. If the upgrade fails, you can restore the volumes from the snapshots.

> **WARNING:** The `purge` command deletes all messages in the queue. You cannot restore them.
>
> 1. Make sure that no consumer is connected to the queue.
> 2. Run `queue purge orders`.
