from datetime import datetime

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator


class StopCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class StopRead(StopCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int


class RouteStopItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    stop_id: int
    offset_minutes: int = Field(ge=0, le=1440)


class RouteCreate(BaseModel):
    code: str = Field(min_length=1, max_length=10)
    name: str = Field(min_length=2, max_length=100)
    stops: list[RouteStopItem] = Field(min_length=2, max_length=200)

    @field_validator("stops")
    @classmethod
    def times_increase(cls, stops):
        offsets = [stop.offset_minutes for stop in stops]
        if offsets[0] != 0 or any(a >= b for a, b in zip(offsets, offsets[1:])):
            raise ValueError("offsets must start at 0 and strictly increase")
        return stops


class RouteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    stops: list[RouteStopItem]


class TripCreate(BaseModel):
    route_id: int
    vehicle_id: int
    starts_at: AwareDatetime


class TripRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    route_id: int
    vehicle_id: int
    starts_at: datetime
    ends_at: datetime
