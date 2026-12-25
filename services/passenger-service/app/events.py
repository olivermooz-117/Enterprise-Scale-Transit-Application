import json
import logging
import os
from datetime import UTC, datetime
from uuid import uuid4

logger = logging.getLogger(__name__)


def publish_incident(event: dict) -> None:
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
            "transit.events.v1",
            {
                "event_id": str(uuid4()),
                "event_type": "incident.reported.v1",
                "schema_version": 1,
                "occurred_at": datetime.now(UTC).isoformat(),
                "source": "passenger-service",
                "payload": event,
            },
        )
        producer.flush(timeout=3)
        producer.close(timeout=3)
    except Exception:
        logger.exception("Could not publish incident event")
