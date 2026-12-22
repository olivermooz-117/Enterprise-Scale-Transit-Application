from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import Base, engine, get_session
from .models import Vehicle, VehicleStatus
from .schemas import StatusUpdate, VehicleCreate, VehicleRead


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Replaced by Alembic migrations before the schema first changes.
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Fleet Service", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/vehicles", response_model=VehicleRead, status_code=201)
def register_vehicle(payload: VehicleCreate, session: Session = Depends(get_session)):
    vehicle = Vehicle(**payload.model_dump())
    session.add(vehicle)
    try:
        # The unique constraint, not a prior SELECT, guards against races.
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "Registration already exists")
    return vehicle


@app.get("/vehicles", response_model=list[VehicleRead])
def list_vehicles(
    status: VehicleStatus | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    session: Session = Depends(get_session),
):
    query = select(Vehicle).order_by(Vehicle.id).limit(limit).offset(offset)
    if status:
        query = query.where(Vehicle.status == status)
    return session.scalars(query).all()


@app.patch("/vehicles/{vehicle_id}/status", response_model=VehicleRead)
def update_status(
    vehicle_id: int, payload: StatusUpdate, session: Session = Depends(get_session)
):
    # Row lock so concurrent updates cannot revive a retired vehicle.
    vehicle = session.get(Vehicle, vehicle_id, with_for_update=True)
    if vehicle is None:
        raise HTTPException(404, "Vehicle not found")
    if vehicle.status == VehicleStatus.RETIRED:
        raise HTTPException(409, "A retired vehicle cannot change status")
    vehicle.status = payload.status
    session.commit()
    return vehicle
