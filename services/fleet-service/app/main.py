from datetime import UTC, date, datetime

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import ratelimit
from .db import get_session
from .models import MaintenanceTask, User, Vehicle, VehicleStatus
from .schemas import (
    MaintenanceCreate,
    MaintenanceRead,
    RegisterRequest,
    StatusUpdate,
    VehicleCreate,
    VehicleRead,
)
from .security import create_token, hash_password, require, verify_password


app = FastAPI(title="Fleet Service")
from .observability import instrument
instrument(app, "fleet-service")

admin = [Depends(require("admin"))]
staff = [Depends(require("admin", "operator"))]
anyone = [Depends(require("admin", "operator", "passenger"))]
# Checked for unknown usernames so both failures take similar time.
DUMMY_HASH = hash_password("unused")


@app.get("/health")
def health(session: Session = Depends(get_session)):
    session.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.post("/auth/token")
def login(
    form: OAuth2PasswordRequestForm = Depends(),
    session: Session = Depends(get_session),
):
    wait = ratelimit.reserve(form.username)
    if wait:
        raise HTTPException(
            429, "Too many failed logins", {"Retry-After": str(wait)}
        )
    user = session.scalar(select(User).where(User.username == form.username))
    stored = user.password_hash if user else DUMMY_HASH
    if not verify_password(form.password, stored) or user is None:
        raise HTTPException(401, "Wrong username or password")
    ratelimit.clear(form.username)
    return {
        "access_token": create_token(user.username, user.role),
        "token_type": "bearer",
    }


# Names used by operations accounts, so the public cannot claim them first.
RESERVED_USERNAMES = {
    "admin",
    "administrator",
    "operator",
    "root",
    "support",
    "system",
    "transit-admin",
    "gps-simulator",
    "loadtest-operator",
}
SIGNUPS_PER_MINUTE = 20
# A tuple can never collide with a username used as a login throttle key.
SIGNUP_KEY = ("signup",)


@app.post("/auth/register", status_code=201)
def register_passenger(
    payload: RegisterRequest,
    session: Session = Depends(get_session),
):
    """Create a passenger account. Privileged roles remain admin-provisioned."""
    username = payload.username.strip()
    # Shared by all callers: the gateway does not pass client addresses on.
    wait = ratelimit.reserve(SIGNUP_KEY, SIGNUPS_PER_MINUTE, 60)
    if wait:
        raise HTTPException(
            429, "Too many sign-ups, try again soon", {"Retry-After": str(wait)}
        )
    taken = username.lower() in RESERVED_USERNAMES or session.scalar(
        select(User.id).where(func.lower(User.username) == username.lower())
    )
    if taken:
        raise HTTPException(409, "Username is already taken")
    user = User(
        username=username,
        role="passenger",
        password_hash=hash_password(payload.password),
    )
    session.add(user)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "Username is already taken")

    return {
        "access_token": create_token(user.username, user.role),
        "token_type": "bearer",
        "username": user.username,
        "role": user.role,
    }


@app.post(
    "/vehicles", response_model=VehicleRead, status_code=201, dependencies=admin
)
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


@app.get("/vehicles", response_model=list[VehicleRead], dependencies=staff)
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


@app.get(
    "/vehicles/{vehicle_id}", response_model=VehicleRead, dependencies=staff
)
def read_vehicle(vehicle_id: int, session: Session = Depends(get_session)):
    vehicle = session.get(Vehicle, vehicle_id)
    if vehicle is None:
        raise HTTPException(404, "Vehicle not found")
    return vehicle


@app.get("/vehicles/{vehicle_id}/exists", status_code=204, dependencies=anyone)
def vehicle_exists(vehicle_id: int, session: Session = Depends(get_session)):
    # Lets passengers' reports be validated without exposing fleet details.
    if session.get(Vehicle, vehicle_id) is None:
        raise HTTPException(404, "Vehicle not found")


@app.patch(
    "/vehicles/{vehicle_id}/status",
    response_model=VehicleRead,
    dependencies=staff,
)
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
    dependencies=staff,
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


@app.get(
    "/maintenance", response_model=list[MaintenanceRead], dependencies=staff
)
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


@app.post(
    "/maintenance/{task_id}/complete",
    response_model=MaintenanceRead,
    dependencies=staff,
)
def complete_maintenance(task_id: int, session: Session = Depends(get_session)):
    task = session.get(MaintenanceTask, task_id, with_for_update=True)
    if task is None:
        raise HTTPException(404, "Task not found")
    if task.completed_at:
        raise HTTPException(409, "Task already completed")
    task.completed_at = datetime.now(UTC)
    session.commit()
    return task
