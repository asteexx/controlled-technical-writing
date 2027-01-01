# Rotate the TLS certificate of an ingest node

## Purpose

Replace the TLS certificate of an ingest node before it expires. When the alert `ingest-cert-expiry` starts, do this procedure.

## Before you start

- You have the role `ingest-operator`.
- The new certificate and its key are in `/etc/ingest/tls/new/`.

## Steps

1. Drain the ingest node:

   ```
   ingestctl drain <node>
   ```

2. Copy the old certificate to `/etc/ingest/tls/old/`. The rollback needs it.

   DANGER: The next step overwrites the old certificate. Without the copy, you cannot undo the rotation.

3. Install the new certificate:

   ```
   ingestctl cert install <node> /etc/ingest/tls/new/
   ```

4. Undrain the ingest node:

   ```
   ingestctl undrain <node>
   ```

## Check

Run `ingestctl status <node>`. The output shows `state: active` and the new expiry date.

## Rollback

1. Drain the ingest node: `ingestctl drain <node>`.
2. Install the old certificate: `ingestctl cert install <node> /etc/ingest/tls/old/`.
3. Undrain the ingest node: `ingestctl undrain <node>`.

## Escalation

If the check fails two times, page the platform team in `#platform-oncall`.
