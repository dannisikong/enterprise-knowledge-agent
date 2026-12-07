import os

from app.services import demo_corpus_service as service
from app.services import document_service


def configure(tmp_path, monkeypatch):
    monkeypatch.setattr(document_service, "DATA_DIR", tmp_path)
    monkeypatch.setattr(document_service, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.setattr(document_service, "DB_PATH", tmp_path / "knowledge.db")
    monkeypatch.setattr(service, "FIXTURE_DIR", service.FIXTURE_DIR)
    monkeypatch.setattr(document_service, "embeddings_configured", lambda: False)
    monkeypatch.setenv("APP_ENV", "demo")
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    service.initialize_storage = document_service.initialize_storage


def test_demo_corpus_initialization_is_idempotent_and_session_scoped(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)
    first = service.initialize_demo_corpus("session-a")
    second = service.initialize_demo_corpus("session-a")
    other = service.initialize_demo_corpus("session-b")

    assert first["initialized_count"] == 6
    assert second["unchanged_count"] == 6
    assert second["initialized_count"] == 0
    assert other["initialized_count"] == 6
    assert len(document_service.list_documents("session-a")) == 6
    assert len(document_service.list_documents("session-b")) == 6
    assert all(item["embedding_status"] == "pending" for item in document_service.list_documents("session-a"))


def test_deleted_seed_document_can_be_explicitly_restored_without_overwriting_user_file(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)
    service.initialize_demo_corpus("session-a")
    with document_service._connect() as connection:
        seed = connection.execute(
            "SELECT document_id, storage_key FROM demo_seed_documents WHERE session_id = ? AND fixture_key = ?",
            ("session-a", "employee-handbook"),
        ).fetchone()
        connection.execute(
            "INSERT INTO documents (id, filename, content_type, size, status, extracted_text, created_at, session_id, embedding_status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("user-owned", "employee-handbook.md", "text/markdown", 10, "ready", "user content", "2026-01-01", "session-a", "pending"),
        )
        connection.execute(
            "INSERT INTO document_chunks (id, document_id, chunk_index, content, embedding, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("user-chunk", "user-owned", 0, "user content", None, "2026-01-01"),
        )
    document_service.delete_document(seed["document_id"], "session-a")
    result = service.initialize_demo_corpus("session-a")

    assert result["restored_count"] == 1
    documents = document_service.list_documents("session-a")
    user_doc = next(item for item in documents if item["id"] == "user-owned")
    assert user_doc["filename"] == "employee-handbook.md"
    assert user_doc["character_count"] == len("user content")
    assert len(documents) == 7


def test_missing_source_object_is_restored_and_no_embedding_provider_is_called(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)
    calls = []
    monkeypatch.setattr(document_service, "embeddings_configured", lambda: True)
    monkeypatch.setattr(document_service, "create_embeddings", lambda chunks: calls.append(chunks))
    service.initialize_demo_corpus("session-a")
    with document_service._connect() as connection:
        seed = connection.execute(
            "SELECT storage_key FROM demo_seed_documents WHERE session_id = ? LIMIT 1",
            ("session-a",),
        ).fetchone()
    storage = document_service.get_object_storage()
    storage.delete(seed["storage_key"])

    result = service.initialize_demo_corpus("session-a")
    assert result["restored_count"] == 1
    assert storage.exists(seed["storage_key"])
    assert calls == []
