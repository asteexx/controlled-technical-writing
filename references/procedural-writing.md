# Procedural writing

Rules PRO-01 to PRO-07. Use them for all instructions: procedures, runbooks, how-to guides, installation steps, test steps, and migration steps. The summary is in SKILL.md.

Format of the examples: "Not" is the incorrect text. "Write" is the correct text.

## Structure of a procedure

1. **Title.** Start with a verb: "Restore the database from a backup".
2. **Purpose.** One sentence: what the procedure does, and when to use it.
3. **Prerequisites.** A list: access rights, tools, versions, conditions.
4. **Risk notices** that apply to the full procedure (SAF).
5. **Steps.** A numbered list.
6. **Result.** How the reader knows that the procedure is complete.

`document-types.md` gives skeletons for runbooks and how-to guides.

## PRO-01 Write steps in the imperative

Start each instruction with an imperative verb, or with a condition (PRO-02).

Do not write "you should", "you need to", "you will want to", "please", "make sure to", "it is necessary to", or "the user must". Use "must" in an instruction only in a risk notice or for a mandatory condition.

- Not: "You will need to restart the service." Write: "Restart the service."
- Not: "The configuration file should be edited." Write: "Edit the configuration file."
- Not: "Please make sure to save the file." Write: "Save the file."
- **Why.** With the imperative, the reader knows who does the action and that the action is necessary.

## PRO-02 Put the condition first

If the reader must know a condition, a location, or a purpose before the action, put it at the start of the sentence. Then write a comma, then the command.

- Not: "Run the migration if the schema changed." Write: "If the schema changed, run the migration."
- Not: "Click Save in the Settings window." Write: "In the Settings window, click Save."
- Not: "Restart the service to apply the change." Write: "To apply the change, restart the service."
- **Why.** The reader acts while reading. A condition at the end comes too late.
- The position of the comma can change the meaning. Read the sentence again.

## PRO-03 Number the steps and give one action per step

Number the steps of a procedure. Each step has one action (SEN-02). A step can have a second sentence that gives the expected result or a limit of that action.

- Correct: "3. Run `make test`. All tests pass."
- Not: "3. Run the tests and deploy the build if they pass." Write two steps: "3. Run `make test`." and "4. If all tests pass, deploy the build."
- Use sub-steps (a, b, c) only for one level, and only when a step has a short sequence of its own.
- A procedure with one step is a sentence, not a numbered list.

## PRO-04 Put results and limits in the step

Put the expected result, a limit, or a tolerance directly after the action, in the same step. Do not put it in a note.

- Write: "Run the health check. The response time must be less than 200 ms."
- Write: "Start the service. The status changes to `active`."

## PRO-05 Use notes for information only

A note gives information that helps the reader. A note does not contain a command, a requirement, or a limit. If the information prevents loss or damage, use a risk notice (SAF), not a note.

- **Test.** Remove all notes from the procedure. The reader can still do the procedure correctly.
- Not: "Note: Make sure that the backup is complete." Write a step: "4. Make sure that the backup is complete."
- Not: "Note: Do not run this command on production." Write a risk notice (SAF-01).
- Correct: "Note: The first start takes approximately 2 minutes because the service builds its cache."

If a necessary fact is only in a note:

1. Remove it from the note.
2. Write it as a step, or add it to the related step.
3. Do the test again.

## PRO-06 Write labels and values exactly

Write UI labels, menu paths, commands, file names, error messages, and values exactly as they appear. Do not translate them, paraphrase them, or change their case. Use the project formatting for them. If the project has no rule, use bold for UI labels and code format for commands, file names, and values.

- Not: "Click the save button." Write: "Click **Save**."
- Not: "Set the timeout to thirty seconds." Write: "Set `timeout` to `30`."
- Menu path: "Select **File** > **Export** > **CSV**."

## PRO-07 Show commands and examples

The reader copies commands. Make them easy to find and to copy.

- Put each command that the reader runs in a fenced code block. Put the code block directly after its step.
- Use inline code only for short names: files, options, values.
- If the reader must check the result, give the expected output after the code block.
- For each main task of a tool, give one complete example that works.
- Make each code block work alone. Readers and agents copy one block, not the full procedure. If a command needs a value from an earlier step, set the value in the same block. Else, name the value in the text of the step: "Use the backup ID that step 3 printed."

Not:

> 4. Restore the backup:
>
>    ```
>    orders-restore "$BACKUP_ID"
>    ```

Write:

> 4. Restore the latest backup:
>
>    ```
>    BACKUP_ID=$(orders-backup latest)
>    orders-restore "$BACKUP_ID"
>    ```

Example:

> 2. Run the upgrade script. The script migrates the database and restarts the services.
>
>    ```
>    ./upgrade.sh 4.0
>    ```

Examples are facts, not padding. Delete an example only if it repeats another example.

## Complete example

Not:

<!-- ctw-ignore-start -->
> To get the service back up, you'll want to first stop it, then simply restore the latest backup (make sure it's the right one!) and start everything up again. Note: this may take a while.
<!-- ctw-ignore-end -->

Write:

> **Restore the service from a backup**
>
> If the database of the service is damaged, use this procedure.
>
> WARNING: The restore replaces all data in the database. Changes after the backup are lost.
>
> 1. Stop the service: `systemctl stop orders`.
> 2. Find the latest backup in `/var/backups/orders/`. Make sure that its date is before the incident.
> 3. Restore the backup: `orders-restore /var/backups/orders/<file>`. The restore takes approximately 10 minutes for 50 GB.
> 4. Start the service: `systemctl start orders`. The status changes to `active`.
