"""Compatibility wrapper for durable incident event creation."""

from .outbox import enqueue_event


def publish_incident(
    session,
    event: dict,
    event_type: str = "incident.reported.v1",
) -> None:
    """Queue an incident event in the same transaction as its state change."""
    enqueue_event(session, event_type, event)
