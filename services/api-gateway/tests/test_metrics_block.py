import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.mark.parametrize(
    "path", ["metrics", "metrics/", "x/%2e%2e/metrics", "%256Detrics", "metrics%3Fa"]
)
def test_internal_metrics_are_not_proxied(path):
    response = TestClient(app).get(f"/api/fleet/{path}")
    assert response.status_code == 404
    assert response.json() == {"detail": "Not found"}
