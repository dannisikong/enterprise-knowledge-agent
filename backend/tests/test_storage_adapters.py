from __future__ import annotations

import sqlite3

import pytest

from app.storage.database import connect_sqlite
from app.storage.object_storage import LocalObjectStorage


def test_connect_sqlite_creates_parent_and_returns_named_rows(tmp_path):
    database_path = tmp_path / "nested" / "knowledge.db"

    with connect_sqlite(database_path) as connection:
        connection.execute("CREATE TABLE sample (id TEXT PRIMARY KEY, value TEXT NOT NULL)")
        connection.execute("INSERT INTO sample (id, value) VALUES (?, ?)", ("one", "value"))
        row = connection.execute("SELECT id, value FROM sample").fetchone()

    assert database_path.exists()
    assert isinstance(row, sqlite3.Row)
    assert row["id"] == "one"
    assert row["value"] == "value"


def test_local_object_storage_round_trip_and_prefix_listing(tmp_path):
    storage = LocalObjectStorage(tmp_path / "uploads")
    storage.put("doc-1.txt", b"first")
    storage.put("doc-1.pdf", b"second")
    storage.put("doc-2.txt", b"other")

    assert storage.get("doc-1.txt") == b"first"
    assert set(storage.list("doc-1.")) == {"doc-1.txt", "doc-1.pdf"}

    storage.delete("doc-1.txt")
    assert storage.list("doc-1.") == ["doc-1.pdf"]


def test_local_object_storage_rejects_path_traversal(tmp_path):
    storage = LocalObjectStorage(tmp_path / "uploads")

    with pytest.raises(ValueError, match="Invalid object key"):
        storage.put("../outside.txt", b"not allowed")
