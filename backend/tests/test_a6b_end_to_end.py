from __future__ import annotations

import io
import zipfile

from fastapi.testclient import TestClient

from app import main
from app.services import conversation_service, document_service, observability_service, session_service
from app.services.session_service import create_session


def _configure_storage(tmp_path, monkeypatch):
    db_path = tmp_path / "knowledge.db"
    monkeypatch.setenv("APP_ENV", "demo")
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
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


def _zip_payload(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in files:
            archive.writestr(name, content)
    return buffer.getvalue()


def test_document_to_grounded_conversation_trace_and_feedback_flow(tmp_path, monkeypatch):
    _configure_storage(tmp_path, monkeypatch)
    owner = create_session()
    source_text = (
        "Annual leave policy: full-time employees receive 15 days of annual leave "
        "each calendar year. Requests must be approved by a manager."
    )

    async def fake_stream(messages, config=None, on_diagnostic=None):
        assert any("Annual leave policy" in item["content"] for item in messages)
        yield "根据员工手册，正式员工每年有 15 天年假。[1]"

    monkeypatch.setattr(main, "llm_configured", lambda config=None: True)
    monkeypatch.setattr(main, "stream_answer", fake_stream)

    with TestClient(main.app) as client:
        uploaded = client.post(
            "/documents",
            headers=_headers(owner),
            files={"file": ("annual-leave.txt", source_text.encode(), "text/plain")},
        )
        assert uploaded.status_code == 200
        document_id = uploaded.json()["id"]
        assert uploaded.json()["status"] == "ready"

        listed = client.get("/documents", headers=_headers(owner))
        assert listed.status_code == 200
        assert [item["id"] for item in listed.json()] == [document_id]

        search = client.post(
            "/search",
            headers=_headers(owner),
            json={"query": "annual leave 15 days", "mode": "keyword", "limit": 5},
        )
        assert search.status_code == 200
        assert search.json()["results"]
        assert search.json()["results"][0]["document_id"] == document_id

        conversation = client.post("/conversations", headers=_headers(owner), json={})
        assert conversation.status_code == 201
        conversation_id = conversation.json()["id"]

        streamed = client.post(
            f"/conversations/{conversation_id}/messages/stream",
            headers=_headers(owner),
            json={"query": "How many days of annual leave do full-time employees receive?"},
        )
        assert streamed.status_code == 200
        assert "event: sources" in streamed.text
        assert "event: token" in streamed.text
        assert "event: done" in streamed.text
        assert "15 天年假" in streamed.text

        messages = client.get(
            f"/conversations/{conversation_id}/messages", headers=_headers(owner)
        ).json()["messages"]
        assert [item["role"] for item in messages] == ["user", "assistant"]
        assert messages[1]["sources"]
        assert messages[1]["sources"][0]["document_id"] == document_id

        traces = client.get("/traces", headers=_headers(owner)).json()
        assert len(traces) == 1
        trace_id = traces[0]["trace_id"]
        detail = client.get(f"/traces/{trace_id}", headers=_headers(owner))
        assert detail.status_code == 200
        assert detail.json()["status"] == "success"
        assert detail.json()["question"] == "How many days of annual leave do full-time employees receive?"
        assert detail.json()["sources"][0]["document_id"] == document_id

        feedback = client.post(
            f"/traces/{trace_id}/feedback",
            headers=_headers(owner),
            json={"rating": "correct", "comment": "Evidence matches the answer"},
        )
        assert feedback.status_code == 200
        assert feedback.json()["rating"] == "correct"


def test_zip_imported_documents_are_searchable_and_session_isolated(tmp_path, monkeypatch):
    _configure_storage(tmp_path, monkeypatch)
    owner = create_session()
    visitor = create_session()
    payload = _zip_payload([
        ("policies/access.txt", b"Access policy: employees must use multi factor authentication."),
        ("policies/retention.txt", b"Retention policy: audit records are kept for 90 days."),
    ])

    with TestClient(main.app) as client:
        imported = client.post(
            "/documents/archive",
            headers=_headers(owner),
            files={"file": ("policies.zip", payload, "application/zip")},
        )
        assert imported.status_code == 200
        assert imported.json()["uploaded_count"] == 2

        owner_documents = client.get("/documents", headers=_headers(owner))
        assert owner_documents.status_code == 200
        assert {item["filename"] for item in owner_documents.json()} == {"access.txt", "retention.txt"}

        search = client.post(
            "/search",
            headers=_headers(owner),
            json={"query": "multi factor authentication", "mode": "keyword"},
        )
        assert search.status_code == 200
        assert search.json()["results"]
        assert "multi factor authentication" in search.json()["results"][0]["content"]

        visitor_documents = client.get("/documents", headers=_headers(visitor))
        assert visitor_documents.status_code == 200
        assert visitor_documents.json() == []
        visitor_search = client.post(
            "/search",
            headers=_headers(visitor),
            json={"query": "multi factor authentication", "mode": "keyword"},
        )
        assert visitor_search.status_code == 200
        assert visitor_search.json()["results"] == []
