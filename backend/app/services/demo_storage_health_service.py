from __future__ import annotations

import os
from pathlib import Path

from app.services import document_service


def _local_storage_status() -> str:
    root = document_service.UPLOAD_DIR
    target = root if root.exists() else root.parent
    try:
        return "ok" if target.exists() and target.is_dir() and os.access(target, os.R_OK | os.W_OK) else "unavailable"
    except OSError:
        return "unavailable"


def get_demo_storage_status(session_id: str) -> dict:
    """Return a lightweight, session-scoped health summary for the free demo.

    This function is read-only: it does not initialize tables, create directories,
    scan the full upload tree, or call external providers.
    """
    if not session_id:
        raise ValueError("A valid demo session is required.")

    database_status = "ok"
    sample_status = "not_initialized"
    sample_count = 0
    missing_sample_objects = 0
    embedding_counts = {"indexed": 0, "pending": 0, "indexing": 0, "failed": 0}
    document_count = 0

    db_path = Path(document_service.DB_PATH)
    if os.getenv("DATABASE_URL", "").strip() or not db_path.is_file():
        database_status = "unavailable"
    else:
        try:
            with document_service._connect() as connection:
                seed_table = connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'demo_seed_documents'"
                ).fetchone()
                if seed_table:
                    seeds = connection.execute(
                        "SELECT storage_key FROM demo_seed_documents WHERE session_id = ?",
                        (session_id,),
                    ).fetchall()
                    sample_count = len(seeds)
                    if sample_count:
                        storage = document_service.get_object_storage()
                        missing_sample_objects = sum(
                            1 for row in seeds if not storage.exists(row["storage_key"])
                        )
                        sample_status = "needs_recovery" if missing_sample_objects else (
                            "initialized" if sample_count == 6 else "partial"
                        )

                rows = connection.execute(
                    "SELECT embedding_status, COUNT(*) AS count FROM documents WHERE session_id = ? GROUP BY embedding_status",
                    (session_id,),
                ).fetchall()
                for row in rows:
                    status = row["embedding_status"] or "pending"
                    if status in embedding_counts:
                        embedding_counts[status] = int(row["count"])
                    document_count += int(row["count"])
        except Exception:
            database_status = "unavailable"
            sample_status = "unknown"

    object_storage_status = _local_storage_status()
    if object_storage_status != "ok" and database_status == "ok":
        sample_status = "storage_unavailable"

    if document_count == 0:
        embedding_status = "not_applicable"
    elif embedding_counts["failed"]:
        embedding_status = "failed"
    elif embedding_counts["indexing"]:
        embedding_status = "indexing"
    elif embedding_counts["pending"]:
        embedding_status = "pending"
    else:
        embedding_status = "indexed"

    return {
        "profile": "demo",
        "session": "valid",
        "checks": {
            "database": database_status,
            "object_storage": object_storage_status,
            "demo_corpus": sample_status,
            "embedding": embedding_status,
        },
        "demo_corpus": {
            "expected_count": 6,
            "initialized_count": sample_count,
            "missing_source_objects": missing_sample_objects,
        },
        "documents": {
            "total": document_count,
            **embedding_counts,
        },
        "storage_warning": "Render Free local storage is ephemeral. Data may be lost after restart, redeploy, or instance replacement.",
        "recovery_guidance": {
            "demo_corpus": "Use the explicit initialize/restore action to rebuild the six version-controlled demo documents.",
            "user_uploads": "User-uploaded files cannot be recovered from the repository if their local source objects are lost.",
            "session_data": "If the database and session are lost, create a new session. Previous conversations, uploads, and traces cannot be restored.",
            "embedding": "Pending or failed embeddings require an explicit reindex action and may call a paid provider. No embedding API is called by this status check.",
        },
    }
