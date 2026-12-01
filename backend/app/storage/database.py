from __future__ import annotations

import os
import sqlite3
from pathlib import Path


def default_database_path() -> Path:
    data_dir = Path(os.getenv("DATA_DIR", str(Path(__file__).resolve().parents[2] / "data")))
    return data_dir / "knowledge.db"


def connect_sqlite(
    database_path: str | Path | None = None,
    *,
    timeout: float = 10,
    busy_timeout_ms: int = 10_000,
) -> sqlite3.Connection:
    """Open a configured SQLite connection.

    This is the single local database connection boundary. The returned
    connection intentionally keeps sqlite3's execute/row semantics for the
    existing services; the PostgreSQL adapter is introduced in D2.
    """
    path = Path(database_path) if database_path is not None else default_database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=timeout)
    connection.row_factory = sqlite3.Row
    if busy_timeout_ms > 0:
        connection.execute(f"PRAGMA busy_timeout = {int(busy_timeout_ms)}")
    return connection
