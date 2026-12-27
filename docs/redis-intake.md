# Optional Redis flow intake

The existing FastAPI backend runs one intake mode at a time. With
`REDIS_FLOW_ENABLED=false` (default), POST /api/flows writes to SQL and
the existing database poller runs. With `REDIS_FLOW_ENABLED=true`, the
same backend starts a Redis Streams consumer instead of the poller.
No additional Render worker is required for this path.

## Configuration

- Use a private, persistent Redis 6.2+ instance with eviction disabled.
  Set the server-side `REDIS_URL` (use `rediss://` for TLS) or configure
  REDIS_HOST, REDIS_PORT, REDIS_DB and REDIS_PASSWORD.
- Use a dedicated FLOW_STREAM (default `soc:sql:flows:v1`). Successful
  entries are removed. Do not share this stream with another application.
- Retain the existing AI_SERVICE_URL, Supabase authentication and SQL
  settings. No new tables are needed. Keep the existing backend start command.
- Use the same mode across all API instances. Stop existing database
  pollers before enabling Redis. Do not run the standalone Redis backend
  or the legacy prediction consumer against this intake stream.

## Delivery

Authenticated operators and admins submit the existing NetworkFlowCreate
body to POST /api/flows. Use a unique flow_id for each observation and
reuse it for retries. A 202 response provides flow_id and event_id.
It confirms queue acceptance only. Check GET /api/flows/{flow_id} for
persistence. Redis connection errors return 503. The queue contains
submitted flow metadata. Enabling it does not upload laptop data.

The consumer calls the existing AI registry and saves the flow and
fused alert together in SQL. A completed flow_id is skipped on replay.
Only eligible bots are required. Beaconing requires usable timing samples.
Missing or invalid classifications leave the event pending. Redis retains
valid responses for an hour so retries request only missing results. A
database failure rolls back the flow and alert together. Idle entries
are eligible for reassignment after 60 seconds.

After five deliveries, a failing event moves to `<FLOW_STREAM>:failed`
with its original event ID, submitted flow and error class. The transfer
requires Redis EVAL permission. Use a single Redis instance or configure
a shared Redis Cluster hash tag in FLOW_STREAM. Monitor this stream and
restrict access because it contains flow metadata. Failed records remain
until explicitly removed. After fixing the cause, resubmit valid records
through the authenticated endpoint with the original flow_id. Confirm
SQL persistence before removing the failed record.

Redis intake schedules notifications only after SQL commit. A replay
skips a previously committed flow, including its notification. Delivery
is best effort. A crash after commit can prevent a notification from
being sent. Model counts can increase again after a checkpoint expires
or if a response was lost. The health route reports API liveness only.

Direct SQL imports bypass this intake in Redis mode. Drain the stream
before switching modes. The legacy database poller reprocesses historical
rows on startup, so switching back can duplicate alerts.

## Local verification

With a disposable Redis on 127.0.0.1:6379, local model and frontend
dependencies installed, run from the repository root:

```sh
RUN_DETECTION_TEST=1 AI_SERVICE_URL=http://127.0.0.1:1 .venv/bin/python -m pytest backend/tests tests
```
