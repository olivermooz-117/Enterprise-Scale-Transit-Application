# Observability

All HTTP services expose `/health` and `/metrics`. The middleware emits
structured JSON request logs with service, request ID, route template, status,
and duration. It propagates `X-Request-ID` or generates one when absent.

OpenTelemetry FastAPI spans are exported to Jaeger when
`OTEL_EXPORTER_OTLP_ENDPOINT` is set.

Local endpoints:
- Prometheus: http://localhost:9090
- Grafana: http://localhost:3001
- Jaeger: http://localhost:16686

Change the Grafana password in `.env`. Keep monitoring administration
interfaces private in production.
