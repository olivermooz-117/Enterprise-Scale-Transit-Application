from datetime import datetime, timezone

from sqlalchemy import select

from app.outbox import OutboxEvent, dispatch_pending
from app.db import SessionLocal
from app.security import SECRET
import jwt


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


def admin_headers():
    token = jwt.encode(
        {"sub": "outbox-admin", "role": "admin", "exp": datetime.now(timezone.utc).timestamp() + 300},
        SECRET,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


def test_report_and_resolution_events_commit_with_incident(client):
    headers = admin_headers()
    created = client.post(
        "/incidents",
        headers=headers,
        json={"kind": "breakdown", "description": "Bus stopped near the station"},
    )
    assert created.status_code == 201, created.text
    incident_id = created.json()["id"]

    resolved = client.patch(f"/incidents/{incident_id}/resolve", headers=headers)
    assert resolved.status_code == 200, resolved.text

    with SessionLocal() as session:
        events = session.scalars(
            select(OutboxEvent).order_by(OutboxEvent.id)
        ).all()
        assert [event.event_type for event in events] == [
            "incident.reported.v1",
            "incident.resolved.v1",
        ]
        assert all(event.payload["id"] == incident_id for event in events)
        assert all(event.published_at is None for event in events)


def test_incident_event_remains_queued_when_kafka_is_down(client):
    created = client.post(
        "/incidents",
        headers=admin_headers(),
        json={"kind": "delay", "description": "Unexpected traffic delay"},
    )
    assert created.status_code == 201

    producer = FakeProducer(fail=True)
    assert dispatch_pending(producer) == 1

    with SessionLocal() as session:
        event = session.scalar(select(OutboxEvent))
        assert event.published_at is None
        assert event.attempts == 1
        assert event.last_error == "Kafka is unavailable"


def test_incident_event_is_marked_published_after_broker_ack(client):
    created = client.post(
        "/incidents",
        headers=admin_headers(),
        json={"kind": "safety", "description": "Hazard reported at the stop"},
    )
    assert created.status_code == 201

    producer = FakeProducer()
    assert dispatch_pending(producer) == 1
    assert len(producer.messages) == 1
    topic, envelope = producer.messages[0]
    assert topic == "transit.events.v1"
    assert envelope["event_type"] == "incident.reported.v1"

    with SessionLocal() as session:
        event = session.scalar(select(OutboxEvent))
        assert event.published_at is not None
