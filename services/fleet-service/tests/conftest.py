import os
import tempfile

# Must be set before the app creates its engine.
os.environ["DATABASE_URL"] = os.getenv(
    "TEST_DATABASE_URL", f"sqlite:///{tempfile.mkdtemp()}/test.db"
)

os.environ["JWT_SECRET"] = "test-only-secret-that-is-long-enough"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import ratelimit
from app.db import Base, engine
from app.migrate import upgrade
from app.security import create_token
from app.main import app


@pytest.fixture
def client():
    ratelimit.reset()
    Base.metadata.drop_all(engine)
    with engine.begin() as connection:
        connection.execute(text("DROP TABLE IF EXISTS fleet_alembic_version"))
    upgrade()
    with TestClient(app) as test_client:
        test_client.headers["Authorization"] = (
            f"Bearer {create_token('tester', 'admin')}"
        )
        yield test_client
