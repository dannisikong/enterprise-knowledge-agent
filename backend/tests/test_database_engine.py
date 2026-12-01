from __future__ import annotations

import sqlite3

import pytest
from sqlalchemy.pool import StaticPool

from app.storage.database import (
    connect_database,
    connect_sqlite,
    create_database_engine,
    get_database_url,
)


def test_connect_sqlite_keeps_legacy_named_row_behavior(tmp_path):
    database_path = tmp_path / "nested" / "knowledge.db"
    with connect_sqlite(database_path) as connection:
        connection.execute("CREATE TABLE sample (id TEXT PRIMARY KEY, value TEXT NOT NULL)")
        connection.execute("INSERT INTO sample (id, value) VALUES (?, ?)", ("one", "value"))
        row = connection.execute("SELECT id, value FROM sample").fetchone()

    assert database_path.exists()
    assert isinstance(row, sqlite3.Row)
    assert row["id"] == "one"


def test_get_database_url_defaults_to_existing_local_sqlite(monkeypatch, tmp_path):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))

    assert get_database_url() == f"sqlite+pysqlite:///{(tmp_path / 'knowledge.db').as_posix()}"


@pytest.mark.parametrize(
    ("configured", "expected"),
    [
        ("postgres://user:pass@localhost/db", "postgresql+psycopg://user:pass@localhost/db"),
        ("postgresql://user:pass@localhost/db", "postgresql+psycopg://user:pass@localhost/db"),
        ("postgresql+psycopg://user:pass@localhost/db", "postgresql+psycopg://user:pass@localhost/db"),
    ],
)
def test_get_database_url_normalizes_postgres_driver(monkeypatch, configured, expected):
    monkeypatch.setenv("DATABASE_URL", configured)

    assert get_database_url() == expected


def test_sqlite_engine_enables_foreign_keys_and_supports_transactions(tmp_path):
    engine = create_database_engine(f"sqlite+pysqlite:///{(tmp_path / 'engine.db').as_posix()}")
    try:
        with connect_database(engine) as connection:
            connection.exec_driver_sql("CREATE TABLE parent (id INTEGER PRIMARY KEY)")
            connection.exec_driver_sql(
                "CREATE TABLE child (parent_id INTEGER REFERENCES parent(id))"
            )
            connection.exec_driver_sql("INSERT INTO parent (id) VALUES (1)")

        with pytest.raises(Exception):
            with connect_database(engine) as connection:
                connection.exec_driver_sql("INSERT INTO child (parent_id) VALUES (999)")

        with engine.connect() as connection:
            assert connection.exec_driver_sql("SELECT COUNT(*) FROM child").scalar_one() == 0
    finally:
        engine.dispose()


def test_sqlite_memory_engine_uses_shared_static_pool():
    engine = create_database_engine("sqlite+pysqlite:///:memory:")
    try:
        assert isinstance(engine.pool, StaticPool)
        with connect_database(engine) as connection:
            connection.exec_driver_sql("CREATE TABLE sample (id INTEGER PRIMARY KEY)")
    finally:
        engine.dispose()


def test_postgres_engine_uses_psycopg_and_pre_ping(monkeypatch):
    monkeypatch.setenv("DATABASE_POOL_SIZE", "3")
    monkeypatch.setenv("DATABASE_MAX_OVERFLOW", "2")
    engine = create_database_engine("postgresql+psycopg://user:pass@localhost/test")

    try:
        assert engine.dialect.name == "postgresql"
        assert engine.dialect.driver == "psycopg"
        assert engine.pool._pre_ping is True
        assert engine.pool.size() == 3
        assert engine.pool._max_overflow == 2
    finally:
        engine.dispose()


def test_unsupported_database_url_is_rejected():
    with pytest.raises(ValueError, match="SQLite or PostgreSQL"):
        create_database_engine("mysql+pymysql://user:pass@localhost/test")
