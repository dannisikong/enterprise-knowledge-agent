from __future__ import annotations

import os

import pytest

from app.services import (
    admin_auth_service,
    admin_observability_service,
    conversation_service,
    document_service,
    observability_service,
    session_service,
)


pytestmark = pytest.mark.skipif(
    not os.getenv("DATABASE_URL", "").startswith(("postgres://", "postgresql://", "postgresql+psycopg://")),
    reason="PostgreSQL integration database is not configured.",
)


from pathlib import Path

from sqlalchemy import create_engine, inspect, text

from app.storage.schema import metadata
from app.storage.database import connect_database_compat
from app.storage.migration_preflight import _run_readonly_query
from app.storage.sqlite_migration import export_sqlite_database, import_bundle


def test_sqlite_bundle_imports_into_postgresql(tmp_path):
    target_url = os.getenv("DATABASE_URL", "")
    schema_engine = create_engine(target_url)
    try:
        inspector = inspect(schema_engine)
        message_columns = {column["name"]: column for column in inspector.get_columns("messages")}
        assert "sequence_id" in message_columns
        assert message_columns["sequence_id"].get("identity") is not None
        assert any(
            "sequence_id" in constraint.get("column_names", [])
            for constraint in inspector.get_unique_constraints("messages")
        )
    finally:
        schema_engine.dispose()
    source_path = tmp_path / "sqlite-source.db"
    bundle_path = tmp_path / "sqlite-export"
    source_engine = create_engine(f"sqlite:///{source_path.as_posix()}")
    try:
        metadata.create_all(source_engine)
        with source_engine.begin() as connection:
            connection.execute(metadata.tables["sessions"].insert(), {
                "id": "migration-session", "token_hash": "migration-token-hash",
                "created_at": "2026-01-01T00:00:00+00:00",
                "last_seen_at": "2026-01-01T00:00:00+00:00",
                "expires_at": "2030-01-01T00:00:00+00:00",
            })
            connection.execute(metadata.tables["documents"].insert(), {
                "id": "migration-document", "filename": "migration.txt",
                "content_type": "text/plain", "size": 4, "status": "ready",
                "extracted_text": "data", "created_at": "2026-01-01T00:00:00+00:00",
                "session_id": "migration-session", "embedding_status": "pending",
                "embedding_error": None,
            })
            connection.execute(metadata.tables["document_chunks"].insert(), {
                "id": "migration-chunk", "document_id": "migration-document",
                "chunk_index": 0, "content": "data", "embedding": None,
                "created_at": "2026-01-01T00:00:00+00:00",
            })
            connection.execute(metadata.tables["conversations"].insert(), {
                "id": "migration-conversation", "session_id": "migration-session",
                "title": "Migration", "created_at": "2026-01-01T00:00:00+00:00",
                "updated_at": "2026-01-01T00:00:00+00:00",
            })
            connection.execute(metadata.tables["messages"].insert(), {
                "id": "migration-message", "conversation_id": "migration-conversation",
                "role": "user", "content": "verify import", "sources_json": "[]",
                "created_at": "2026-01-01T00:00:00+00:00",
            })

        export_sqlite_database(source_path, bundle_path)
        result = import_bundle(bundle_path, target_url)
        repeated = import_bundle(bundle_path, target_url)
        assert result["verified"] is True
        assert repeated["verified"] is True
        assert repeated["tables"]["document_chunks"]["target_rows"] == 1

        target_engine = create_engine(target_url)
        try:
            with target_engine.connect() as connection:
                assert connection.execute(text(
                    "SELECT content FROM messages WHERE id='migration-message'"
                )).scalar_one() == "verify import"
                assert connection.execute(text(
                    "SELECT COUNT(*) FROM document_chunks WHERE document_id='migration-document'"
                )).scalar_one() == 1
        finally:
            target_engine.dispose()
    finally:
        source_engine.dispose()


def test_core_services_work_against_postgresql(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ADMIN_PASSWORD", "integration-test-password-123")

    document_service.initialize_storage()
    session_service.initialize_sessions()
    conversation_service.initialize_conversations()
    observability_service.initialize_traces()
    admin_auth_service.initialize_admin_auth()

    created_session = session_service.create_session()
    session = session_service.get_session(created_session["token"])
    assert session is not None
    assert session["id"] == created_session["session_id"]

    conversation = conversation_service.create_conversation(session["id"])
    conversation_service.save_message(conversation["id"], "user", "first question")
    conversation_service.save_message(conversation["id"], "assistant", "first answer")
    conversation_service.save_message(conversation["id"], "user", "second question")
    messages = conversation_service.list_messages(conversation["id"])
    assert [message["role"] for message in messages] == ["user", "assistant", "user"]
    assert conversation_service.recent_history(conversation["id"], limit=2)[0]["content"] == "first answer"

    pending = conversation_service.messages_to_summarize(conversation["id"], keep_recent=1)
    assert [message["content"] for message in pending] == ["first question", "first answer"]
    conversation_service.save_conversation_summary(conversation["id"], "summary", pending[-1]["rowid"])
    assert conversation_service.get_conversation_memory(conversation["id"])["summary"] == "summary"

    trace_id = observability_service.new_trace_id()
    observability_service.record_trace(
        trace_id=trace_id,
        session_id=session["id"],
        conversation_id=conversation["id"],
        endpoint="/chat",
        status="success",
        total_duration_ms=12.5,
        question="first question",
        answer="grounded answer",
    )
    trace = observability_service.get_trace(trace_id, session["id"])
    assert trace is not None
    assert trace["question"] == "first question"
    assert observability_service.submit_feedback(trace_id, session["id"], "correct")["rating"] == "correct"
    assert admin_observability_service.admin_dashboard()["total_requests"] == 1

    admin = admin_auth_service.authenticate_admin("integration-test-password-123", "127.0.0.1")
    assert admin is not None
    assert admin_auth_service.validate_admin_session(admin["token"], admin["csrf_token"])



def test_preflight_readonly_query_failure_does_not_abort_postgres_transaction():
    with connect_database_compat() as connection:
        with pytest.raises(Exception):
            _run_readonly_query(connection, "SELECT * FROM eka_preflight_missing_table")
        assert connection.execute("SELECT 1").fetchone()[0] == 1
