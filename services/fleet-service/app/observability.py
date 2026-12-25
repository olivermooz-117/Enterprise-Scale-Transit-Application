import json
import logging
import os
import time
import uuid

from fastapi import Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

REQUESTS = Counter("transit_http_requests_total", "HTTP requests handled by transit services", ("service", "method", "route", "status"))
DURATION = Histogram("transit_http_request_duration_seconds", "HTTP request duration in seconds", ("service", "method", "route"))


def instrument(app, service_name: str) -> None:
    logger = logging.getLogger(service_name)

    @app.middleware("http")
    async def request_observability(request: Request, call_next):
        request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
        started = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
        except Exception:
            logger.exception("request failed")
            raise
        finally:
            elapsed = time.perf_counter() - started
            route_obj = request.scope.get("route")
            route = getattr(route_obj, "path", "__unmatched__")
            REQUESTS.labels(service_name, request.method, route, str(status)).inc()
            DURATION.labels(service_name, request.method, route).observe(elapsed)
            logger.info(json.dumps({
                "event": "http_request", "service": service_name,
                "request_id": request_id, "method": request.method,
                "route": route, "status": status,
                "duration_ms": round(elapsed * 1000, 2),
            }))
        response.headers["X-Request-ID"] = request_id
        return response

    @app.get("/metrics", include_in_schema=False)
    def metrics():
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    if endpoint:
        try:
            from opentelemetry import trace
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
            from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
            from opentelemetry.sdk.resources import Resource
            from opentelemetry.sdk.trace import TracerProvider
            from opentelemetry.sdk.trace.export import BatchSpanProcessor

            provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
            provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
            trace.set_tracer_provider(provider)
            FastAPIInstrumentor.instrument_app(app)
        except Exception:
            logger.exception("OpenTelemetry setup failed; metrics and JSON logs remain active")
