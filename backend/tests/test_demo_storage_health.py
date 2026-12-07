from app.services import demo_corpus_service, document_service
from app.services.demo_storage_health_service import get_demo_storage_status


def configure(tmp_path, monkeypatch):
    monkeypatch.setattr(document_service, "DATA_DIR", tmp_path)
    monkeypatch.setattr(document_service, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.setattr(document_service, "DB_PATH", tmp_path / "knowledge.db")
    monkeypatch.setenv("APP_ENV", "demo")
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.delenv("DATABASE_URL", raising=False)


def test_status_reports_uninitialized_corpus_and_no_embedding_work(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)
    document_service.initialize_storage()
    calls = []
    monkeypatch.setattr(document_service, "create_embeddings", lambda chunks: calls.append(chunks))

    status = get_demo_storage_status("session-a")

    assert status["checks"]["database"] == "ok"
    assert status["checks"]["demo_corpus"] == "not_initialized"
    assert status["checks"]["embedding"] == "not_applicable"
    assert status["demo_corpus"]["expected_count"] == 6
    assert calls == []


def test_status_reports_initialized_corpus_and_pending_embeddings(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)
    demo_corpus_service.initialize_demo_corpus("session-a")

    status = get_demo_storage_status("session-a")

    assert status["checks"]["demo_corpus"] == "initialized"
    assert status["demo_corpus"]["initialized_count"] == 6
    assert status["checks"]["embedding"] == "pending"
    assert status["documents"]["pending"] == 6


def test_status_detects_missing_sample_object_without_repairing_it(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)
    demo_corpus_service.initialize_demo_corpus("session-a")
    with document_service._connect() as connection:
        row = connection.execute(
            "SELECT storage_key FROM demo_seed_documents WHERE session_id = ? LIMIT 1",
            ("session-a",),
        ).fetchone()
    storage = document_service.get_object_storage()
    storage.delete(row["storage_key"])

    status = get_demo_storage_status("session-a")

    assert status["checks"]["demo_corpus"] == "needs_recovery"
    assert status["demo_corpus"]["missing_source_objects"] == 1
    assert not storage.exists(row["storage_key"])


def test_status_reports_missing_database_without_creating_it(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)

    status = get_demo_storage_status("session-a")

    assert status["checks"]["database"] == "unavailable"
    assert not document_service.DB_PATH.exists()
