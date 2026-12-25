import logging
import os

import httpx

ROUTE_URL = os.getenv("ROUTE_URL", "http://route-service:8000")
FLEET_URL = os.getenv("FLEET_URL", "http://fleet-service:8000")
logger = logging.getLogger(__name__)


def _missing(url: str, token: str) -> bool:
    try:
        headers = {"Authorization": f"Bearer {token}"}
        return httpx.get(url, headers=headers, timeout=3).status_code == 404
    except httpx.HTTPError:
        # A safety report must not be lost because another service is down.
        logger.warning("Could not verify %s", url)
        return False


def unknown_reference(route_id, vehicle_id, token: str) -> str | None:
    if route_id and _missing(f"{ROUTE_URL}/routes/{route_id}", token):
        return "route_id"
    if vehicle_id and _missing(f"{FLEET_URL}/vehicles/{vehicle_id}/exists", token):
        return "vehicle_id"
    return None


def reference_checker():
    return unknown_reference
