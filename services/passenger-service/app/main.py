import math
import os
import threading
from contextlib import asynccontextmanager
from datetime import UTC, datetime

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import Base, SessionLocal, engine
from .events import publish_incident
from .outbox import run_outbox_worker
from .models import Incident
from .references import reference_checker
from .schemas import ArrivalRead, IncidentCreate, IncidentRead
from .security import require

ROUTE_URL = os.getenv("ROUTE_URL", "http://route-service:8000")
TRACKING_URL = os.getenv("TRACKING_URL", "http://tracking-service:8000")
reporters = [Depends(require("admin", "operator", "passenger"))]
viewers = [Depends(require("admin", "operator", "passenger"))]
staff = [Depends(require("admin", "operator"))]

@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    stop = threading.Event()
    worker = threading.Thread(
        target=run_outbox_worker,
        args=(stop,),
        daemon=True,
        name="passenger-outbox-publisher",
    )
    worker.start()
    try:
        yield
    finally:
        stop.set()
        worker.join(timeout=5)


app = FastAPI(title="Passenger and Incident Service", lifespan=lifespan)
from .observability import instrument
instrument(app, "passenger-service")


@app.get("/health")
def health():
    with engine.connect() as connection:
        connection.exec_driver_sql("SELECT 1")
    return {"status": "ok"}


def _distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    delta_p = math.radians(lat2 - lat1)
    delta_l = math.radians(lon2 - lon1)
    a = math.sin(delta_p / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(delta_l / 2) ** 2
    return 2 * radius * math.asin(min(1.0, math.sqrt(a)))



@app.get("/arrivals", response_model=list[ArrivalRead], dependencies=viewers)
def arrivals(route_id: int, stop_id: int, auth=Depends(require("admin", "operator", "passenger"))):
    headers = {"Authorization": f"Bearer {auth['_token']}"}
    timeout = httpx.Timeout(5.0, connect=2.0)
    try:
        with httpx.Client(timeout=timeout) as client:
            route_response = client.get(f"{ROUTE_URL}/routes/{route_id}", headers=headers)
            if route_response.status_code == 404:
                raise HTTPException(404, "Route not found")
            route_response.raise_for_status()
            route = route_response.json()
            if stop_id not in {item["stop_id"] for item in route["stops"]}:
                raise HTTPException(404, "Stop is not on this route")
            stop_response = client.get(f"{ROUTE_URL}/stops/{stop_id}", headers=headers)
            stop_response.raise_for_status()
            stop = stop_response.json()
            positions_response = client.get(
                f"{TRACKING_URL}/positions",
                params={"route_id": route_id, "limit": 200},
                headers=headers,
            )
            positions_response.raise_for_status()
            positions = positions_response.json()
    except HTTPException:
        raise
    except httpx.HTTPError:
        raise HTTPException(503, "A route or tracking dependency is unavailable")

    results = []
    for position in positions:
        distance = _distance_km(
            position["latitude"],
            position["longitude"],
            stop["latitude"],
            stop["longitude"],
        )
        speed = max(float(position.get("speed_kph") or 0), 8.0)
        eta = max(0, round((distance / speed) * 60))
        results.append(
            ArrivalRead(
                route_id=route_id,
                stop_id=stop_id,
                vehicle_id=position["vehicle_id"],
                trip_id=position["trip_id"],
                distance_km=round(distance, 2),
                eta_minutes=eta,
                last_updated=position["occurred_at"],
            )
        )
    return sorted(results, key=lambda item: item.eta_minutes)


@app.post("/incidents", response_model=IncidentRead, status_code=201, dependencies=reporters)
def report_incident(
    payload: IncidentCreate,
    auth=Depends(require("admin", "operator", "passenger")),
    check=Depends(reference_checker),
):
    unknown = check(payload.route_id, payload.vehicle_id, auth["_token"])
    if unknown:
        raise HTTPException(422, f"Unknown {unknown}")
    data = payload.model_dump()
    reporter = auth["sub"]
    with SessionLocal() as session:
        incident = Incident(**data, reporter=reporter, status="open")
        session.add(incident)
        session.flush()
        session.refresh(incident)
        result = IncidentRead.model_validate(incident)
        publish_incident(session, result.model_dump(mode="json"))
        session.commit()
    return result


@app.get("/incidents", response_model=list[IncidentRead])
def list_incidents(
    status: str | None = Query(default=None, pattern="^(open|resolved)$"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    auth=Depends(require("admin", "operator", "passenger")),
):
    with SessionLocal() as session:
        query = select(Incident).order_by(Incident.created_at.desc(), Incident.id.desc())
        if auth["role"] == "passenger":
            query = query.where(Incident.reporter == auth["sub"])
        if status:
            query = query.where(Incident.status == status)
        rows = session.scalars(query.limit(limit).offset(offset)).all()
        return rows


@app.patch(
    "/incidents/{incident_id}/resolve",
    response_model=IncidentRead,
    dependencies=staff,
)
def resolve_incident(incident_id: int):
    with SessionLocal() as session:
        incident = session.get(Incident, incident_id, with_for_update=True)
        if incident is None:
            raise HTTPException(404, "Incident not found")
        if incident.status == "resolved":
            raise HTTPException(409, "Incident is already resolved")
        incident.status = "resolved"
        incident.resolved_at = datetime.now(UTC)
        session.flush()
        session.refresh(incident)
        publish_incident(
            session,
            IncidentRead.model_validate(incident).model_dump(mode="json"),
            event_type="incident.resolved.v1",
        )
        session.commit()
        session.refresh(incident)
        return incident
