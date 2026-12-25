import os
import threading
from datetime import UTC, datetime, timedelta

os.environ.setdefault("JWT_SECRET", "test-only-secret-that-is-long-enough")

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import consumer, main
from app.db import Base
from app.models import Position


def test_malformed_message_is_dead_lettered_and_committed(monkeypatch):
    stop = threading.Event()
    sent, commits = [], []

    class Message:
        value = b"not json"

    class Consumer:
        def __init__(self, *args, **kwargs):
            pass

        def __iter__(self):
            stop.set() if commits else None
            yield Message()

        def commit(self):
            commits.append(1)
            stop.set()

        def close(self):
            pass

    class Producer:
        def __init__(self, *args, **kwargs):
            pass

        def send(self, topic, value):
            sent.append(topic)

        def flush(self, timeout=None):
            pass

        def close(self):
            pass

    monkeypatch.setattr(consumer, "KafkaConsumer", Consumer)
    monkeypatch.setattr(consumer, "KafkaProducer", Producer)
    consumer.consume_forever(stop)

    assert sent == [consumer.DLQ_TOPIC]
    assert commits == [1]


def test_positions_keeps_quiet_vehicles_and_drops_stale_ones(monkeypatch):
    engine = create_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(main, "SessionLocal", factory)
    now = datetime.now(UTC)

    def position(number, vehicle, age_seconds):
        return Position(
            event_id=str(number),
            vehicle_id=vehicle,
            trip_id=1,
            route_id=1,
            sequence=number,
            latitude=0,
            longitude=0,
            speed_kph=1,
            heading=0,
            deviation_m=0,
            occurred_at=now - timedelta(seconds=age_seconds),
        )

    with factory() as session:
        session.add_all(position(n, 1, 60 - n / 10) for n in range(1, 201))
        session.add(position(500, 2, 120))
        session.add(position(600, 3, 3600))
        session.commit()

    rows = main.list_positions(route_id=None, limit=100)
    assert [row.vehicle_id for row in rows] == [1, 2]
    engine.dispose()
