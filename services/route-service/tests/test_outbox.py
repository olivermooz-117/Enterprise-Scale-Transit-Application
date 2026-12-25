from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.db import SessionLocal
from app.outbox import OutboxEvent, dispatch_pending


class FakeResult:
    def get(self, timeout=None):
        return object()


class FakeProducer:
    def __init__(self, fail=False):
        self.fail = fail
        self.messages = []

    def send(self, topic, value):
        if self.fail:
            raise OSError("Kafka is unavailable")
        self.messages.append((topic, value))
        return FakeResult()


def create_route(client):
    stop_ids = []
    for name, latitude, longitude in (
        ("Central", -1.286, 36.817),
        ("Westlands", -1.267, 36.810),
    ):
        response = client.post(
            "/stops",
            json={"name": name, "latitude": latitude, "longitude": longitude},
        )
        assert response.status_code == 201, response.text
        stop_ids.append(response.json()["id"])
    response = client.post(
        "/routes",
        json={
            "code": "OUTBOX-1",
            "name": "Central - Westlands",
            "stops": [
                {"stop_id": stop_ids[0], "offset_minutes": 0},
                {"stop_id": stop_ids[1], "offset_minutes": 25},
            ],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def schedule_trip(client):
    route_id = create_route(client)
    start = datetime.now(timezone.utc) + timedelta(hours=1)
    response = client.post(
        "/trips",
        json={
            "route_id": route_id,
            "vehicle_id": 1,
            "starts_at": start.isoformat(),
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_trip_and_outbox_event_commit_together(client):
    trip = schedule_trip(client)
    with SessionLocal() as session:
        event = session.scalar(
            select(OutboxEvent).where(OutboxEvent.event_type == "trip.scheduled.v1")
        )
        assert event is not None
        assert event.payload["trip_id"] == trip["id"]
        assert event.payload["vehicle_id"] == 1
        assert event.published_at is None
        assert event.attempts == 0


def test_outbox_event_is_retried_when_kafka_is_unavailable(client):
    schedule_trip(client)
    producer = FakeProducer(fail=True)

    assert dispatch_pending(producer) == 1
    assert producer.messages == []
    with SessionLocal() as session:
        event = session.scalar(select(OutboxEvent))
        assert event.published_at is None
        assert event.attempts == 1
        assert event.last_error == "Kafka is unavailable"
        next_attempt_at = event.next_attempt_at
        if next_attempt_at.tzinfo is None:  # SQLite returns naive DateTimes.
            next_attempt_at = next_attempt_at.replace(tzinfo=timezone.utc)
        assert next_attempt_at > datetime.now(timezone.utc)
        assert event.locked_until is None


def test_outbox_event_is_marked_published_after_broker_ack(client):
    schedule_trip(client)
    producer = FakeProducer()

    assert dispatch_pending(producer) == 1
    assert len(producer.messages) == 1
    topic, envelope = producer.messages[0]
    assert topic == "transit.events.v1"
    assert envelope["event_type"] == "trip.scheduled.v1"
    assert envelope["event_id"]
    with SessionLocal() as session:
        event = session.scalar(select(OutboxEvent))
        assert event.published_at is not None
        assert event.locked_until is None
        assert event.last_error is None
