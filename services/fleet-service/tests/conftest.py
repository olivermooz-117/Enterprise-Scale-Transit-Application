import os
import tempfile

# Must be set before the app creates its engine.
os.environ["DATABASE_URL"] = os.getenv(
    "TEST_DATABASE_URL", f"sqlite:///{tempfile.mkdtemp()}/test.db"
)

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import Base, engine
from app.migrate import upgrade
from app.main import app


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    with engine.begin() as connection:
        connection.execute(text("DROP TABLE IF EXISTS fleet_alembic_version"))
    upgrade()
    with TestClient(app) as test_client:
        yield test_client
