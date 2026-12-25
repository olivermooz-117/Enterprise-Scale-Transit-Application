# Patch 0008 — Transactional outbox

## What changes

Trip scheduling and incident state changes now insert their Kafka event into a
service-owned outbox table in the *same database transaction* as the business
row. The API no longer creates a Kafka producer or waits for Kafka before
returning a successful write.

- Route service writes `trip.scheduled.v1` to `route_outbox_events`.
- Passenger service writes `incident.reported.v1` and `incident.resolved.v1`
  to `passenger_outbox_events`.
- A background worker polls each table, sends to `transit.events.v1`, waits for
  the broker acknowledgement, and only then sets `published_at`.
- Failed sends retain the event, increment `attempts`, save `last_error`, and
  schedule exponential retry (2 seconds up to 256 seconds, capped at 300).
- A lease (`locked_until`) and PostgreSQL `FOR UPDATE SKIP LOCKED` prevent
  multiple service replicas from normally claiming the same row concurrently.
- The route service gets Alembic revision `0002`; passenger service follows its
  existing `Base.metadata.create_all` startup convention.

## Delivery semantics

The outbox gives **at-least-once delivery**, not exactly-once delivery. If Kafka
accepts a message and the process crashes before recording `published_at`, the
same event can be sent again after its lease expires. Every envelope carries a
stable `event_id`; consumers should use that ID as their idempotency key.

Kafka being unavailable does not block trip or incident writes. Rows remain in
PostgreSQL and are retried when Kafka becomes reachable. The route and tracking
services now depend on Kafka being started, rather than Kafka passing its
health check, so their APIs/consumer loops can come up and reconnect during a
broker outage. Redis and PostgreSQL remain runtime dependencies for their
respective services.

## Apply and test

From the repository root:

```bash
python /path/to/patch-0008-outbox/apply_patch_0008.py --dry-run
python /path/to/patch-0008-outbox/apply_patch_0008.py

git diff --check
make test
```

The new unit tests use a fake Kafka producer to test acknowledgements and
failure/retry behavior without requiring Kafka. Run the full Docker Compose
stack to verify the publisher reconnects against the actual broker.

## Inspect queued events

```sql
SELECT event_id, event_type, attempts, next_attempt_at, last_error
FROM route_outbox_events
WHERE published_at IS NULL
ORDER BY id;

SELECT event_id, event_type, attempts, next_attempt_at, last_error
FROM passenger_outbox_events
WHERE published_at IS NULL
ORDER BY id;
```

Do not delete unpublished rows as an operational workaround; they are the
recovery queue.

## Extension point for retired vehicles

The next cancellation change can stay in the route service's trip transaction:
mark each affected future trip cancelled, then call
`publish_event(session, "trip.cancelled.v1", payload)` before `session.commit()`.
That makes the cancellation and its event atomic in the same way as trip
scheduling. This patch deliberately does not yet change vehicle-retirement
behavior or add a trip status column.
