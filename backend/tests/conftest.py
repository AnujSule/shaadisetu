"""Shared pytest fixtures isolating each test onto its own temporary SQLite database."""

from collections.abc import Generator
from pathlib import Path

import pytest

from app.config import get_settings
from app.db import close_repository


@pytest.fixture(autouse=True)
def _isolated_sqlite_db(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[Path, None, None]:
    db_path = tmp_path / "test_shaadisetu.db"
    backup_dir = tmp_path / "backups"
    monkeypatch.setenv("SHAADISETU_STORAGE_BACKEND", "sqlite")
    monkeypatch.setenv("SHAADISETU_DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("SHAADISETU_AUTO_MIGRATE", "true")
    monkeypatch.setenv("SHAADISETU_AUTH_ENABLED", "false")
    monkeypatch.setenv("SHAADISETU_BACKUP_DIR", str(backup_dir))
    close_repository()
    get_settings.cache_clear()
    try:
        yield db_path
    finally:
        close_repository()
        get_settings.cache_clear()
