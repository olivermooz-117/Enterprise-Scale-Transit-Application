from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .models import VehicleStatus


class VehicleCreate(BaseModel):
    registration: str = Field(min_length=3, max_length=16)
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
