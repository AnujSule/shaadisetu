"""Tests for GET /api/v1/health."""

from fastapi.testclient import TestClient

from app.main import app


def test_health_endpoint_returns_ok() -> None:
    client = TestClient(app)
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "ShaadiSetu API"
    assert payload["storage_backend"] == "memory"
    assert payload["python_version"].startswith("3.11.")
    assert "timestamp" in payload
