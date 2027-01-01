# Order service

The order service validates each request. If the token is not valid, the gateway returns status 401.

## Install the agent

Do these steps on each node:

1. Install the agent with `apt install order-agent`.
2. Make sure that port 8080 is open.
3. Run `make test`. All tests pass.

**WARNING:** Do not run the reset command on a production database. The command deletes all tables.

## Configuration

The cache keeps session data for 24 hours. When CPU usage is more than 80%, the monitor starts an alert.

To configure logging, edit `logging.yaml`. Before the upgrade, log in to the console. Then back up the database.

The scheduler starts the services in the correct sequence. While the job runs, do not stop the worker.

Version 3.0 is available since May 2026. The API key expires after 90 days. The system is highly available.

The time to live (TTL) of each entry is 300 s. After the TTL expires, the service reads the entry again.[^1]

[^1]: `docs/cache.md`, section "Expiry".
