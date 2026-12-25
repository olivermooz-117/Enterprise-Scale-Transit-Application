import os

import httpx
from fastapi import FastAPI, HTTPException, Request, Response

app = FastAPI(title="Transit API Gateway")
from .observability import instrument
instrument(app, "api-gateway")

UPSTREAMS = {
    "fleet": os.getenv("FLEET_URL", "http://fleet-service:8000"),
    "routes": os.getenv("ROUTE_URL", "http://route-service:8000"),
    "tracking": os.getenv("TRACKING_URL", "http://tracking-service:8000"),
    "passenger": os.getenv("PASSENGER_URL", "http://passenger-service:8000"),
}
FORWARDED_REQUEST_HEADERS = {
    "authorization",
    "content-type",
    "accept",
    "x-request-id",
}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.api_route(
    "/api/{service}/{path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
)
@app.api_route(
    "/api/{service}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
)
async def proxy(service: str, request: Request, path: str = ""):
    upstream = UPSTREAMS.get(service)
    if upstream is None:
        raise HTTPException(404, "Unknown API service")
    url = httpx.URL(f"{upstream.rstrip('/')}/{path}")
    # Checked after httpx has decoded and normalised the path, so that forms
    # like "x/../metrics" are caught. Prometheus scrapes services directly.
    if url.path.strip("/").split("/")[-1] == "metrics":
        raise HTTPException(404, "Not found")
    headers = {
        key: value
        for key, value in request.headers.items()
        if key.lower() in FORWARDED_REQUEST_HEADERS
    }
    body = await request.body()
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(15.0, connect=3.0)) as client:
            upstream_response = await client.request(
                request.method,
                url,
                params=request.url.query,
                content=body if body else None,
                headers=headers,
            )
    except httpx.TimeoutException:
        raise HTTPException(504, "Upstream service timed out")
    except httpx.HTTPError:
        raise HTTPException(502, "Upstream service is unavailable")

    excluded = {"content-encoding", "content-length", "transfer-encoding", "connection"}
    response_headers = {
        key: value
        for key, value in upstream_response.headers.items()
        if key.lower() not in excluded
    }
    return Response(
        content=upstream_response.content,
        status_code=upstream_response.status_code,
        headers=response_headers,
    )
