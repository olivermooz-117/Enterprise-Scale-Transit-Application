# Tracking service

The tracking consumer reads `gps.positions.v1`, validates the versioned event,
stores the event using `event_id` as its idempotency key, and updates the latest
vehicle position in Redis only when the incoming sequence is newer. The database
is the durable history; Redis is a disposable read cache.

A malformed or repeatedly failing message is sent to `gps.positions.dlq.v1`
before the Kafka offset is committed. Retry attempts use bounded exponential
backoff. Route deviation is an approximate point-to-polyline distance in metres;
it is not a map-matching engine and the threshold is configurable.

Useful endpoints (all require a JWT):
- `GET /positions` — recent positions, optionally `?route_id=...`.
- `GET /positions/{vehicle_id}` — latest known position.
- `GET /health` — database and Redis readiness.

For local tests:

```bash
cd services/tracking-service
python -m pip install -r requirements-dev.txt
python -m pytest -q
```
