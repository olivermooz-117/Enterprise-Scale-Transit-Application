from datetime import datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from app.db import SessionLocal, engine
from app.models import Trip


def make_route(client, offsets=(0, 45)):
    stops = []
    for offset in offsets:
        body = {"name": "Stop", "latitude": -1.28, "longitude": 36.82}
        stop_id = client.post("/stops", json=body).json()["id"]
        stops.append({"stop_id": stop_id, "offset_minutes": offset})
    return client.post(
        "/routes", json={"code": "46", "name": "CBD - Kawangware", "stops": stops}
    )


def book(client, route_id, time, vehicle_id=1):
    body = {
        "route_id": route_id,
        "vehicle_id": vehicle_id,
        "starts_at": f"2027-01-04T{time}:00+03:00",
    }
    return client.post("/trips", json=body)


def test_overlapping_trips_are_rejected(client):
    route = make_route(client).json()["id"]
    assert book(client, route, "08:00").status_code == 201
    assert book(client, route, "08:30").status_code == 409
    # Back to back is fine: the first trip ends at 08:45.
    assert book(client, route, "08:45").status_code == 201


def test_unavailable_vehicles_are_rejected(client):
    route = make_route(client).json()["id"]
    assert book(client, route, "08:00", vehicle_id=2).status_code == 409
    assert book(client, route, "08:00", vehicle_id=99).status_code == 404


def test_stop_times_must_increase(client):
    assert make_route(client, offsets=(0, 0)).status_code == 422


@pytest.mark.skipif(
    engine.dialect.name != "postgresql", reason="needs an exclusion constraint"
)
def test_database_refuses_double_booking(client):
    route = make_route(client).json()["id"]
    start = datetime.fromisoformat("2027-01-04T08:00:00+03:00")
    with SessionLocal() as session:
        for _ in range(2):
            session.add(
                Trip(
                    route_id=route,
                    vehicle_id=1,
                    starts_at=start,
                    ends_at=start + timedelta(minutes=45),
                )
            )
        with pytest.raises(IntegrityError):
            session.commit()
