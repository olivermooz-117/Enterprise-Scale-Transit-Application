"""Compatibility wrapper for durable route event creation."""

from .outbox import enqueue_event


def publish_event(session, event_type: str, payload: dict) -> None:
    """Queue the event in the caller's transaction; Kafka runs asynchronously."""
    enqueue_event(session, event_type, payload)
