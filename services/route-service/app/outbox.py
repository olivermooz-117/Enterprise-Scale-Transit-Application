"""Transactional outbox for route-service events.

Business writes and outbox inserts share one database transaction. The
background publisher is at-least-once: a crash after Kafka accepts a message
but before the database marks it published can produce a duplicate. Consumers
must therefore deduplicate by event_id.
"""

import json
import logging
import os
import threading
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from sqlalchemy import DateTime, Index, Integer, JSON, String, Text, and_, or_, select, func
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base, SessionLocal

logger = logging.getLogger(__name__)
TOPIC = "transit.events.v1"
SOURCE = "route-service"
BATCH_SIZE = int(os.getenv("OUTBOX_BATCH_SIZE", "25"))
POLL_SECONDS = float(os.getenv("OUTBOX_POLL_SECONDS", "1"))
RECONNECT_SECONDS = float(os.getenv("OUTBOX_RECONNECT_SECONDS", "3"))
LEASE_SECONDS = int(os.getenv("OUTBOX_LEASE_SECONDS", "30"))


class OutboxEvent(Base):
    __tablename__ = "route_outbox_events"
    __table_args__ = (
        Index("ix_route_outbox_delivery", "published_at", "next_attempt_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)


def enqueue_event(session, event_type: str, payload: dict[str, Any]) -> OutboxEvent:
    """Add an event to the caller's transaction; do not contact Kafka here."""
    now = datetime.now(UTC)
    row = OutboxEvent(
        event_id=str(uuid4()),
        event_type=event_type,
        schema_version=1,
        occurred_at=now,
        source=SOURCE,
        payload=payload,
        next_attempt_at=now,
        attempts=0,
    )
    session.add(row)
    return row


def dispatch_pending(
    producer,
    session_factory=SessionLocal,
    model=OutboxEvent,
    batch_size: int = BATCH_SIZE,
    lease_seconds: int = LEASE_SECONDS,
) -> int:
    """Claim and attempt one batch. Returns the number of attempted events."""
    now = datetime.now(UTC)
    with session_factory() as session:
        statement = (
            select(model)
            .where(
                model.published_at.is_(None),
                model.next_attempt_at <= now,
                or_(model.locked_until.is_(None), model.locked_until < now),
            )
            .order_by(model.id)
            .limit(batch_size)
        )
        if session.get_bind().dialect.name == "postgresql":
            statement = statement.with_for_update(skip_locked=True)
        rows = session.scalars(statement).all()
        batch = []
        for row in rows:
            row.locked_until = now + timedelta(seconds=lease_seconds)
            occurred_at = row.occurred_at
            if occurred_at.tzinfo is None:
                occurred_at = occurred_at.replace(tzinfo=UTC)
            batch.append(
                (
                    row.id,
                    {
                        "event_id": row.event_id,
                        "event_type": row.event_type,
                        "schema_version": row.schema_version,
                        "occurred_at": occurred_at.isoformat(),
                        "source": row.source,
                        "payload": row.payload,
                    },
                )
            )
        if batch:
            session.commit()

    for row_id, envelope in batch:
        try:
            # Wait for broker acknowledgement before marking the row published.
            producer.send(TOPIC, value=envelope).get(timeout=10)
        except Exception as exc:
            logger.warning("Outbox publish failed for %s: %s", envelope["event_id"], exc)
            with session_factory() as session:
                row = session.get(model, row_id)
                if row is not None and row.published_at is None:
                    row.attempts += 1
                    delay = min(2 ** min(row.attempts, 8), 300)
                    row.next_attempt_at = datetime.now(UTC) + timedelta(seconds=delay)
                    row.locked_until = None
                    row.last_error = str(exc)[:1000]
                    session.commit()
        else:
            with session_factory() as session:
                row = session.get(model, row_id)
                if row is not None and row.published_at is None:
                    row.published_at = datetime.now(UTC)
                    row.locked_until = None
                    row.last_error = None
                    session.commit()
    return len(batch)


def run_outbox_worker(stop: threading.Event) -> None:
    """Run the publisher until shutdown; API writes never depend on Kafka."""
    bootstrap = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "").strip()
    if not bootstrap:
        logger.info("Kafka is not configured; outbox rows will remain queued")
        return

    from kafka import KafkaProducer

    while not stop.is_set():
        producer = None
        try:
            producer = KafkaProducer(
                bootstrap_servers=[part.strip() for part in bootstrap.split(",") if part.strip()],
                acks="all",
                retries=5,
                max_block_ms=5000,
                request_timeout_ms=10000,
                value_serializer=lambda value: json.dumps(value, default=str).encode("utf-8"),
            )
            logger.info("Route outbox publisher connected to Kafka")
            while not stop.is_set():
                attempted = dispatch_pending(producer)
                if attempted == 0:
                    stop.wait(POLL_SECONDS)
        except Exception:
            logger.exception("Route outbox publisher disconnected; reconnecting")
            stop.wait(RECONNECT_SECONDS)
        finally:
            if producer is not None:
                try:
                    producer.close(timeout=5)
                except Exception:
                    logger.exception("Could not close route outbox Kafka producer")
