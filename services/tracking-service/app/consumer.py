"""Kafka ingestion with database idempotency, bounded retries and a dead-letter topic."""

import json
import logging
import os
import threading
import time
from datetime import UTC, datetime
from math import cos, hypot
from typing import Any

from kafka import KafkaConsumer, KafkaProducer
from redis import Redis
from sqlalchemy.exc import IntegrityError

from .db import SessionLocal
from .models import Position
from .schemas import PositionEvent

logger = logging.getLogger(__name__)
POSITION_TOPIC = "gps.positions.v1"
DLQ_TOPIC = "gps.positions.dlq.v1"
DEVIATION_THRESHOLD_METRES = float(os.getenv("DEVIATION_THRESHOLD_METRES", "200"))
REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")


def distance_to_route_metres(lat: float, lon: float, path: list[dict]) -> float | None:
    """Approximate point-to-polyline distance using a local equirectangular projection."""
    if len(path) < 2:
        return None
    scale_y = 111_320.0
    scale_x = 111_320.0 * cos(lat * 3.141592653589793 / 180.0)
    px, py = lon * scale_x, lat * scale_y
    best = float("inf")
    for a, b in zip(path, path[1:]):
        ax, ay = a["longitude"] * scale_x, a["latitude"] * scale_y
        bx, by = b["longitude"] * scale_x, b["latitude"] * scale_y
        dx, dy = bx - ax, by - ay
        denom = dx * dx + dy * dy
        t = 0.0 if denom == 0 else max(0.0, min(1.0, ((px-ax)*dx + (py-ay)*dy) / denom))
        best = min(best, hypot(px - (ax + t * dx), py - (ay + t * dy)))
    return round(best, 1)


def _cache_position(cache: Any, row: Position) -> None:
    key = f"vehicle:{row.vehicle_id}:position"
    existing = cache.get(key)
    if existing:
        if isinstance(existing, bytes):
            existing = existing.decode("utf-8")
        previous = json.loads(existing)
        previous_time = datetime.fromisoformat(previous["occurred_at"])
        current_time = row.occurred_at
        if previous_time.tzinfo is None:
            previous_time = previous_time.replace(tzinfo=UTC)
        if current_time.tzinfo is None:
            current_time = current_time.replace(tzinfo=UTC)
        previous_trip = int(previous.get("trip_id", -1))
        if previous_trip == row.trip_id and int(previous.get("sequence", -1)) >= row.sequence:
            return
        if previous_trip != row.trip_id and previous_time >= current_time:
            return
    value = {
        "event_id": row.event_id,
        "vehicle_id": row.vehicle_id,
        "trip_id": row.trip_id,
        "route_id": row.route_id,
        "sequence": row.sequence,
        "latitude": row.latitude,
        "longitude": row.longitude,
        "speed_kph": row.speed_kph,
        "heading": row.heading,
        "deviation_m": row.deviation_m,
        "occurred_at": row.occurred_at.isoformat(),
    }
    cache.set(key, json.dumps(value), ex=3600)


def process_position(event: dict, cache: Any, session_factory=SessionLocal) -> dict:
    parsed = PositionEvent.model_validate(event)
    payload = parsed.payload
    deviation = distance_to_route_metres(
        payload.latitude,
        payload.longitude,
        [point.model_dump() for point in payload.route_path],
    )
    row = Position(
        event_id=parsed.event_id,
        vehicle_id=payload.vehicle_id,
        trip_id=payload.trip_id,
        route_id=payload.route_id,
        sequence=payload.sequence,
        latitude=payload.latitude,
        longitude=payload.longitude,
        speed_kph=payload.speed_kph,
        heading=payload.heading,
        deviation_m=deviation,
        occurred_at=parsed.occurred_at.astimezone(UTC),
    )
    with session_factory() as session:
        if session.get(Position, parsed.event_id) is None:
            session.add(row)
            try:
                session.commit()
            except IntegrityError:
                # Another worker may have inserted this exact event concurrently.
                session.rollback()
        persisted = session.get(Position, parsed.event_id)
        if persisted is None:
            raise RuntimeError("Position was not persisted")

    _cache_position(cache, persisted)
    return {
        "event_id": persisted.event_id,
        "vehicle_id": persisted.vehicle_id,
        "deviation_m": persisted.deviation_m,
        "deviation": (
            persisted.deviation_m is not None
            and persisted.deviation_m > DEVIATION_THRESHOLD_METRES
        ),
    }


CONSUMER_CONFIG = {
    "group_id": "tracking-service-v1",
    "enable_auto_commit": False,
    "auto_offset_reset": "latest",
    "consumer_timeout_ms": 1000,
    # kafka-python refuses to start unless the request timeout is the larger one.
    "session_timeout_ms": 10000,
    "request_timeout_ms": 30000,
    "api_version_auto_timeout_ms": 5000,
}


def _publish_dlq(producer: KafkaProducer, raw: bytes, error: Exception) -> None:
    producer.send(
        DLQ_TOPIC,
        {
            "failed_at": time.time(),
            "error": str(error)[:1000],
            "raw_event": raw.decode("utf-8", errors="replace"),
        },
    )
    producer.flush(timeout=5)


def consume_forever(stop: threading.Event) -> None:
    bootstrap = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092").split(",")
    while not stop.is_set():
        consumer = None
        producer = None
        try:
            consumer = KafkaConsumer(
                POSITION_TOPIC,
                bootstrap_servers=bootstrap,
                **CONSUMER_CONFIG,
            )
            producer = KafkaProducer(
                bootstrap_servers=bootstrap,
                acks="all",
                retries=3,
                value_serializer=lambda value: json.dumps(value).encode("utf-8"),
            )
            logger.info("GPS consumer connected")
            while not stop.is_set():
                for message in consumer:
                    if stop.is_set():
                        break
                    try:
                        event = json.loads(message.value.decode("utf-8"))
                        PositionEvent.model_validate(event)
                    except ValueError as exc:
                        # Retrying cannot fix a malformed event, and leaving it
                        # uncommitted would block every message behind it.
                        _publish_dlq(producer, message.value, exc)
                        consumer.commit()
                        continue
                    last_error = None
                    for attempt in range(5):
                        try:
                            cache = Redis.from_url(REDIS_URL, decode_responses=True)
                            outcome = process_position(event, cache)
                            if outcome["deviation"]:
                                producer.send(
                                    "transit.events.v1",
                                    {
                                        "event_id": f"{outcome['event_id']}:deviation",
                                        "event_type": "vehicle.deviation.v1",
                                        "schema_version": 1,
                                        "occurred_at": event["occurred_at"],
                                        "source": "tracking-service",
                                        "payload": outcome,
                                    },
                                )
                                producer.flush(timeout=5)
                            last_error = None
                            break
                        except Exception as exc:
                            last_error = exc
                            logger.exception("GPS event processing failed (attempt %s)", attempt + 1)
                            time.sleep(min(2 ** attempt, 15))
                    if last_error is not None:
                        _publish_dlq(producer, message.value, last_error)
                    consumer.commit()
        except Exception:
            logger.exception("GPS consumer disconnected; reconnecting")
            stop.wait(3)
        finally:
            if consumer is not None:
                consumer.close()
            if producer is not None:
                producer.close()
