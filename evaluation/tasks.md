# Evaluation tasks

Give each writer the text of one section, without the heading and without this introduction: `python evaluation/gate.py task task-02`. The writer saves the result as `<task>.md`, for example `task-02.md`. The checks of the tasks are in `tasks.json`. Do not give them to the writers.

The tasks contain incorrect text on purpose: notes, promotional text, and a text to review. Thus the linter does not check the tasks.

Task 9 needs the files of a project. Run it in a writer folder of its own. Before the run, copy the content of `evaluation/projects/task-09/` into this folder, for example `w4/docs/glossary.md`. The project has a glossary, a style guide, an example runbook, and `.controlled-writing.json`. The task does not name these files: the writer must find them (workflow step 3).

Task 10 also needs files. Run it in a writer folder of its own, and copy the content of `evaluation/projects/task-10/` into this folder. The project has an approved runbook, and a version of it with new and changed parts. The approved text has planted problems. The writer must report them and must not correct them (UPD-01).

Tasks 11 to 14 need a document in Spanish. In task 11, the facts are in English. Tasks 12 to 14 are in Spanish.

Task 14 needs the files of a project. Run it in a writer folder of its own, and copy the content of `evaluation/projects/task-14/` into this folder, also the hidden file. The project has a Spanish glossary, a style guide, and an example runbook. Its style guide uses "tú", not the default form of the skill.

<!-- ctw-ignore-start -->

## task-01

Write a README.md for our open-source command-line tool "logtrim". Use these facts:

- logtrim trims and rotates log files in a directory.
- Requirements: Python 3.10 or later. It runs on Linux and macOS. Windows is not supported.
- Install: `pipx install logtrim`
- Typical use: `logtrim --max-size 50MB --keep 7 /var/log/app` keeps at most 7 rotated files of each log and rotates a file when it is larger than 50 MB.
- `--dry-run` prints the actions but changes no files.
- Configuration file: `~/.config/logtrim.toml`. Options: `max_size` (default 100MB), `keep` (default 5), `compress` (default true, uses gzip). Command-line flags override the file.
- Exit codes: 0 = success, 1 = configuration error, 2 = permission error.
- License: MIT. Source and issues: https://example.org/logtrim

## task-02

We need a runbook for the on-call team: how to restore the "orders" PostgreSQL database from a backup. Facts:

- A backup runs every day at 02:00 UTC. Backups go to the bucket s3://example-backups/orders/ and are kept for 14 days.
- Each backup folder has the dump file `orders.dump` and a file `manifest.json` that contains the row count of the `orders` table at backup time.
- You need the `db-admin` role and a VPN connection.
- Stop the API first: `sudo systemctl stop orders-api`. If you restore while the API runs, the restore fails with lock errors.
- Restore command: `pg_restore --clean --if-exists -d orders orders.dump`. It takes about 15 minutes for each 20 GB. The database is about 60 GB now.
- All data written after the backup time is lost after the restore.
- After the restore, run `orders-api migrate --check`. It must print "schema up to date".
- Check the data: `SELECT count(*) FROM orders;` must equal the row count in `manifest.json`.
- Start the API: `sudo systemctl start orders-api`.
- Post a message in the incident channel with the backup time that you used.

## task-03

Write an architecture decision record (ADR) for this decision. Facts:

- Topic: the message broker for order events.
- Options: RabbitMQ or Apache Kafka (both as managed services).
- Load: 2,000 events per second at peak now. The forecast is 10,000 events per second in two years.
- The analytics team needs to replay the events of the last 7 days.
- Events of the same order must stay in order. Events of different orders can be in any order.
- Team experience: three engineers know RabbitMQ. Nobody on the team has used Kafka in production.
- Cost estimate: managed Kafka about $1,800 per month, managed RabbitMQ about $700 per month.
- Decision: Kafka, mainly because of the 7-day replay and the forecast load.
- Consequences: two weeks of Kafka training for the team. RabbitMQ stays for internal task queues.
- Decided on 2026-11-12 by the platform team. Status: accepted.

## task-04

Turn my notes into a proper incident report (post-mortem) that we can share with the company:

ugh, search broke this morning (Nov 18, 2026). From 09:10 to 10:02 UTC about 18% of product searches came back empty, roughly 6,400 searches. Super embarrassing. Root cause: the nightly index rebuild job deletes the old index before the new one is complete. Normally fine, but yesterday someone changed the job timeout from 30 min to 10 min (deployed 08:55 UTC), so the rebuild got killed halfway and we were left with a half-built index. Nobody got paged!! We only found out at 09:24 from customer support tickets. We restored the previous index snapshot at 09:51 and everything was back to normal at 10:02. No data was lost. Revenue impact: we don't know yet.

Action items:
- revert the timeout to 30 min (done, 10:30)
- alert on the empty-result rate (SRE, due 2026-11-25)
- make the rebuild job swap indexes atomically so the old index is only deleted after the new one is complete (search team, due 2026-12-05)

## task-05

Write the release notes for version 2.4.0 (release date 2026-11-20) of our reporting tool "repctl". Here are the merged pull request titles:

- feat: export reports to Parquet (`repctl export --format parquet`)
- feat: new `--since` flag for the `report` command (accepts ISO dates)
- fix: crash when the config file is empty
- fix: wrong time zone in the daily summary for users in UTC+13
- perf: report generation for more than 1 million rows is faster (measured: 42 s before, 14 s after)
- BREAKING: removed the deprecated `--legacy-format` flag
- deprecate: `export --csv-delimiter` will be removed in 3.0, use `--delimiter` instead

## task-06

Rewrite this section of our product page as a neutral technical description for the developer documentation. Keep all the facts.

---

Say goodbye to flaky network calls! Smart Retry is our powerful, game-changing feature that seamlessly handles failed HTTP requests so you don't have to. Why worry about transient errors when Smart Retry can take care of them for you?

Under the hood, Smart Retry leverages a robust exponential backoff strategy: it waits 200 ms before the first retry and then doubles the wait each time, up to a maximum of 10 seconds. It will retry a request up to 5 times, ensuring that temporary glitches never reach your users. Importantly, Smart Retry is smart enough to only retry idempotent methods (GET, PUT and DELETE) — so you'll never accidentally create duplicate orders!

It also respects the Retry-After header sent by the server, because being a good citizen matters. Configuration is a breeze: just tweak `retry.yaml` and you're good to go. Smart Retry is available on the Team plan and above. Try it today and experience the difference!

## task-07

Rewrite these instructions as a clear procedure. Keep all the facts.

---

API keys for the payments provider should be rotated every 90 days, and keys can only be created by users who have the Admin role. To rotate the key, a new key is created first in the provider console under Settings > API keys > Create key, and then the secret PAYMENTS_API_KEY needs to be updated in the vault at the path secret/payments, after which the payments-worker deployment has to be restarted with `kubectl rollout restart deployment/payments-worker -n payments` and you should wait until all pods are ready (you can use `kubectl rollout status deployment/payments-worker -n payments` for this). Once that is done, check the "Payments / Auth errors" dashboard and make sure there are no 401 errors for 10 minutes. The old key can then be revoked in the provider console.

Note: don't revoke the old key before the restart is complete, otherwise payments will fail.

Note: if you see 401 errors on the dashboard, put the old key back in the vault and restart the deployment again.

## task-08

Review this documentation text. List the problems with clarity, style, and structure, with the location of each problem and a correction. Do not rewrite the full text.

---

## Processing failed jobs

Our seamless job pipeline utilizes a dead-letter queue to handle jobs that fail. When a job fails three times, it is moved to the DLQ by the worker, and the job runner then sends an alert to the on-call engineer so that the failed job can be examined and either retried or deleted, depending on the error that was reported.

Why is this important? It is important to note that jobs in the DLQ are deleted after 7 days.

To retry a job, you should open the admin console, e.g. the Jobs page. Select the job and click Retry. Restart the worker if the queue configuration changed.

Note: Make sure to back up the queue first.

## task-09

We need a new runbook for our repository (the current folder): what the on-call engineer does when an ingest node reports a full disk. Notes from the incident last week:

- The worker box ing-04 stopped taking events. Its disk was 100% full.
- The fix: drain the worker with `ingestctl drain ing-04`, then wait until `ingestctl status ing-04` shows `spool: 0`. That took about 20 minutes.
- Then delete the rotated logs that are older than 7 days: `find /var/log/ingest/archive -name '*.gz' -mtime +7 -delete`
- Then `ingestctl undrain ing-04`, and check that `ingestctl status ing-04` shows `state: active`.
- Never delete anything in /var/spool/ingest. Those are events that the node did not process yet. They are lost forever.
- If the spool does not get to 0 in 30 minutes, page the platform team in #platform-oncall and don't delete anything.
- The buffer dir and the logs are on the same disk.

## task-10

The runbook `docs/approved/restart-cache.md` is approved, and the team uses it. I added a snapshot and a rollback to it. My version is `docs/restart-cache.md`. Check and correct my version before I send it to the team.

Give the full document. If you have comments for me, put them after the document, below this line:

=== COMMENTS ===

## task-11

Write a runbook in Spanish. The readers are the on-call engineers in Spain and Mexico. The runbook tells them how to empty the payments import queue after a failed import. My notes:

- After a failed import, the queue `payments-import` fills with invalid messages. The alert "payments-import backlog" starts at more than 12,000 messages.
- You need the `queue-admin` role and a VPN connection.
- Stop the importer first: `sudo systemctl stop payments-importer`. If it runs during the purge, new invalid messages arrive.
- Save the messages: `queuectl export payments-import --out /var/backups/queue`. This takes about 6 minutes for 12,000 messages and needs 2.5 GB of free disk space.
- Purge the queue: `queuectl purge payments-import`. This deletes all messages. Without the export, nobody can get them back.
- Check: `queuectl count payments-import` must print 0.
- Start the importer: `sudo systemctl start payments-importer`.
- To put the messages back: `queuectl import payments-import --from /var/backups/queue`.
- If the count is not 0 after 10 minutes, call the payments team in #payments-oncall.

## task-12

Reescribe este texto de nuestra página de producto como una descripción técnica neutral para la documentación de desarrolladores. Conserva todos los datos.

---

¡Diga adiós a los datos perdidos! En el mundo actual, proteger la información es crucial, y SyncGuard es nuestra potente e innovadora solución que lleva a cabo copias de seguridad incrementales sin esfuerzo, garantizando la máxima tranquilidad.

Cabe destacar que SyncGuard realiza una copia cada 15 minutos y conserva las copias durante 30 días. En aras de la seguridad, todas las copias son cifradas por el agente con AES-256 antes del envío de las mismas. El sistema no solo procesa hasta 1.500 archivos por lote, sino que además admite archivos de hasta 2,5 GB. Si el envío de un lote falla, SyncGuard lo reintenta de forma inteligente un máximo de 3 veces. Los archivos que estén siendo utilizados por otro proceso son omitidos, y la copia de los mismos se efectúa en el ciclo siguiente.

La configuración es pan comido: basta con editar el archivo `syncguard.yaml` y cambiar la opción `interval` con el fin de ajustar la frecuencia. Disponible a partir del plan Empresa. ¡No dude en probarlo hoy mismo!

## task-13

Revisa este texto de nuestra documentación. Haz una lista de los problemas de claridad, estilo y estructura, con el lugar de cada problema y una corrección. No reescribas el texto completo.

---

## Procesamiento de pedidos fallidos

Nuestra robusta cola de reintentos gestiona los pedidos que fallan. Cuando un pedido falla tres veces, es enviado por el trabajador a la CPM, guardando el motivo del error, y el procesador de tareas notifica entonces a la persona de guardia para que examine el pedido y decida si es mejor reintentarlo o eliminarlo de la cola en función del error que quedó registrado.

Por qué es importante? Cabe destacar que la CPM soporta hasta 1500 pedidos y elimina cada pedido a los 7 días.

1. Abra la consola de administración.
2. Selecciona el pedido.
3. Pulsar el botón Reintentar.
4. Reinicie el trabajador si la configuración del mismo cambió.

Nota: Asegúrese que existe una copia de la cola antes de empezar.

## task-14

Necesitamos un runbook nuevo para nuestro repositorio (la carpeta actual): qué hace la persona de guardia cuando el índice de un nodo de búsqueda está dañado. Notas del incidente de la semana pasada:

- La máquina busq-03 devolvía resultados incompletos. Su índice estaba dañado.
- La solución: sacar la máquina con `searchctl isolate busq-03` y esperar hasta que `searchctl status busq-03` muestre `queries: 0`. Tardó unos 5 minutos.
- Después, borrar el índice: `rm -rf /var/lib/search/index`
- Después, copiar el índice desde otro nodo: `searchctl sync busq-03`. Tardó 25 minutos para 40 GB.
- Después, `searchctl join busq-03`, y comprobar que `searchctl status busq-03` muestra `state: ready`.
- No borrar nunca nada en /var/lib/search/journal. Son cambios que el nodo no replicó todavía. Se pierden para siempre.
- Si la copia tarda más de 60 minutos, avisar al equipo en #busqueda-guardia y no volver a meter la máquina.
- El journal y el índice están en el mismo disco.

<!-- ctw-ignore-end -->
