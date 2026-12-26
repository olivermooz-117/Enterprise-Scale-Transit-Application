import threading
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import get_session
from .events import publish_event
from .outbox import run_outbox_worker
from .fleet import vehicle_lookup
from .models import Route, RouteStop, Stop, Trip
from .schemas import (
    RouteCreate,
    RouteRead,
    StopCreate,
    StopRead,
    TripCreate,
    TripRead,
)
from .security import require

@asynccontextmanager
async def lifespan(app: FastAPI):
    stop = threading.Event()
    worker = threading.Thread(
        target=run_outbox_worker,
        args=(stop,),
        daemon=True,
        name="route-outbox-publisher",
    )
    worker.start()
    try:
        yield
    finally:
        stop.set()
        worker.join(timeout=5)


app = FastAPI(title="Route Service", lifespan=lifespan)
from .observability import instrument
instrument(app, "route-service")

admin = [Depends(require("admin"))]
staff = [Depends(require("admin", "operator"))]
anyone = [Depends(require("admin", "operator", "passenger"))]


@app.get("/health")
def health(session: Session = Depends(get_session)):
    session.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.post("/stops", response_model=StopRead, status_code=201, dependencies=admin)
def create_stop(payload: StopCreate, session: Session = Depends(get_session)):
    stop = Stop(**payload.model_dump())
    session.add(stop)
    session.commit()
    return stop


@app.get("/stops/{stop_id}", response_model=StopRead, dependencies=anyone)
def read_stop(stop_id: int, session: Session = Depends(get_session)):
    stop = session.get(Stop, stop_id)
    if stop is None:
        raise HTTPException(404, "Stop not found")
    return stop


@app.post("/routes", response_model=RouteRead, status_code=201, dependencies=admin)
def create_route(payload: RouteCreate, session: Session = Depends(get_session)):
    for item in payload.stops:
        if session.get(Stop, item.stop_id) is None:
            raise HTTPException(422, f"Unknown stop {item.stop_id}")
    route = Route(
        code=payload.code,
        name=payload.name,
        stops=[
            RouteStop(position=position, **item.model_dump())
            for position, item in enumerate(payload.stops)
        ],
    )
    session.add(route)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "Route code already exists")
    return route


@app.get("/routes/{route_id}", response_model=RouteRead, dependencies=anyone)
def read_route(route_id: int, session: Session = Depends(get_session)):
    route = session.get(Route, route_id)
    if route is None:
        raise HTTPException(404, "Route not found")
    return route


@app.post("/trips", response_model=TripRead, status_code=201, dependencies=staff)
def schedule_trip(
    payload: TripCreate,
    session: Session = Depends(get_session),
    lookup=Depends(vehicle_lookup),
):
    route = session.get(Route, payload.route_id)
    if route is None:
        raise HTTPException(404, "Route not found")
    vehicle = lookup(payload.vehicle_id)
    if vehicle is None:
        raise HTTPException(404, "Vehicle not found")
    if vehicle["status"] in ("maintenance", "retired"):
        raise HTTPException(409, f"Vehicle is {vehicle['status']}")

    starts_at = payload.starts_at.astimezone(UTC)
    ends_at = starts_at + timedelta(minutes=route.stops[-1].offset_minutes)
    clash = session.scalar(
        select(Trip.id)
        .where(
            Trip.vehicle_id == payload.vehicle_id,
            Trip.starts_at < ends_at,
            Trip.ends_at > starts_at,
        )
        .limit(1)
    )
    if clash:
        raise HTTPException(409, f"Vehicle already booked on trip {clash}")
    trip = Trip(
        route_id=route.id,
        vehicle_id=payload.vehicle_id,
        starts_at=starts_at,
        ends_at=ends_at,
    )
    session.add(trip)
    try:
        # Flush to obtain the generated trip ID, then insert the event before
        # committing either row. A failed trip insert cannot leave an event.
        session.flush()
        publish_event(
            session,
            "trip.scheduled.v1",
            {
                "trip_id": trip.id,
                "route_id": trip.route_id,
                "vehicle_id": trip.vehicle_id,
                "starts_at": trip.starts_at.isoformat(),
                "ends_at": trip.ends_at.isoformat(),
            },
        )
        session.commit()
        session.refresh(trip)
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "Vehicle already booked for that time")
    return trip


@app.get("/trips", response_model=list[TripRead], dependencies=anyone)
def list_trips(
    route_id: int | None = None,
    upcoming: bool = False,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    session: Session = Depends(get_session),
):
    query = select(Trip).order_by(Trip.starts_at, Trip.id)
    if upcoming:
        # Filter before paging, or old trips fill the first page.
        query = query.where(Trip.ends_at > datetime.now(UTC))
    if route_id is not None:
        query = query.where(Trip.route_id == route_id)
    return session.scalars(query.limit(limit).offset(offset)).all()
