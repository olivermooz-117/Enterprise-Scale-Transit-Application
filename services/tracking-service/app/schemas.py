from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class RoutePoint(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class PositionPayload(BaseModel):
    vehicle_id: int = Field(gt=0)
    trip_id: int = Field(gt=0)
    route_id: int = Field(gt=0)
    sequence: int = Field(ge=0)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    speed_kph: float = Field(ge=0, le=250)
    heading: float = Field(ge=0, lt=360)
    route_path: list[RoutePoint] = Field(default_factory=list)


class PositionEvent(BaseModel):
    event_id: str
    event_type: Literal["gps.position.v1"]
    schema_version: Literal[1]
    occurred_at: datetime
    source: str
    payload: PositionPayload


class PositionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    event_id: str
    vehicle_id: int
    trip_id: int
    route_id: int
    sequence: int
    latitude: float
    longitude: float
    speed_kph: float
    heading: float
    deviation_m: float | None
    occurred_at: datetime
