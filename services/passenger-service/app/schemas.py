from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class IncidentCreate(BaseModel):
    kind: Literal["delay", "breakdown", "safety", "accessibility", "other"]
    description: str = Field(min_length=5, max_length=2000)
    route_id: int | None = Field(default=None, gt=0)
    vehicle_id: int | None = Field(default=None, gt=0)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)


class IncidentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    description: str
    route_id: int | None
    vehicle_id: int | None
    latitude: float | None
    longitude: float | None
    reporter: str
    status: str
    created_at: datetime
    resolved_at: datetime | None


class ArrivalRead(BaseModel):
    route_id: int
    stop_id: int
    vehicle_id: int
    trip_id: int
    distance_km: float
    eta_minutes: int
    last_updated: datetime
