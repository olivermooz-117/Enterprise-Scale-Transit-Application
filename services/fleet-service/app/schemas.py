from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .models import VehicleStatus


class VehicleCreate(BaseModel):
    registration: str = Field(
        min_length=3, max_length=16, pattern=r"^[A-Z0-9]+$"
    )
    capacity: int = Field(gt=0, le=300)

    @field_validator("registration", mode="before")
    @classmethod
    def normalise(cls, value):
        # "kda 123a" and "KDA123A" are the same vehicle.
        if isinstance(value, str):
            return "".join(value.split()).upper()
        return value


class StatusUpdate(BaseModel):
    status: VehicleStatus


class VehicleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    registration: str
    capacity: int
    status: VehicleStatus
    created_at: datetime


class MaintenanceCreate(BaseModel):
    description: str = Field(min_length=3, max_length=200)
    due_on: date


class MaintenanceRead(MaintenanceCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    vehicle_id: int
    completed_at: datetime | None


class RegisterRequest(BaseModel):
    """Public self-registration; the server always assigns passenger role."""

    model_config = ConfigDict(extra="forbid")

    username: str = Field(
        min_length=3,
        max_length=50,
        pattern=r"^[A-Za-z0-9_.-]+$",
    )
    password: str = Field(min_length=12, max_length=128)
