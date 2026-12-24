import os
import tempfile

# Must be set before the app creates its engine.
os.environ["DATABASE_URL"] = os.getenv(
    "TEST_DATABASE_URL", f"sqlite:///{tempfile.mkdtemp()}/test.db"
)
os.environ["JWT_SECRET"] = "test-only-secret-that-is-long-enough"

from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import Base, engine
from app.fleet import vehicle_lookup
from app.main import app
from app.migrate import upgrade

# Stand-in for the fleet service.
VEHICLES = {1: {"status": "available"}, 2: {"status": "maintenance"}}


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    with engine.begin() as connection:
        connection.execute(text("DROP TABLE IF EXISTS route_alembic_version"))
    upgrade()
    app.dependency_overrides[vehicle_lookup] = lambda: VEHICLES.get
    claims = {
        "sub": "tester",
        "role": "admin",
        "exp": datetime.now(UTC) + timedelta(minutes=5),
    }
    token = jwt.encode(claims, os.environ["JWT_SECRET"], algorithm="HS256")
    with TestClient(app) as test_client:
        test_client.headers["Authorization"] = f"Bearer {token}"
        yield test_client
    app.dependency_overrides.clear()
