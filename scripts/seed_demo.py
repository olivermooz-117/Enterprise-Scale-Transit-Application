"""Create a small, repeatable demo route, vehicle and trip using the API.

Create the admin account first with `python -m app.create_user transit-admin admin`,
then set TRANSIT_USERNAME and TRANSIT_PASSWORD in the shell before running this file.
"""

import os
import sys
from datetime import UTC, datetime, timedelta

import httpx

BASE = os.getenv("TRANSIT_API_URL", "http://localhost:8080")


def main():
    username = os.getenv("TRANSIT_USERNAME")
    password = os.getenv("TRANSIT_PASSWORD")
    if not username or not password:
        sys.exit("Set TRANSIT_USERNAME and TRANSIT_PASSWORD first")

    with httpx.Client(base_url=BASE, timeout=10) as client:
        login = client.post(
            "/api/fleet/auth/token",
            data={"username": username, "password": password},
        )
        login.raise_for_status()
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        vehicle = client.post(
            "/api/fleet/vehicles",
            headers=headers,
            json={"registration": "DEMO001", "capacity": 42},
        )
        vehicle.raise_for_status()
        vehicle_id = vehicle.json()["id"]

        coordinates = [
            ("Demo CBD", -1.2833, 36.8167, 0),
            ("Demo Museum", -1.2764, 36.8172, 12),
            ("Demo Park", -1.2698, 36.8219, 24),
        ]
        stops = []
        for name, lat, lon, offset in coordinates:
            response = client.post(
                "/api/routes/stops",
                headers=headers,
                json={"name": name, "latitude": lat, "longitude": lon},
            )
            response.raise_for_status()
            stops.append({"stop_id": response.json()["id"], "offset_minutes": offset})

        route = client.post(
            "/api/routes/routes",
            headers=headers,
            json={"code": "DEMO1", "name": "Demo CBD - Park", "stops": stops},
        )
        route.raise_for_status()
        route_id = route.json()["id"]

        trip = client.post(
            "/api/routes/trips",
            headers=headers,
            json={
                "route_id": route_id,
                "vehicle_id": vehicle_id,
                "starts_at": (datetime.now(UTC) + timedelta(minutes=10)).isoformat(),
            },
        )
        trip.raise_for_status()

    print(f"Created vehicle_id={vehicle_id}, route_id={route_id}, trip_id={trip.json()['id']}")
    print("Set SIMULATOR_VEHICLE_ID, SIMULATOR_ROUTE_ID and SIMULATOR_TRIP_ID in .env.")
    print("Set SIMULATOR_USERNAME/PASSWORD to the operator/admin credentials you used.")


if __name__ == "__main__":
    main()
