from datetime import UTC, datetime, timedelta

import httpx
import jwt

from app import references
from app.security import SECRET


def bearer(user, role="passenger"):
    claims = {"sub": user, "role": role, "exp": datetime.now(UTC) + timedelta(minutes=5)}
    return {"Authorization": f"Bearer {jwt.encode(claims, SECRET, algorithm='HS256')}"}


def report(client, user, **extra):
    body = {"kind": "safety", "description": "A private safety report", **extra}
    return client.post("/incidents", headers=bearer(user), json=body)


def test_passengers_see_only_their_own_reports(client):
    report(client, "amina")

    def seen(user, role="passenger"):
        rows = client.get("/incidents", headers=bearer(user, role)).json()
        return [row["reporter"] for row in rows]

    assert seen("amina") == ["amina"]
    assert seen("brian") == []
    assert seen("olive", "operator") == ["amina"]


def test_unknown_route_is_rejected(client):
    assert report(client, "amina", route_id=9999).status_code == 422


def test_only_a_definite_404_counts_as_unknown(monkeypatch):
    monkeypatch.setattr(references.httpx, "get", lambda *a, **k: httpx.Response(404))
    assert references.unknown_reference(None, 5, "token") == "vehicle_id"

    def down(*args, **kwargs):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(references.httpx, "get", down)
    assert references.unknown_reference(1, 5, "token") is None
