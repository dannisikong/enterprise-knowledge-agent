from fastapi.testclient import TestClient

from app import main
from app.services import conversation_service, document_service, observability_service, session_service
from app.services.session_service import create_session


def _configure_storage(tmp_path, monkeypatch):
    db_path = tmp_path / "knowledge.db"
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setattr(session_service, "_db_path", lambda: db_path)
    monkeypatch.setattr(conversation_service, "_db_path", lambda: db_path)
    monkeypatch.setattr(observability_service, "_db_path", lambda: db_path)
    monkeypatch.setattr(document_service, "DATA_DIR", tmp_path)
    monkeypatch.setattr(document_service, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.setattr(document_service, "DB_PATH", db_path)
    document_service.initialize_storage()
    session_service.initialize_sessions()
    conversation_service.initialize_conversations()
    observability_service.initialize_traces()


def _headers(session):
    return {"X-Session-Token": session["token"]}


def test_trace_storage_is_session_scoped_and_excludes_content(tmp_path, monkeypatch):
    _configure_storage(tmp_path, monkeypatch)
    owner = create_session()
    other = create_session()
    trace_id = observability_service.new_trace_id()

    observability_service.record_trace(
        trace_id=trace_id,
        session_id=owner["session_id"],
        endpoint="conversation_stream",
        status="success",
        total_duration_ms=123.4,
        requested_mode="hybrid",
        effective_mode="keyword_fallback",
        fallback_reason="embedding unavailable",
        reranker_status="not_requested",
        retrieved_chunks=[{
            "chunk_id": "chunk-1",
            "document_id": "doc-1",
            "filename": "policy.txt",
            "chunk_index": 2,
            "score": 0.91,
            "content": "PRIVATE CHUNK TEXT MUST NOT BE STORED",
        }],
        input_chars=8,
        output_chars=42,
        question="PRIVATE QUESTION",
        answer="PRIVATE ANSWER",
        sources=[{"filename": "policy.txt", "chunk_index": 2, "content": "SOURCE TEXT MUST NOT BE COPIED"}],
    )

    trace = observability_service.get_trace(trace_id, owner["session_id"])
    assert trace is not None
    assert trace["effective_mode"] == "keyword_fallback"
    assert trace["question"] == "PRIVATE QUESTION"
    assert trace["answer"] == "PRIVATE ANSWER"
    assert trace["sources"] == [{"id": None, "chunk_id": "", "document_id": "", "filename": "policy.txt", "chunk_index": 2, "score": None, "rerank_score": None}]
    assert "content" not in trace["sources"][0]
    assert trace["diagnostic_chunks"] == []
    assert trace["retrieved_chunks"][0]["chunk_id"] == "chunk-1"
    assert "content" not in trace["retrieved_chunks"][0]
    assert observability_service.get_trace(trace_id, other["session_id"]) is None
    assert observability_service.list_traces(other["session_id"]) == []


def test_trace_api_enforces_session_ownership(tmp_path, monkeypatch):
    _configure_storage(tmp_path, monkeypatch)
    owner = create_session()
    visitor = create_session()
    trace_id = observability_service.new_trace_id()
    observability_service.record_trace(
        trace_id=trace_id,
        session_id=owner["session_id"],
        endpoint="chat",
        status="no_answer",
        total_duration_ms=18,
        input_chars=12,
    )

    with TestClient(main.app) as client:
        own_list = client.get("/traces", headers=_headers(owner))
        assert own_list.status_code == 200
        assert own_list.json()[0]["trace_id"] == trace_id
        assert client.get(f"/traces/{trace_id}", headers=_headers(owner)).status_code == 200
        assert client.get(f"/traces/{trace_id}", headers=_headers(visitor)).status_code == 404
        assert client.get("/traces", headers=_headers(visitor)).json() == []


def test_trace_cleanup_removes_expired_session_records(tmp_path, monkeypatch):
    _configure_storage(tmp_path, monkeypatch)
    owner = create_session()
    observability_service.record_trace(
        trace_id=observability_service.new_trace_id(),
        session_id=owner["session_id"],
        endpoint="chat",
        status="success",
        total_duration_ms=10,
    )

    assert observability_service.cleanup_session_traces([owner["session_id"]]) == 1
    assert observability_service.list_traces(owner["session_id"]) == []



def test_trace_feedback_is_session_scoped_and_updatable(tmp_path, monkeypatch):
    _configure_storage(tmp_path, monkeypatch)
    owner = create_session()
    visitor = create_session()
    trace_id = observability_service.new_trace_id()
    observability_service.record_trace(
        trace_id=trace_id,
        session_id=owner["session_id"],
        endpoint="chat",
        status="success",
        total_duration_ms=10,
        question="question",
        answer="answer",
    )

    with TestClient(main.app) as client:
        denied = client.post(
            f"/traces/{trace_id}/feedback",
            headers=_headers(visitor),
            json={"rating": "incorrect", "comment": "not my trace"},
        )
        assert denied.status_code == 404
        submitted = client.post(
            f"/traces/{trace_id}/feedback",
            headers=_headers(owner),
            json={"rating": "incorrect", "comment": "wrong evidence"},
        )
        assert submitted.status_code == 200
        assert submitted.json()["rating"] == "incorrect"
        updated = client.post(
            f"/traces/{trace_id}/feedback",
            headers=_headers(owner),
            json={"rating": "retrieval_issue"},
        )
        assert updated.status_code == 200
        assert updated.json()["rating"] == "retrieval_issue"
        invalid = client.post(
            f"/traces/{trace_id}/feedback",
            headers=_headers(owner),
            json={"rating": "maybe"},
        )
        assert invalid.status_code == 400


def test_diagnostic_chunk_text_is_opt_in_and_bounded(tmp_path, monkeypatch):
    _configure_storage(tmp_path, monkeypatch)
    owner = create_session()
    monkeypatch.setenv("TRACE_CAPTURE_CHUNK_TEXT", "true")
    trace_id = observability_service.new_trace_id()
    observability_service.record_trace(
        trace_id=trace_id,
        session_id=owner["session_id"],
        endpoint="chat",
        status="success",
        total_duration_ms=10,
        retrieved_chunks=[{
            "chunk_id": "chunk-1",
            "document_id": "doc-1",
            "filename": "policy.txt",
            "chunk_index": 0,
            "content": "DIAGNOSTIC SOURCE TEXT",
        }],
    )
    trace = observability_service.get_trace(trace_id, owner["session_id"])
    assert trace["diagnostic_chunks"][0]["content"] == "DIAGNOSTIC SOURCE TEXT"


def test_trace_retention_deletes_old_records_and_feedback(tmp_path, monkeypatch):
    _configure_storage(tmp_path, monkeypatch)
    owner = create_session()
    trace_id = observability_service.new_trace_id()
    observability_service.record_trace(
        trace_id=trace_id,
        session_id=owner["session_id"],
        endpoint="chat",
        status="success",
        total_duration_ms=10,
    )
    with observability_service._connect() as connection:
        connection.execute(
            "UPDATE request_traces SET created_at = ? WHERE trace_id = ?",
            ("2000-01-01T00:00:00+00:00", trace_id),
        )
    observability_service.submit_feedback(trace_id, owner["session_id"], "correct")
    assert observability_service.cleanup_expired_traces(retention_days=1) == 1
    assert observability_service.get_trace(trace_id, owner["session_id"]) is None



def test_trace_persists_structured_recovery_diagnostics(tmp_path, monkeypatch):
    _configure_storage(tmp_path, monkeypatch)
    owner = create_session()
    trace_id = observability_service.new_trace_id()
    diagnostics = {
        "failure_stage": None,
        "provider_category": "quota_exhausted",
        "retry_count": 0,
        "fallback_used": True,
        "recovery_action": "fallback_model",
        "recovery_succeeded": True,
        "model_events": [
            {"event": "fallback_started", "category": "quota_exhausted", "attempt": None},
            {"event": "fallback_succeeded", "category": "quota_exhausted", "attempt": None},
        ],
    }
    observability_service.record_trace(
        trace_id=trace_id,
        session_id=owner["session_id"],
        endpoint="chat",
        status="success",
        total_duration_ms=42,
        diagnostics=diagnostics,
    )
    trace = observability_service.get_trace(trace_id, owner["session_id"])
    assert trace["diagnostics"] == diagnostics


def test_trace_diagnostics_migration_adds_column_to_legacy_database(tmp_path, monkeypatch):
    import sqlite3

    db_path = tmp_path / "knowledge.db"
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setattr(observability_service, "_db_path", lambda: db_path)
    with sqlite3.connect(db_path) as connection:
        connection.execute("""
            CREATE TABLE request_traces (
                trace_id TEXT PRIMARY KEY, session_id TEXT NOT NULL,
                conversation_id TEXT, endpoint TEXT NOT NULL, status TEXT NOT NULL,
                requested_mode TEXT, effective_mode TEXT, fallback_reason TEXT,
                reranker_status TEXT, result_count INTEGER NOT NULL DEFAULT 0,
                retrieved_chunks_json TEXT NOT NULL DEFAULT '[]', model_name TEXT,
                retrieval_duration_ms REAL, model_duration_ms REAL, first_token_ms REAL,
                total_duration_ms REAL NOT NULL DEFAULT 0, input_chars INTEGER NOT NULL DEFAULT 0,
                output_chars INTEGER NOT NULL DEFAULT 0, prompt_tokens INTEGER,
                completion_tokens INTEGER, error_type TEXT, question TEXT, answer TEXT,
                sources_json TEXT NOT NULL DEFAULT '[]',
                diagnostic_chunks_json TEXT NOT NULL DEFAULT '[]', created_at TEXT NOT NULL
            )
        """)
    observability_service.initialize_traces()
    with observability_service._connect() as connection:
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(request_traces)")}
    assert "diagnostics_json" in columns



def test_trace_diagnostics_summarize_fallback_recovery():
    context = {"effective_mode": "hybrid"}
    main._capture_model_event(context, {
        "event": "fallback_started", "category": "quota_exhausted", "model": "backup-model",
    })
    main._capture_model_event(context, {
        "event": "fallback_succeeded", "category": "quota_exhausted", "model": "backup-model",
    })
    diagnostics = main._trace_diagnostics(context)
    assert diagnostics["failure_stage"] is None
    assert diagnostics["provider_category"] == "quota_exhausted"
    assert diagnostics["fallback_used"] is True
    assert diagnostics["recovery_action"] == "fallback_model"
    assert diagnostics["recovery_succeeded"] is True
    assert diagnostics["effective_model"] == "backup-model"


def test_trace_diagnostics_mark_unrecovered_model_failure():
    context = {"failure_stage": "model_generation", "model_events": []}
    diagnostics = main._trace_diagnostics(context)
    assert diagnostics["failure_stage"] == "model_generation"
    assert diagnostics["fallback_used"] is False
    assert diagnostics["recovery_action"] == "none"
    assert diagnostics["recovery_succeeded"] is False
