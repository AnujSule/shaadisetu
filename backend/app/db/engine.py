"""SQLAlchemy engine factory and Alembic migration helpers."""

from pathlib import Path
import threading
from typing import Optional

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.pool import StaticPool

BACKEND_DIR = Path(__file__).resolve().parents[2]
ALEMBIC_INI_PATH = BACKEND_DIR / "alembic.ini"
_MIGRATION_LOCK = threading.Lock()


def is_sqlite_url(database_url: str) -> bool:
    return make_url(database_url).drivername.startswith("sqlite")


def sqlite_file_path(database_url: str) -> Optional[Path]:
    """Return the local filesystem Path for a file-backed SQLite URL, or None for :memory:."""
    url = make_url(database_url)
    if not url.drivername.startswith("sqlite"):
        return None
    db = url.database
    if not db or db == ":memory:":
        return None
    return Path(db)


def build_engine(
    database_url: str,
    *,
    sqlite_busy_timeout_ms: int = 5000,
    pool_size: int = 5,
    max_overflow: int = 10,
) -> Engine:
    """Create a properly configured SQLAlchemy Engine for SQLite or PostgreSQL."""
    if is_sqlite_url(database_url):
        db_path = sqlite_file_path(database_url)
        if db_path is not None:
            db_path.parent.mkdir(parents=True, exist_ok=True)
            engine = create_engine(
                database_url,
                connect_args={
                    "check_same_thread": False,
                    "timeout": sqlite_busy_timeout_ms / 1000.0,
                },
                future=True,
                pool_pre_ping=True,
            )
        else:
            # In-memory SQLite shares a single connection via StaticPool.
            engine = create_engine(
                database_url,
                connect_args={
                    "check_same_thread": False,
                    "timeout": sqlite_busy_timeout_ms / 1000.0,
                },
                poolclass=StaticPool,
                future=True,
            )

        @event.listens_for(engine, "connect")
        def _configure_sqlite_connection(dbapi_conn, _connection_record) -> None:
            # Disable Python sqlite3's implicit transaction management so SQLAlchemy
            # controls explicit BEGIN IMMEDIATE transactions reliably across threads.
            dbapi_conn.isolation_level = None
            cursor = dbapi_conn.cursor()
            try:
                cursor.execute("PRAGMA foreign_keys = ON")
                if db_path is not None:
                    cursor.execute("PRAGMA journal_mode = WAL")
                    cursor.execute("PRAGMA synchronous = NORMAL")
                cursor.execute(f"PRAGMA busy_timeout = {int(sqlite_busy_timeout_ms)}")
            finally:
                cursor.close()

        @event.listens_for(engine, "begin")
        def _emit_begin_immediate(conn) -> None:
            # Acquire write reservation up front for write transactions to avoid
            # read->write upgrade deadlocks while allowing concurrent WAL readers.
            if conn.info.get("write_tx"):
                conn.exec_driver_sql("BEGIN IMMEDIATE")
            else:
                conn.exec_driver_sql("BEGIN")

        return engine

    return create_engine(
        database_url,
        pool_pre_ping=True,
        pool_size=pool_size,
        max_overflow=max_overflow,
        future=True,
    )


def build_alembic_config(database_url: str) -> Config:
    """Create an Alembic Config pointing at backend/alembic with the given DB URL."""
    cfg = Config(str(ALEMBIC_INI_PATH))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    return cfg


def run_migrations(database_url: str, *, revision: str = "head") -> None:
    """Apply Alembic migrations up to ``revision`` for ``database_url`` safely."""
    with _MIGRATION_LOCK:
        db_path = sqlite_file_path(database_url)
        if db_path is not None:
            db_path.parent.mkdir(parents=True, exist_ok=True)
        cfg = build_alembic_config(database_url)
        command.upgrade(cfg, revision)


def get_current_alembic_revision(engine: Engine) -> Optional[str]:
    """Read the active Alembic revision stamped in ``alembic_version`` (if present)."""
    try:
        with engine.connect() as conn:
            context = MigrationContext.configure(conn)
            return context.get_current_revision()
    except Exception:
        return None
