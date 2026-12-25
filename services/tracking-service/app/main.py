import json
import threading
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

from fastapi import Depends, FastAPI, HTTPException, Query
from redis import Redis
from sqlalchemy import func, select, text

from .consumer import consume_forever
from .db import Base, SessionLocal, engine
from .models import Position
from .schemas import PositionRead
from .security import require

import os

REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
POSITION_MAX_AGE = timedelta(
    seconds=int(os.getenv("POSITION_MAX_AGE_SECONDS", "300"))
)
stop_consumer = threading.Event()
consumer_thread: threading.Thread | None = None
viewer = [Depends(require("admin", "operator", "passenger"))]


@asynccontextmanager
async def lifespan(app: FastAPI):
    global consumer_thread
    Base.metadata.create_all(engine)
    stop_consumer.clear()
    consumer_thread = threading.Thread(
        target=consume_forever, args=(stop_consumer,), daemon=True
    )
    consumer_thread.start()
    yield
    stop_consumer.set()
    if consumer_thread:
        consumer_thread.join(timeout=5)


app = FastAPI(title="Tracking Service", lifespan=lifespan)
from .observability import instrument
instrument(app, "tracking-service")


@app.get("/health")
def health():
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    cache = Redis.from_url(REDIS_URL, decode_responses=True)
    cache.ping()
    return {"status": "ok"}


@app.get("/positions", response_model=list[PositionRead], dependencies=viewer)
def list_positions(
    route_id: int | None = None,
    limit: int = Query(100, ge=1, le=500),
):
    # Rank inside the database so one busy vehicle cannot push others out of
    # the result, and ignore vehicles that have stopped reporting.
    ranked = (
        select(
            Position.event_id,
            func.row_number()
            .over(
                partition_by=Position.vehicle_id,
                order_by=(Position.occurred_at.desc(), Position.sequence.desc()),
            )
            .label("rank"),
        )
        .where(Position.occurred_at >= datetime.now(UTC) - POSITION_MAX_AGE)
        .subquery()
    )
    query = (
        select(Position)
        .join(ranked, ranked.c.event_id == Position.event_id)
        .where(ranked.c.rank == 1)
        .order_by(Position.occurred_at.desc())
        .limit(limit)
    )
    if route_id is not None:
        query = query.where(Position.route_id == route_id)
    with SessionLocal() as session:
        return session.scalars(query).all()


@app.get(
    "/positions/{vehicle_id}",
    response_model=PositionRead,
    dependencies=viewer,
)
def current_position(vehicle_id: int):
    cache = Redis.from_url(REDIS_URL, decode_responses=True)
    try:
        value = cache.get(f"vehicle:{vehicle_id}:position")
        if value:
            return json.loads(value)
    except Exception:
        # The durable database remains the fallback if Redis is unavailable.
        pass
    with SessionLocal() as session:
        row = session.scalar(
            select(Position)
            .where(Position.vehicle_id == vehicle_id)
            .order_by(Position.occurred_at.desc(), Position.sequence.desc())
            .limit(1)
        )
        if row is None:
            raise HTTPException(404, "No position received for this vehicle")
        return row
