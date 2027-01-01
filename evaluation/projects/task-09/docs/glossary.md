# Glossary

Use these terms in all documents of the ingest platform. Do not use the words in the column "Do not write".

| Term | Meaning | Do not write |
|---|---|---|
| ingest node | A server that receives events from the collectors and writes them to the event store | worker, worker box, queue node |
| spool | The folder `/var/spool/ingest` on an ingest node. It keeps the events that the node did not process yet. | buffer, buffer dir, queue folder |
| drain | Stop new events to an ingest node. The node continues to process its spool. | quiesce, pause |
| undrain | Send new events to a drained ingest node again | resume, unpause |
| platform team | The team that owns the ingest nodes. Page it in `#platform-oncall`. | infra team, ops |
| `ingestctl` | The command-line tool that controls the ingest nodes | |
