# Style guide for the ingest documentation

## Terms

Use the terms of `docs/glossary.md`.

## Risk notices

Use only these two notice types:

- `DANGER:` permanent data loss, risk to people, or an action that you cannot reverse
- `NOTICE:` damage that you can repair, or a service interruption

Do not use WARNING, CAUTION, or IMPORTANT. Put the notice directly before the step that it applies to.

## Runbooks

Each runbook has these sections, in this order:

1. Purpose
2. Before you start
3. Steps
4. Check
5. Rollback
6. Escalation

`docs/runbooks/rotate-certificates.md` is an example. Write node names in code format, for example `ing-04`. In a command, write `<node>` for the name of the node.
