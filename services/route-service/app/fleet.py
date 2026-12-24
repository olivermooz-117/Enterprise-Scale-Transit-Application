import os

import httpx
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from .security import bearer

FLEET_URL = os.getenv("FLEET_URL", "http://localhost:8001")


def vehicle_lookup(auth: HTTPAuthorizationCredentials = Depends(bearer)):
    """Returns a function that fetches a vehicle using the caller's token."""

    def lookup(vehicle_id: int) -> dict | None:
        try:
            response = httpx.get(
                f"{FLEET_URL}/vehicles/{vehicle_id}",
                headers={"Authorization": f"Bearer {auth.credentials}"},
                timeout=3,
            )
            if response.status_code == 404:
                return None
            response.raise_for_status()
        except httpx.HTTPError:
            raise HTTPException(503, "Fleet service unavailable")
        return response.json()

    return lookup
