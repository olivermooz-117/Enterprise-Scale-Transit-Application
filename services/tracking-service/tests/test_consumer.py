from datetime import UTC, datetime
import json

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.consumer import distance_to_route_metres, process_position


class FakeCache:
    def __init__(self):
        self.values = {}

    def get(self, key):
        return self.values.get(key)

    def set(self, key, value, ex=None):
        self.values[key] = value


def event(event_id="e-1", sequence=1, trip_id=9, occurred_at=None):
    return {
        "event_id": event_id,
        "event_type": "gps.position.v1",
        "schema_version": 1,
        "occurred_at": (occurred_at or datetime.now(UTC)).isoformat(),
        "source": "test",
        "payload": {
            "vehicle_id": 4,
            "trip_id": trip_id,
            "route_id": 2,
            "sequence": sequence,
            "latitude": -1.28,
            "longitude": 36.82,
            "speed_kph": 25,
            "heading": 90,
            "route_path": [
                {"latitude": -1.28, "longitude": 36.82},
                {"latitude": -1.27, "longitude": 36.83},
            ],
        },
    }


def test_deviation_is_zero_on_route():
    distance = distance_to_route_metres(
        -1.28,
        36.82,
        [
            {"latitude": -1.28, "longitude": 36.82},
            {"latitude": -1.27, "longitude": 36.83},
        ],
    )
    assert distance == 0


def test_event_is_idempotent_and_cache_does_not_move_backwards():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    cache = FakeCache()

    process_position(event("e-1", 2), cache, factory)
    process_position(event("e-1", 2), cache, factory)
    process_position(event("e-2", 1), cache, factory)

    current = json.loads(cache.get("vehicle:4:position"))
    assert current["sequence"] == 2
    engine.dispose()


def test_cache_accepts_sequence_reset_for_newer_trip_but_rejects_old_trip():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    cache = FakeCache()

    process_position(
        event("old-trip", 100, trip_id=9, occurred_at=datetime(2026, 1, 1, tzinfo=UTC)),
        cache,
        factory,
    )
    process_position(
        event("new-trip", 1, trip_id=10, occurred_at=datetime(2026, 1, 2, tzinfo=UTC)),
        cache,
        factory,
    )
    process_position(
        event("late-old-trip", 101, trip_id=9, occurred_at=datetime(2026, 1, 1, 12, tzinfo=UTC)),
        cache,
        factory,
    )

    current = json.loads(cache.get("vehicle:4:position"))
    assert current["trip_id"] == 10
    assert current["sequence"] == 1
    engine.dispose()
