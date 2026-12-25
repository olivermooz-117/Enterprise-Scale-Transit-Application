"""Publish simulated GPS positions for one configured route and vehicle."""

import json
import logging
import math
import os
import time
from datetime import UTC, datetime
from uuid import uuid4

import httpx
from kafka import KafkaProducer

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("gps-simulator")

FLEET_URL = os.getenv("FLEET_URL", "http://fleet-service:8000")
ROUTE_URL = os.getenv("ROUTE_URL", "http://route-service:8000")
KAFKA = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
TOPIC = "gps.positions.v1"


def _token(client: httpx.Client) -> str:
    username = os.getenv("SIMULATOR_USERNAME", "")
    password = os.getenv("SIMULATOR_PASSWORD", "")
    if not username or not password:
        raise RuntimeError("Set SIMULATOR_USERNAME and SIMULATOR_PASSWORD")
    response = client.post(
        f"{FLEET_URL}/auth/token",
        data={"username": username, "password": password},
    )
    response.raise_for_status()
    return response.json()["access_token"]


def _route_path(client: httpx.Client, headers: dict, route_id: int) -> list[dict]:
    response = client.get(f"{ROUTE_URL}/routes/{route_id}", headers=headers)
    response.raise_for_status()
    route = response.json()
    points = []
    for item in route["stops"]:
        stop_response = client.get(
            f"{ROUTE_URL}/stops/{item['stop_id']}", headers=headers
        )
        stop_response.raise_for_status()
        stop = stop_response.json()
        points.append({
            "stop_id": stop["id"],
            "latitude": stop["latitude"],
            "longitude": stop["longitude"],
            "offset_minutes": item["offset_minutes"],
        })
    if len(points) < 2:
        raise RuntimeError("The selected route must contain at least two stops")
    return points


def interpolate(a: dict, b: dict, fraction: float) -> tuple[float, float]:
    return (
        a["latitude"] + (b["latitude"] - a["latitude"]) * fraction,
        a["longitude"] + (b["longitude"] - a["longitude"]) * fraction,
    )


def main() -> None:
    route_id = int(os.getenv("SIMULATOR_ROUTE_ID", "1"))
    vehicle_id = int(os.getenv("SIMULATOR_VEHICLE_ID", "1"))
    trip_id = int(os.getenv("SIMULATOR_TRIP_ID", "1"))
    interval = max(1.0, float(os.getenv("SIMULATOR_INTERVAL_SECONDS", "5")))
    steps = max(1, int(os.getenv("SIMULATOR_STEPS_PER_LEG", "12")))
    once = os.getenv("SIMULATOR_ONCE", "false").lower() == "true"

    with httpx.Client(timeout=8) as client:
        token = _token(client)
        headers = {"Authorization": f"Bearer {token}"}
        path = _route_path(client, headers, route_id)

    producer = KafkaProducer(
        bootstrap_servers=KAFKA.split(","),
        acks="all",
        retries=5,
        value_serializer=lambda value: json.dumps(value).encode("utf-8"),
    )
    sequence = 0
    try:
        while True:
            for leg_index in range(len(path) - 1):
                start, end = path[leg_index], path[leg_index + 1]
                for step in range(steps):
                    fraction = step / steps
                    lat, lon = interpolate(start, end, fraction)
                    sequence += 1
                    envelope = {
                        "event_id": str(uuid4()),
                        "event_type": "gps.position.v1",
                        "schema_version": 1,
                        "occurred_at": datetime.now(UTC).isoformat(),
                        "source": "gps-simulator",
                        "payload": {
                            "vehicle_id": vehicle_id,
                            "trip_id": trip_id,
                            "route_id": route_id,
                            "sequence": sequence,
                            "latitude": lat,
                            "longitude": lon,
                            "speed_kph": 24.0,
                            "heading": math.degrees(math.atan2(
                                end["longitude"] - start["longitude"],
                                end["latitude"] - start["latitude"],
                            )) % 360,
                            "route_path": [
                                {"latitude": p["latitude"], "longitude": p["longitude"]}
                                for p in path
                            ],
                        },
                    }
                    producer.send(TOPIC, envelope)
                    producer.flush(timeout=5)
                    logger.info("published vehicle=%s sequence=%s", vehicle_id, sequence)
                    time.sleep(interval)
            if once:
                break
    finally:
        producer.close()


if __name__ == "__main__":
    main()
