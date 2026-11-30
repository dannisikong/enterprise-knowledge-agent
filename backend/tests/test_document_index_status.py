import asyncio
import io
import json
import sqlite3

from fastapi import UploadFile

from app.services import document_service as service


def configure_storage(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "DATA_DIR", tmp_path)
    monkeypatch.setattr(service, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.setattr(service, "DB_PATH", tmp_path / "knowledge.db")
    monkeypatch.setattr(service, "embeddings_configured", lambda: False)
    service.initialize_storage()


def upload(name="guide.txt", content=b"enterprise knowledge content"):
    return UploadFile(filename=name, file=io.BytesIO(content))


def seed_document(document_id="doc-a", session_id="session-a", embedding=None):
    with service._connect() as connection:
        connection.execute(
            "INSERT INTO documents (id, filename, content_type, size, status, extracted_text, created_at, session_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (document_id, "guide.txt", "text/plain", 27, "ready", "enterprise knowledge content", "2026-01-01T00:00:00+00:00", session_id),
        )
        connection.execute(
            "INSERT INTO document_chunks (id, document_id, chunk_index, content, embedding, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (document_id + "-chunk", document_id, 0, "enterprise knowledge content", json.dumps(embedding) if embedding else None, "2026-01-01T00:00:00+00:00"),
        )


def test_upload_persists_pending_embedding_state(tmp_path, monkeypatch):
    configure_storage(tmp_path, monkeypatch)
    result = asyncio.run(service.upload_document(upload(), "session-a"))
    document = service.list_documents("session-a")[0]
    assert result["status"] == "ready"
    assert result["embedding_status"] == "pending"
    assert document["embedding_status"] == "pending"
    assert document["embedding_error"] is None
    assert document["embedded_chunk_count"] == 0


def test_upload_persists_failed_embedding_state_without_provider_details(tmp_path, monkeypatch):
    configure_storage(tmp_path, monkeypatch)
    monkeypatch.setattr(service, "embeddings_configured", lambda: True)

    async def fail(texts):
        raise RuntimeError("private provider credential detail")

    monkeypatch.setattr(service, "create_embeddings", fail)
    result = asyncio.run(service.upload_document(upload(), "session-a"))
    document = service.list_documents("session-a")[0]
    assert result["embedding_status"] == "failed"
    assert document["embedding_status"] == "failed"
    assert document["embedding_error"]
    assert "credential" not in document["embedding_error"]


def test_single_document_reindex_persists_indexed_state_and_clears_error(tmp_path, monkeypatch):
    configure_storage(tmp_path, monkeypatch)
    seed_document(embedding=None)
    with service._connect() as connection:
        connection.execute(
            "UPDATE documents SET embedding_status = 'failed', embedding_error = 'temporary failure' WHERE id = 'doc-a'"
        )

    monkeypatch.setattr(service, "embeddings_configured", lambda: True)

    async def embeddings(texts):
        return [[0.1, 0.2] for _ in texts]

    monkeypatch.setattr(service, "create_embeddings", embeddings)
    result = asyncio.run(service.reindex_document("doc-a", "session-a"))
    document = service.list_documents("session-a")[0]
    assert result["status"] == "indexed"
    assert result["embedding_status"] == "indexed"
    assert document["embedding_status"] == "indexed"
    assert document["embedding_error"] is None
    assert document["embedded_chunk_count"] == document["chunk_count"]


def test_single_document_reindex_persists_failure_and_preserves_vectors(tmp_path, monkeypatch):
    configure_storage(tmp_path, monkeypatch)
    seed_document(embedding=[0.3, 0.4])
    monkeypatch.setattr(service, "embeddings_configured", lambda: True)

    async def fail(texts):
        raise RuntimeError("private provider detail")

    monkeypatch.setattr(service, "create_embeddings", fail)
    result = asyncio.run(service.reindex_document("doc-a", "session-a"))
    document = service.list_documents("session-a")[0]
    assert result["status"] == "failed"
    assert document["embedding_status"] == "failed"
    assert "private" not in document["embedding_error"]
    with service._connect() as connection:
        row = connection.execute(
            "SELECT embedding FROM document_chunks WHERE document_id = 'doc-a'"
        ).fetchone()
    assert json.loads(row["embedding"]) == [0.3, 0.4]


def test_legacy_database_migration_backfills_index_state(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "DATA_DIR", tmp_path)
    monkeypatch.setattr(service, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.setattr(service, "DB_PATH", tmp_path / "knowledge.db")
    with sqlite3.connect(service.DB_PATH) as connection:
        connection.execute("""
            CREATE TABLE documents (
                id TEXT PRIMARY KEY, filename TEXT NOT NULL, content_type TEXT NOT NULL,
                size INTEGER NOT NULL, status TEXT NOT NULL, extracted_text TEXT NOT NULL,
                created_at TEXT NOT NULL, session_id TEXT
            )
        """)
        connection.execute("""
            CREATE TABLE document_chunks (
                id TEXT PRIMARY KEY, document_id TEXT NOT NULL, chunk_index INTEGER NOT NULL,
                content TEXT NOT NULL, embedding TEXT, created_at TEXT NOT NULL
            )
        """)
        connection.execute(
            "INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("legacy-indexed", "indexed.txt", "text/plain", 10, "ready", "indexed text", "2026-01-01", "session-a"),
        )
        connection.execute(
            "INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("legacy-pending", "pending.txt", "text/plain", 10, "ready", "pending text", "2026-01-02", "session-a"),
        )
        connection.execute(
            "INSERT INTO document_chunks VALUES (?, ?, ?, ?, ?, ?)",
            ("chunk-1", "legacy-indexed", 0, "indexed text", json.dumps([0.1, 0.2]), "2026-01-01"),
        )
        connection.execute(
            "INSERT INTO document_chunks VALUES (?, ?, ?, ?, ?, ?)",
            ("chunk-2", "legacy-pending", 0, "pending text", None, "2026-01-02"),
        )

    service.initialize_storage()
    documents = {item["id"]: item for item in service.list_documents("session-a")}
    assert documents["legacy-indexed"]["embedding_status"] == "indexed"
    assert documents["legacy-pending"]["embedding_status"] == "pending"
