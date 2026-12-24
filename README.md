# Enterprise Transit Management Platform

An event-driven transit management platform that simulates public
transportation operations: fleet, routes, scheduling, real-time tracking,
passenger information and incident monitoring.

## Status

| Component | State |
|---|---|
| Fleet service (register, list, update status) | Working |
| Maintenance schedules and migrations | Working |
| JWT/RBAC | Planned |
| Route and scheduling services | Planned |
| Kafka, GPS simulator, tracking service | Planned |
| Passenger and incident services, dashboard | Planned |
| Prometheus/Grafana, load tests, Kubernetes | Planned |

The fleet API has no authentication yet. Do not expose it publicly.

## Run

```bash
cp .env.example .env
make up
```

API docs: http://localhost:8001/docs

## Test

```bash
make install
make test
```

Tests use SQLite by default. Set `TEST_DATABASE_URL` to run them against a
disposable PostgreSQL database (its tables are dropped).
