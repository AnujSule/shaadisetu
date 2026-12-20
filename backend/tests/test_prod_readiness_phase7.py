"""Phase 7 production readiness tests: settings guards, health 503, request-id logging, 500 masking."""

from fastapi import APIRouter
from fastapi.testclient import TestClient
import pytest
from pydantic import ValidationError

from app.config import Settings
from app.main import create_app


def test_prod_settings_enforce_auth_and_postgres_url() -> None:
    with pytest.raises(ValidationError):
        Settings(environment="prod", auth_enabled=False, storage_backend="sqlite")

    with pytest.raises(ValidationError):
        Settings(environment="prod", storage_backend="postgres", database_url=None)

    cfg = Settings(
        environment="prod",
        storage_backend="postgres",
        database_url="postgresql+psycopg://user:pass@rds.internal:5432/shaadisetu?sslmode=require",
        auth_enabled=True,
        session_cookie_secure=True,
    )
    assert cfg.resolved_database_url() == (
        "postgresql+psycopg://user:pass@rds.internal:5432/shaadisetu?sslmode=require"
    )


def test_request_id_header_and_masked_500_error() -> None:
    app = create_app(Settings(storage_backend="memory"))
    crash_router = APIRouter()

    @crash_router.get("/api/v1/_test-crash")
    def _crash() -> None:
        raise RuntimeError("sensitive internal stack details")

    app.include_router(crash_router)

    with TestClient(app, raise_server_exceptions=False) as client:
        resp = client.get("/api/v1/_test-crash", headers={"X-Request-ID": "req-phase7-123"})

    assert resp.status_code == 500
    assert resp.headers["X-Request-ID"] == "req-phase7-123"
    body = resp.json()
    assert body["request_id"] == "req-phase7-123"
    assert "sensitive internal stack details" not in body["detail"]


def test_health_returns_503_when_database_is_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = create_app(Settings(storage_backend="memory"))

    from app.api.v1 import health as health_mod
    from app.db import get_repository

    repo = get_repository()
    monkeypatch.setattr(repo, "ping", lambda: False)
    with TestClient(app) as client:
        resp = client.get("/api/v1/health")
    assert resp.status_code == 503
    assert resp.json()["status"] == "degraded"
    assert resp.json()["database_ready"] is False
    assert health_mod is not None
