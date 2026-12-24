from app.db import SessionLocal
from app.models import User
from app.security import create_token, hash_password


def bearer(role):
    return {"Authorization": f"Bearer {create_token('someone', role)}"}


def test_login_returns_a_token(client):
    with SessionLocal() as session:
        password_hash = hash_password("correct horse battery")
        session.add(User(username="amina", role="operator", password_hash=password_hash))
        session.commit()

    good = {"username": "amina", "password": "correct horse battery"}
    assert client.post("/auth/token", data=good).status_code == 200
    bad = good | {"password": "wrong"}
    assert client.post("/auth/token", data=bad).status_code == 401
    unknown = good | {"username": "nobody"}
    assert client.post("/auth/token", data=unknown).status_code == 401


def test_missing_or_forged_token_is_rejected(client):
    del client.headers["Authorization"]
    assert client.get("/vehicles").status_code == 401
    forged = {"Authorization": "Bearer not-a-token"}
    assert client.get("/vehicles", headers=forged).status_code == 401


def test_roles_are_enforced(client):
    body = {"registration": "KDA123A", "capacity": 33}
    operator = bearer("operator")
    assert client.post("/vehicles", json=body, headers=operator).status_code == 403
    assert client.get("/vehicles", headers=operator).status_code == 200
    assert client.get("/vehicles", headers=bearer("passenger")).status_code == 403
