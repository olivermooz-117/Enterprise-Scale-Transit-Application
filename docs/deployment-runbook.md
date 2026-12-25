# Deployment runbook

## Pre-deploy checks

1. Run `make test` and `make frontend-build`.
2. Build and scan the six backend images and frontend image.
3. Replace example image names in `k8s/platform.yaml`.
4. Create a Kubernetes Secret from `k8s/secrets.example.yaml`; never commit the
   populated secret file.
5. Confirm the cluster has persistent storage and an ingress/TLS strategy.

## Deploy

```bash
kubectl apply -f k8s/platform.yaml
kubectl apply -f k8s/secrets.yaml
kubectl apply -k k8s/
kubectl -n transit get pods
kubectl -n transit get services
```

## Rollback

```bash
kubectl -n transit rollout undo deployment/fleet-service
kubectl -n transit rollout undo deployment/route-service
kubectl -n transit rollout undo deployment/tracking-service
kubectl -n transit rollout undo deployment/passenger-service
```

Rollback is not a database downgrade. Back up PostgreSQL before migrations and
prepare forward-fix migrations for schema changes.

## Important production gaps

The supplied manifests are a single-node reference deployment. Before public
production use, use managed HA data services (separate Postgres per service),
private networking, TLS, external secrets, network policies, resource
autoscaling, backups, disaster-recovery tests, and Kafka retention/replication.
A transactional outbox is already implemented for trip scheduling and incident
events (see `docs/transactional-outbox.md`). The simulator and GPS event
