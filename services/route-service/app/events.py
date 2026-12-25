import json
import logging
import os
from datetime import UTC, datetime
from uuid import uuid4

logger = logging.getLogger(__name__)

TOPIC = "transit.events.v1"


def publish_event(event_type: str, payload: dict) -> None:
    """Publish a best-effort event; API writes remain available during broker outages."""
    bootstrap = os.getenv("KAFKA_BOOTSTRAP_SERVERS")
    if not bootstrap:
        return
    try:
        from kafka import KafkaProducer

        producer = KafkaProducer(
            bootstrap_servers=bootstrap.split(","),
            acks="all",
            retries=3,
            value_serializer=lambda value: json.dumps(value, default=str).encode("utf-8"),
        )
        producer.send(
            TOPIC,
            {
                "event_id": str(uuid4()),
                "event_type": event_type,
                "schema_version": 1,
                "occurred_at": datetime.now(UTC).isoformat(),
                "source": "route-service",
                "payload": payload,
            },
        )
        producer.flush(timeout=3)
        producer.close(timeout=3)
    except Exception:
        logger.exception("Could not publish %s event", event_type)
