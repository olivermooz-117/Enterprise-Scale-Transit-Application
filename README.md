# Enterprise Transit Management Platform

An event-driven transit management platform that simulates public transportation
operations: fleet, maintenance, routes, timetable scheduling, live GPS tracking,
passenger information and incident monitoring.

## Roadmap status

| Stage | Component | State |
|---|---|---|
| 1 | Foundation and fleet service | Complete |
| 2 | Alembic migrations and maintenance | Complete |
| 3 | JWT login and admin/operator/passenger roles | Complete |
| 4 | Routes, stops, timetables and vehicle conflict detection | Complete |
| 5 | Kafka events and GPS simulator | Added in Patch 05 |
| 6 | Tracking ingestion, Redis cache, deduplication and deviation detection | Added in Patch 06 |
| 7 | Passenger arrival estimates and incident reports | Added in Patch 07 |
| 8 | API gateway and React/TypeScript dashboard | Added in Patch 08 |
| 9 | Structured logs, Prometheus, Grafana and OpenTelemetry traces | Added in Patch 09 |
| 10 | Locust load test and Kubernetes deployment manifests | Added in Patch 10 |
| 11 | Transactional outbox for trip & incident events | Added in Patch 0008 / 0011 |

## Local quick start

```bash
cp .env.example .env
# Generate a strong secret and put it in .env:
openssl rand -hex 32
docker compose up --build -d
```

Dashboard: http://localhost:3000  
API gateway: http://localhost:8080/health  
Fleet API docs: http://localhost:8001/docs  
Route API docs: http://localhost:8002/docs  
Tracking API docs: http://localhost:8003/docs  
Passenger API docs: http://localhost:8004/docs

Create an initial admin account:

```bash
docker compose exec fleet-service python -m app.create_user transit-admin admin
```

The seed script runs on your host, so export the admin credentials in the
current shell (it does not automatically read `.env`):

```bash
export TRANSIT_USERNAME=transit-admin
read -rsp 'Admin password: ' TRANSIT_PASSWORD; export TRANSIT_PASSWORD; echo
```

Create a separate operator account for the GPS simulator:

```bash
docker compose exec fleet-service python -m app.create_user gps-simulator operator
```

Set the exact username and password for that account in `.env` as
`SIMULATOR_USERNAME` and `SIMULATOR_PASSWORD`. The seed script uses fixed demo
registration/route codes, so run it once against an empty demo database.
Create demo data:

```bash
python -m pip install httpx==0.29.0
python scripts/seed_demo.py
```

Set the returned IDs as `SIMULATOR_VEHICLE_ID`, `SIMULATOR_ROUTE_ID`, and
`SIMULATOR_TRIP_ID` in `.env`. Run the simulator:

```bash
docker compose --profile simulator run --rm gps-simulator
```

To run one pass only, set `SIMULATOR_ONCE=true` in `.env`.

## Security behaviour

- Passengers see only their own incident reports; staff see all of them.
- Unknown route or vehicle IDs are rejected. If the service that owns them is
  down, the report is still accepted.
- Ten failed logins for a username within five minutes block further attempts.
  The counter is per process, and it lets an attacker lock a known username
  for that window.
- The gateway does not proxy `/metrics`.

## Tests

```bash
make install
make test
make frontend-build
```

Tests use SQLite by default for the new services. Fleet and route tests can use
a disposable PostgreSQL database by setting `TEST_DATABASE_URL`. The test
fixtures drop tables in that database; never point it at a database containing
data you need.

## Load testing

Install Locust and create a dedicated operator account:

```bash
python -m pip install -r tests/load/requirements.txt
docker compose exec fleet-service python -m app.create_user loadtest-operator operator
```

Run a smoke load:

```bash
mkdir -p artifacts
LOADTEST_USERNAME=loadtest-operator LOADTEST_PASSWORD='your-password' \
  locust -f tests/load/locustfile.py --host http://localhost:8080 \
  --users 10 --spawn-rate 2 --run-time 2m --headless \
  --csv=artifacts/locust
```

Do not publish invented throughput figures. Save the Locust CSV/HTML output
with the environment, CPU/memory limits, dataset size, user count, spawn rate,
p95 latency and failure rate.

## Deployment

Build and push the six service images and the frontend image to your registry,
then replace the `your-registry/...` image names in `k8s/platform.yaml`.
Create the namespace and secret:

```bash
kubectl apply -f k8s/platform.yaml
# Edit k8s/secrets.example.yaml, save it as k8s/secrets.yaml.
kubectl apply -f k8s/secrets.yaml
kubectl apply -k k8s/
```

For a fresh cluster, apply the secret before the application Deployments become
ready. The manifest is a single-replica reference environment, not a hardened
multi-zone production topology. Use managed PostgreSQL/Kafka/Redis, TLS,
network policies, external secret management, a proper ingress controller and
backups before production deployment.

## Architecture and runbooks

See:
- `docs/events-and-simulator.md`
- `docs/tracking-service.md`
- `docs/passenger-and-incidents.md`
- `docs/gateway-and-dashboard.md`
- `docs/observability.md`
- `docs/transactional-outbox.md`


## Account access

The homepage supports login and public passenger self-registration. New public
registrations are always assigned the `passenger` role; clients cannot choose
admin or operator privileges. Create privileged accounts through the fleet
service administration command shown in the quick-start section. Add distributed
per-IP signup throttling, abuse monitoring and any required identity checks
before exposing public registration to the open internet.
