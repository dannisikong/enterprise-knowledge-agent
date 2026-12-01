from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.pool import StaticPool


def default_database_path() -> Path:
    data_dir = Path(os.getenv("DATA_DIR", str(Path(__file__).resolve().parents[2] / "data")))
    return data_dir / "knowledge.db"


def get_database_url() -> str:
    """Return DATABASE_URL, defaulting to the existing local SQLite database."""
    configured = os.getenv("DATABASE_URL", "").strip()
    if not configured:
        path = default_database_path().resolve()
        return f"sqlite+pysqlite:///{path.as_posix()}"
    if configured.startswith("postgres://"):
        return "postgresql+psycopg://" + configured[len("postgres://"):]
    if configured.startswith("postgresql://"):
        return "postgresql+psycopg://" + configured[len("postgresql://"):]
    return configured


def _positive_int(name: str, default: int, *, minimum: int = 1) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default
    return value if value >= minimum else default


def _configure_sqlite_connection(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys = ON")
        cursor.execute("PRAGMA busy_timeout = 10000")
    finally:
        cursor.close()


def create_database_engine(database_url: str | None = None) -> Engine:
    """Create a SQLAlchemy 2.x engine for local SQLite or PostgreSQL.

    PostgreSQL uses psycopg 3 and a bounded QueuePool with pre-ping. For Neon,
    pass the pooled connection URL through DATABASE_URL; migrations and backup
    tooling should use a separate direct connection URL.
    """
    url = database_url or get_database_url()
    parsed = make_url(url)
    dialect = parsed.get_backend_name()

    if dialect == "sqlite":
        is_memory = parsed.database in (None, "", ":memory:")
        engine = create_engine(
            url,
            pool_pre_ping=True,
            connect_args={"check_same_thread": False, "timeout": 10},
            poolclass=StaticPool if is_memory else None,
        )
        event.listen(engine, "connect", _configure_sqlite_connection)
        return engine

    if dialect in {"postgres", "postgresql"}:
        if parsed.drivername in {"postgres", "postgresql"}:
            url = url.replace(f"{parsed.drivername}://", "postgresql+psycopg://", 1)
        connect_timeout = _positive_int("DATABASE_CONNECT_TIMEOUT", 10)
        return create_engine(
            url,
            pool_pre_ping=True,
            pool_size=_positive_int("DATABASE_POOL_SIZE", 5),
            max_overflow=_positive_int("DATABASE_MAX_OVERFLOW", 5, minimum=0),
            pool_timeout=_positive_int("DATABASE_POOL_TIMEOUT", 30),
            connect_args={"connect_timeout": connect_timeout},
        )

    raise ValueError("DATABASE_URL must use SQLite or PostgreSQL.")


@contextmanager
def connect_database(engine: Engine) -> Iterator:
    """Yield a SQLAlchemy connection inside a transaction.

    The context commits on success and rolls back on exceptions. This is the
    new SQLAlchemy boundary; legacy services continue using connect_sqlite
    until their SQL is migrated to the cross-dialect repository layer.
    """
    with engine.begin() as connection:
        yield connection


def connect_sqlite(
    database_path: str | Path | None = None,
    *,
    timeout: float = 10,
    busy_timeout_ms: int = 10_000,
) -> sqlite3.Connection:
    """Open the legacy SQLite connection with sqlite3 execute/row semantics."""
    path = Path(database_path) if database_path is not None else default_database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=timeout)
    connection.row_factory = sqlite3.Row
    if busy_timeout_ms > 0:
        connection.execute(f"PRAGMA busy_timeout = {int(busy_timeout_ms)}")
    connection.execute("PRAGMA foreign_keys = ON")
    return connection
