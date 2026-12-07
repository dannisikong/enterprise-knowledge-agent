from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.services.chunking import split_text
from app.services.document_service import (
    DATA_DIR, DB_PATH, UPLOAD_DIR, MAX_CHUNKS_PER_DOCUMENT,
    _clean_text, _extract_text, _connect, get_object_storage, initialize_storage,
)

FIXTURE_DIR = Path(__file__).resolve().parents[2] / "evaluation" / "b2" / "documents"
FIXTURES = {
    "employee-handbook": "employee-handbook.md",
    "account-access-policy": "account-access-policy.md",
    "attendance-policy": "attendance-policy.md",
    "data-security-policy": "data-security-policy.md",
    "incident-response-policy": "incident-response-policy.md",
    "travel-expense-policy": "travel-expense-policy.md",
}


def _initialize_seed_table() -> None:
    with _connect() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS demo_seed_documents (
                session_id TEXT NOT NULL,
                fixture_key TEXT NOT NULL,
                document_id TEXT NOT NULL,
                storage_key TEXT NOT NULL,
                content_sha256 TEXT NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY (session_id, fixture_key),
                UNIQUE (document_id)
            )
        """)


def initialize_demo_corpus(session_id: str) -> dict:
    """Explicitly seed or restore the six versioned Markdown fixtures for one session.

    This operation never calls an embedding provider and never matches user uploads
    by filename. A stable fixture key is scoped to the authenticated session.
    """
    if not session_id:
        raise ValueError("A valid demo session is required.")
    if __import__("os").getenv("APP_ENV", "").strip().lower() == "demo":
        backend = __import__("os").getenv("STORAGE_BACKEND", "local").strip().lower()
        if backend != "local":
            raise ValueError("Demo corpus initialization requires local object storage.")

    initialize_storage()
    _initialize_seed_table()
    storage = get_object_storage()
    initialized, restored, unchanged = [], [], []

    for fixture_key, filename in FIXTURES.items():
        source_path = FIXTURE_DIR / filename
        if not source_path.is_file():
            raise RuntimeError(f"Demo fixture is missing: {filename}")
        content = source_path.read_bytes()
        digest = hashlib.sha256(content).hexdigest()
        extracted_text = _clean_text(_extract_text(content, ".md"))
        chunks = split_text(extracted_text)
        if not extracted_text or not chunks or len(chunks) > MAX_CHUNKS_PER_DOCUMENT:
            raise RuntimeError(f"Demo fixture could not be indexed: {filename}")

        with _connect() as connection:
            seed = connection.execute(
                "SELECT document_id, storage_key, content_sha256 FROM demo_seed_documents WHERE session_id = ? AND fixture_key = ?",
                (session_id, fixture_key),
            ).fetchone()

        now = datetime.now(timezone.utc).isoformat()
        if seed is None:
            document_id = str(uuid4())
            extension = ".md"
            storage_key = f"{document_id}{extension}"
            storage.put(storage_key, content)
            with _connect() as connection:
                connection.execute(
                    "INSERT INTO documents (id, filename, content_type, size, status, extracted_text, created_at, session_id, embedding_status, embedding_error) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (document_id, filename, "text/markdown", len(content), "ready", extracted_text, now, session_id, "pending", None),
                )
                connection.executemany(
                    "INSERT INTO document_chunks (id, document_id, chunk_index, content, embedding, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    [(str(uuid4()), document_id, index, chunk, None, now) for index, chunk in enumerate(chunks)],
                )
                connection.execute(
                    "INSERT INTO demo_seed_documents (session_id, fixture_key, document_id, storage_key, content_sha256, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (session_id, fixture_key, document_id, storage_key, digest, now),
                )
            initialized.append(filename)
            continue

        document_id, storage_key = seed["document_id"], seed["storage_key"]
        object_missing = not storage.exists(storage_key)
        with _connect() as connection:
            document = connection.execute(
                "SELECT id FROM documents WHERE id = ? AND session_id = ?",
                (document_id, session_id),
            ).fetchone()
            chunk_count = connection.execute(
                "SELECT COUNT(*) AS count FROM document_chunks WHERE document_id = ?",
                (document_id,),
            ).fetchone()["count"]

        if not object_missing and document is not None and chunk_count:
            unchanged.append(filename)
            continue

        if object_missing:
            storage.put(storage_key, content)

        with _connect() as connection:
            if document is None:
                connection.execute(
                    "INSERT INTO documents (id, filename, content_type, size, status, extracted_text, created_at, session_id, embedding_status, embedding_error) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (document_id, filename, "text/markdown", len(content), "ready", extracted_text, now, session_id, "pending", None),
                )
            else:
                connection.execute(
                    "UPDATE documents SET extracted_text = ?, size = ?, status = 'ready' WHERE id = ? AND session_id = ?",
                    (extracted_text, len(content), document_id, session_id),
                )
            if not chunk_count:
                connection.execute(
                    "DELETE FROM document_chunks WHERE document_id = ?",
                    (document_id,),
                )
                connection.executemany(
                    "INSERT INTO document_chunks (id, document_id, chunk_index, content, embedding, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    [(str(uuid4()), document_id, index, chunk, None, now) for index, chunk in enumerate(chunks)],
                )
                connection.execute(
                    "UPDATE documents SET embedding_status = 'pending', embedding_error = NULL WHERE id = ? AND session_id = ?",
                    (document_id, session_id),
                )
        restored.append(filename)

    return {
        "total": len(FIXTURES),
        "initialized_count": len(initialized),
        "restored_count": len(restored),
        "unchanged_count": len(unchanged),
        "initialized": initialized,
        "restored": restored,
        "unchanged": unchanged,
        "embedding": "not_requested",
    }
