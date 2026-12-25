# Event contracts and GPS simulator

The first event contract is a versioned JSON envelope:

```json
{
  "event_id": "UUID",
  "event_type": "gps.position.v1",
  "schema_version": 1,
  "occurred_at": "ISO-8601 UTC timestamp",
  "source": "gps-simulator",
  "payload": {
    "vehicle_id": 1,
    "trip_id": 1,
    "route_id": 1,
    "sequence": 1,
    "latitude": -1.28,
    "longitude": 36.82,
    "speed_kph": 24.0,
    "heading": 90.0,
    "route_path": []
  }
}
```

Topics:
- `gps.positions.v1` — GPS position events.
- `transit.events.v1` — service events such as `trip.scheduled.v1`.

Trip scheduling publishes a best-effort event. The trip remains committed if Kafka
is temporarily unavailable; the event publisher logs the broker error. Before
using this as a production integration, replace best-effort publication with a
transactional outbox so that database commits and event delivery cannot diverge.

Create an operator account for the simulator after starting the stack:

```bash
docker compose exec fleet-service python -m app.create_user gps-simulator operator
```

Set `SIMULATOR_PASSWORD` in `.env` to the password entered at the prompt. Ensure
that a route, vehicle and trip exist, then start the optional simulator:

```bash
docker compose --profile simulator run --rm gps-simulator
```

Set `SIMULATOR_ONCE=true` in `.env` for a single pass over the route.
