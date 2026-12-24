# Enterprise Transit Management Platform

An event-driven transit management platform that simulates public
transportation operations: fleet, routes, scheduling, real-time tracking,
passenger information and incident monitoring.

## Status

| Component | State |
|---|---|
| Fleet service (register, list, update status) | Working |
| Maintenance schedules and migrations | Working |
| JWT login and role-based access | Working |
| Routes, stops, trips and conflict detection | Working |
| Kafka, GPS simulator, tracking service | Planned |
| Passenger and incident services, dashboard | Planned |
| Prometheus/Grafana, load tests, Kubernetes | Planned |

## Access

| Role | Fleet API |
|---|---|
| admin | Everything, including registering vehicles |
| operator | View vehicles, change status, manage maintenance |
| passenger | No access |

Create the first admin once the stack is running, then use **Authorize** in
the API docs:

```bash
docker compose exec fleet-service python -m app.create_user admin admin
```

## Run

```bash
cp .env.example .env   # then set JWT_SECRET
make up
```

API docs: fleet http://localhost:8001/docs, routes http://localhost:8002/docs

The route service accepts tokens issued by the fleet service.

## Test

```bash
make install
make test
```

Tests use SQLite by default. Set `TEST_DATABASE_URL` to run them against a
disposable PostgreSQL database (its tables are dropped).
