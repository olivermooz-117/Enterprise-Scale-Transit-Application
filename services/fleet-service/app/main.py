from datetime import UTC, date, datetime

from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import get_session
from .models import MaintenanceTask, Vehicle, VehicleStatus
from .schemas import (
    MaintenanceCreate,
    MaintenanceRead,
    StatusUpdate,
    VehicleCreate,
    VehicleRead,
)


app = FastAPI(title="Fleet Service")


@app.get("/health")
def health(session: Session = Depends(get_session)):
    session.execute(text("SELECT 1"))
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


@app.post(
    "/vehicles/{vehicle_id}/maintenance",
    response_model=MaintenanceRead,
    status_code=201,
)
def schedule_maintenance(
    vehicle_id: int,
    payload: MaintenanceCreate,
    session: Session = Depends(get_session),
):
    vehicle = session.get(Vehicle, vehicle_id)
    if vehicle is None:
        raise HTTPException(404, "Vehicle not found")
    if vehicle.status == VehicleStatus.RETIRED:
        raise HTTPException(409, "Cannot schedule work on a retired vehicle")
    task = MaintenanceTask(vehicle_id=vehicle_id, **payload.model_dump())
    session.add(task)
    session.commit()
    return task


@app.get("/maintenance", response_model=list[MaintenanceRead])
def open_maintenance(
    due_before: date | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    session: Session = Depends(get_session),
):
    query = (
        select(MaintenanceTask)
        .where(MaintenanceTask.completed_at.is_(None))
        .order_by(MaintenanceTask.due_on, MaintenanceTask.id)
        .limit(limit)
        .offset(offset)
    )
    if due_before:
        query = query.where(MaintenanceTask.due_on <= due_before)
    return session.scalars(query).all()


@app.post("/maintenance/{task_id}/complete", response_model=MaintenanceRead)
def complete_maintenance(task_id: int, session: Session = Depends(get_session)):
    task = session.get(MaintenanceTask, task_id, with_for_update=True)
    if task is None:
        raise HTTPException(404, "Task not found")
    if task.completed_at:
        raise HTTPException(409, "Task already completed")
    task.completed_at = datetime.now(UTC)
    session.commit()
    return task
