from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text

from app.storage.schema import metadata
from app.storage.sqlite_migration import export_sqlite_database, import_bundle


BACKEND_DIR = Path(__file__).resolve().parents[1]


def _alembic_config() -> Config:
    return Config(str(BACKEND_DIR / "alembic.ini"))


def test_alembic_creates_schema_and_is_repeatable(monkeypatch, tmp_path):
    database = tmp_path / "fresh.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+pysqlite:///{database.as_posix()}")

    config = _alembic_config()
    command.upgrade(config, "head")
    command.upgrade(config, "head")

    engine = create_engine(f"sqlite:///{database.as_posix()}")
    try:
        inspector = inspect(engine)
        expected = {
            "sessions", "documents", "document_chunks", "conversations", "messages",
            "conversation_memory", "request_traces", "trace_feedback",
            "admin_sessions", "admin_audit_logs", "alembic_version",
        }
        assert expected.issubset(set(inspector.get_table_names()))
        assert "embedding_status" in {c["name"] for c in inspector.get_columns("documents")}
        assert "diagnostics_json" in {c["name"] for c in inspector.get_columns("request_traces")}
    finally:
        engine.dispose()


def test_alembic_adopts_legacy_sqlite_without_dropping_data(monkeypatch, tmp_path):
    database = tmp_path / "legacy.db"
    raw = sqlite3.connect(database)
    raw.executescript("""
        CREATE TABLE documents (
            id TEXT PRIMARY KEY, filename TEXT NOT NULL, content_type TEXT NOT NULL,
            size INTEGER NOT NULL, status TEXT NOT NULL, extracted_text TEXT NOT NULL,
            created_at TEXT NOT NULL, session_id TEXT
        );
        INSERT INTO documents VALUES ('doc-1', 'handbook.txt', 'text/plain', 7, 'ready', 'legacy', '2026-01-01T00:00:00+00:00', 'session-1');

        CREATE TABLE request_traces (
            trace_id TEXT PRIMARY KEY, session_id TEXT NOT NULL, conversation_id TEXT,
            endpoint TEXT NOT NULL, status TEXT NOT NULL, requested_mode TEXT,
            effective_mode TEXT, fallback_reason TEXT, reranker_status TEXT,
            result_count INTEGER NOT NULL DEFAULT 0, retrieved_chunks_json TEXT NOT NULL DEFAULT '[]',
            model_name TEXT, retrieval_duration_ms REAL, model_duration_ms REAL,
            first_token_ms REAL, total_duration_ms REAL NOT NULL DEFAULT 0,
            input_chars INTEGER NOT NULL DEFAULT 0, output_chars INTEGER NOT NULL DEFAULT 0,
            prompt_tokens INTEGER, completion_tokens INTEGER, error_type TEXT,
            created_at TEXT NOT NULL
        );
        INSERT INTO request_traces(trace_id, session_id, endpoint, status, created_at)
        VALUES ('trace-1', 'session-1', '/chat', 'success', '2026-01-01T00:00:00+00:00');
    """)
    raw.commit()
    raw.close()

    monkeypatch.setenv("DATABASE_URL", f"sqlite+pysqlite:///{database.as_posix()}")
    config = _alembic_config()
    command.upgrade(config, "head")

    engine = create_engine(f"sqlite:///{database.as_posix()}")
    try:
        with engine.connect() as connection:
            document = connection.execute(text("SELECT id, extracted_text, embedding_status FROM documents WHERE id='doc-1'")).mappings().one()
            trace = connection.execute(text("SELECT trace_id, diagnostics_json, sources_json FROM request_traces WHERE trace_id='trace-1'")).mappings().one()
        assert document["extracted_text"] == "legacy"
        assert document["embedding_status"] == "pending"
        assert trace["trace_id"] == "trace-1"
        assert trace["diagnostics_json"] == "{}"
        assert trace["sources_json"] == "[]"
    finally:
        engine.dispose()


def test_sqlite_bundle_import_is_verified_and_idempotent(tmp_path):
    source_path = tmp_path / "source.db"
    target_path = tmp_path / "target.db"
    bundle_path = tmp_path / "bundle"

    source_engine = create_engine(f"sqlite:///{source_path.as_posix()}")
    target_engine = create_engine(f"sqlite:///{target_path.as_posix()}")
    try:
        metadata.create_all(source_engine)
        metadata.create_all(target_engine)
        with source_engine.begin() as connection:
            connection.execute(metadata.tables["sessions"].insert(), {
                "id": "session-1", "token_hash": "hash-1", "created_at": "now",
                "last_seen_at": "now", "expires_at": "later",
            })
            connection.execute(metadata.tables["documents"].insert(), {
                "id": "doc-1", "filename": "guide.txt", "content_type": "text/plain",
                "size": 4, "status": "ready", "extracted_text": "test",
                "created_at": "now", "session_id": "session-1",
                "embedding_status": "pending", "embedding_error": None,
            })
            connection.execute(metadata.tables["document_chunks"].insert(), {
                "id": "chunk-1", "document_id": "doc-1", "chunk_index": 0,
                "content": "test", "embedding": None, "created_at": "now",
            })
            connection.execute(metadata.tables["conversations"].insert(), {
                "id": "conversation-1", "session_id": "session-1",
                "title": "test", "created_at": "now", "updated_at": "now",
            })
            connection.execute(metadata.tables["messages"].insert(), {
                "id": "message-1", "conversation_id": "conversation-1",
                "role": "user", "content": "hello", "sources_json": "[]", "created_at": "now",
            })

        manifest = export_sqlite_database(source_path, bundle_path)
        assert manifest["tables"]["messages"]["row_count"] == 1
        first = import_bundle(bundle_path, f"sqlite:///{target_path.as_posix()}")
        second = import_bundle(bundle_path, f"sqlite:///{target_path.as_posix()}")
        assert first["verified"] is True
        assert second["verified"] is True
        assert second["tables"]["messages"]["target_rows"] == 1
        with target_engine.connect() as connection:
            assert connection.execute(text("SELECT content FROM messages")).scalar_one() == "hello"

        manifest_file = bundle_path / "manifest.json"
        content = json.loads(manifest_file.read_text(encoding="utf-8"))
        content["tables"]["sessions"]["row_count"] = 99
        manifest_file.write_text(json.dumps(content), encoding="utf-8")
        try:
            import_bundle(bundle_path, f"sqlite:///{target_path.as_posix()}")
            assert False, "A modified manifest must not be accepted."
        except ValueError:
            pass
    finally:
        source_engine.dispose()
        target_engine.dispose()
