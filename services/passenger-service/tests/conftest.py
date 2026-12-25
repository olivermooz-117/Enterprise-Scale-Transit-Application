import os
import tempfile
from datetime import UTC, datetime, timedelta

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ["JWT_SECRET"] = "test-only-secret-that-is-long-enough"

import jwt
import pytest
from fastapi.testclient import TestClient
from app.db import Base, engine
from app.main import app
from app.references import reference_checker


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    # Stand-in for the route and fleet services: only ID 9999 is unknown.
    app.dependency_overrides[reference_checker] = lambda: (
        lambda route_id, vehicle_id, token: (
            "route_id" if route_id == 9999 else None
        )
    )
    with TestClient(app) as test_client:
        test_client.headers["Authorization"] = f"Bearer {token('admin')}"
        yield test_client
    app.dependency_overrides.clear()


def token(role="passenger"):
    return jwt.encode(
        {
            "sub": "test-user",
            "role": role,
            "exp": datetime.now(UTC) + timedelta(minutes=5),
        },
        os.environ["JWT_SECRET"],
        algorithm="HS256",
    )
