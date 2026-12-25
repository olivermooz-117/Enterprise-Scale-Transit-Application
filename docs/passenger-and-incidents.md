# Passenger information and incidents

`GET /arrivals?route_id={id}&stop_id={id}` combines the caller's authorised
route-service and tracking-service reads. ETAs are straight-line distance
divided by reported speed (with an 8 km/h lower-bound fallback). They are
indicative estimates, not timetable guarantees or road-network routing.

Incident reports support `delay`, `breakdown`, `safety`, `accessibility`, and
`other`. Passengers can create and view incidents. Only operators and admins
can resolve an incident.

```bash
curl -H "Authorization: Bearer $TOKEN" \
  "http://localhost:8004/arrivals?route_id=1&stop_id=1"

curl -X POST http://localhost:8004/incidents \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"kind":"delay","description":"Service delayed near the station","route_id":1}'
```
