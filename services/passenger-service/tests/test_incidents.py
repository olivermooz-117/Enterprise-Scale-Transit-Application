from app.security import SECRET
import jwt
from datetime import UTC, datetime, timedelta


def bearer(role):
    token = jwt.encode(
        {"sub": "passenger-1", "role": role, "exp": datetime.now(UTC) + timedelta(minutes=5)},
        SECRET,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


def test_passenger_can_report_and_view_incident(client):
    response = client.post(
        "/incidents",
        headers=bearer("passenger"),
        json={"kind": "delay", "description": "Bus is delayed near the station", "route_id": 3},
    )
    assert response.status_code == 201
    assert response.json()["reporter"] == "passenger-1"
    assert client.get("/incidents", headers=bearer("passenger")).status_code == 200


def test_passenger_cannot_resolve_incident(client):
    created = client.post(
        "/incidents",
        json={"kind": "other", "description": "A reported service issue"},
    ).json()
    response = client.patch(
        f"/incidents/{created['id']}/resolve",
        headers=bearer("passenger"),
    )
    assert response.status_code == 403


def test_operator_can_resolve_incident_once(client):
    created = client.post(
        "/incidents",
        json={"kind": "breakdown", "description": "Vehicle stopped on route"},
    ).json()
    url = f"/incidents/{created['id']}/resolve"
    assert client.patch(url, headers=bearer("operator")).status_code == 200
    assert client.patch(url, headers=bearer("operator")).status_code == 409
