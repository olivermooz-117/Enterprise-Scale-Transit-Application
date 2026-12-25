from sqlalchemy import select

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



def test_public_signup_creates_passenger_and_returns_token(client):
    response = client.post(
        "/auth/register",
        json={"username": "new-rider", "password": "a-long-passphrase-123"},
    )
    assert response.status_code == 201, response.text
    payload = response.json()
    assert payload["token_type"] == "bearer"
    assert payload["username"] == "new-rider"
    assert payload["role"] == "passenger"
    assert payload["access_token"]

    with SessionLocal() as session:
        user = session.scalar(select(User).where(User.username == "new-rider"))
        assert user is not None
        assert user.role == "passenger"
        assert user.password_hash != "a-long-passphrase-123"


def test_public_signup_rejects_duplicate_username(client):
    body = {"username": "same-rider", "password": "a-long-passphrase-123"}
    assert client.post("/auth/register", json=body).status_code == 201
    duplicate = client.post("/auth/register", json=body)
    assert duplicate.status_code == 409


def test_public_signup_validates_username_password_and_role(client):
    short_password = client.post(
        "/auth/register",
        json={"username": "valid-name", "password": "short"},
    )
    invalid_username = client.post(
        "/auth/register",
        json={"username": "bad name", "password": "a-long-passphrase-123"},
    )
    attempted_role_escalation = client.post(
        "/auth/register",
        json={
            "username": "try-admin",
            "password": "a-long-passphrase-123",
            "role": "admin",
        },
    )
    assert short_password.status_code == 422
    assert invalid_username.status_code == 422
    assert attempted_role_escalation.status_code == 422
