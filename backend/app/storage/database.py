from __future__ import annotations

import os
import re
import sqlite3
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import Iterator

from sqlalchemy import Engine, create_engine, event, inspect, text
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


def _create_database_engine(url: str) -> Engine:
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
        return create_engine(
            url,
            pool_pre_ping=True,
            pool_size=_positive_int("DATABASE_POOL_SIZE", 5),
            max_overflow=_positive_int("DATABASE_MAX_OVERFLOW", 5, minimum=0),
            pool_timeout=_positive_int("DATABASE_POOL_TIMEOUT", 30),
            connect_args={"connect_timeout": _positive_int("DATABASE_CONNECT_TIMEOUT", 10)},
        )
    raise ValueError("DATABASE_URL must use SQLite or PostgreSQL.")


@lru_cache(maxsize=4)
def _cached_engine(url: str) -> Engine:
    return _create_database_engine(url)


def create_database_engine(database_url: str | None = None) -> Engine:
    """Create a SQLAlchemy 2.x engine for SQLite or PostgreSQL."""
    return _create_database_engine(database_url or get_database_url())


@contextmanager
def connect_database(engine: Engine) -> Iterator:
    """Yield a SQLAlchemy connection inside a transaction."""
    with engine.begin() as connection:
        yield connection


class _CompatRow(dict):
    """Mapping row with sqlite3.Row-compatible integer indexing."""

    def __init__(self, mapping):
        super().__init__(mapping)
        self._values = tuple(mapping.values())

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return super().__getitem__(key)


class _CompatResult:
    def __init__(self, result):
        self._result = result
        self.rowcount = result.rowcount

    def fetchone(self):
        row = self._result.mappings().fetchone()
        return _CompatRow(row) if row is not None else None

    def fetchall(self):
        return [_CompatRow(row) for row in self._result.mappings().fetchall()]


class _RowsResult:
    def __init__(self, rows):
        self._rows = rows
        self.rowcount = len(rows)

    def mappings(self):
        return self

    def fetchone(self):
        return _CompatRow(self._rows.pop(0)) if self._rows else None

    def fetchall(self):
        rows, self._rows = self._rows, []
        return [_CompatRow(row) for row in rows]


def _bind_qmark_parameters(sql: str, parameters) -> tuple[str, dict]:
    values = list(parameters or [])
    pieces: list[str] = []
    bindings: dict = {}
    index = 0
    quote = None
    i = 0
    while i < len(sql):
        char = sql[i]
        if quote:
            pieces.append(char)
            if char == quote:
                if i + 1 < len(sql) and sql[i + 1] == quote:
                    pieces.append(sql[i + 1])
                    i += 1
                else:
                    quote = None
        elif char in {"'", '"'}:
            quote = char
            pieces.append(char)
        elif char == "?":
            name = f"p{index}"
            pieces.append(f":{name}")
            if index >= len(values):
                raise ValueError("SQL parameter count does not match placeholders.")
            bindings[name] = values[index]
            index += 1
        else:
            pieces.append(char)
        i += 1
    if index != len(values):
        raise ValueError("SQL parameter count does not match placeholders.")
    return "".join(pieces), bindings


class _PostgresConnection:
    dialect_name = "postgresql"

    def __init__(self, connection):
        self._connection = connection

    def execute(self, statement: str, parameters=()):
        pragma = re.fullmatch(r"\s*PRAGMA\s+table_info\((\w+)\)\s*", statement, re.I)
        if pragma:
            columns = inspect(self._connection).get_columns(pragma.group(1))
            return _RowsResult([{"name": column["name"]} for column in columns])

        sql = re.sub(
            r"INTEGER\s+PRIMARY\s+KEY\s+AUTOINCREMENT",
            "BIGSERIAL PRIMARY KEY",
            statement,
            flags=re.I,
        )
        if re.search(r"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+messages\b", sql, re.I):
            sql = re.sub(
                r"(id\s+TEXT\s+PRIMARY\s+KEY\s*,)",
                r"\1\n                sequence_id BIGSERIAL UNIQUE,",
                sql,
                count=1,
                flags=re.I,
            )
        sql = re.sub(
            r"MAX\(([^,()]+),\s*([^()]+)\)",
            r"GREATEST(\1, \2)",
            sql,
            flags=re.I,
        )
        converted, bindings = _bind_qmark_parameters(sql, parameters)
        return _CompatResult(self._connection.execute(text(converted), bindings))


@contextmanager
def connect_database_compat(
    database_path: str | Path | None = None,
    *,
    busy_timeout_ms: int = 10_000,
):
    """Preserve legacy sqlite3 service semantics while enabling PostgreSQL.

    PostgreSQL is accessed through SQLAlchemy 2.x and psycopg 3. Positional
    qmark parameters and mapping-style rows are adapted for existing services.
    """
    url = get_database_url()
    parsed = make_url(url)
    if parsed.get_backend_name() == "sqlite":
        configured_path = database_path
        if configured_path is None and parsed.database not in (None, "", ":memory:"):
            configured_path = parsed.database
        connection = connect_sqlite(configured_path, busy_timeout_ms=busy_timeout_ms)
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
        return

    engine = _cached_engine(url)
    with engine.begin() as connection:
        yield _PostgresConnection(connection)


def is_postgresql_configured() -> bool:
    return make_url(get_database_url()).get_backend_name() in {"postgres", "postgresql"}


def get_table_columns(connection, table_name: str) -> set[str]:
    if getattr(connection, "dialect_name", None) == "postgresql":
        return {column["name"] for column in inspect(connection._connection).get_columns(table_name)}
    rows = connection.execute(f"PRAGMA table_info({table_name})").fetchall()
    return {row["name"] for row in rows}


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
