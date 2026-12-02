import sqlite3

from app.storage.migration_preflight import inspect_migration_source, render_markdown_report


def _database(path, documents=(), chunks=()):
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.executescript(
        """
        CREATE TABLE documents (
            id TEXT PRIMARY KEY,
            filename TEXT NOT NULL,
            size INTEGER,
            status TEXT,
            embedding_status TEXT
        );
        CREATE TABLE document_chunks (
            id TEXT PRIMARY KEY,
            document_id TEXT NOT NULL,
            embedding TEXT
        );
        """
    )
    connection.executemany(
        "INSERT INTO documents (id, filename, size, status, embedding_status) VALUES (?, ?, ?, ?, ?)",
        documents,
    )
    connection.executemany(
        "INSERT INTO document_chunks (id, document_id, embedding) VALUES (?, ?, ?)",
        chunks,
    )
    connection.commit()
    connection.close()


def test_preflight_reports_verified_files_and_database_inventory(tmp_path):
    db = tmp_path / "knowledge.db"
    uploads = tmp_path / "uploads"
    uploads.mkdir()
    content = b"employee handbook"
    (uploads / "doc-1.pdf").write_bytes(content)
    _database(
        db,
        [("doc-1", "handbook.pdf", len(content), "ready", "indexed")],
        [("chunk-1", "doc-1", "[0.1,0.2]")],
    )
    connection = sqlite3.connect(db)
    connection.row_factory = sqlite3.Row
    report = inspect_migration_source(connection, uploads, sqlite_database_path=db)
    connection.close()

    assert report["complete"] is True
    assert report["ready_for_migration"] is True
    assert report["documents"]["files_verified"] == 1
    assert report["documents"]["chunk_count"] == 1
    assert report["documents"]["embedding_status_counts"] == {"indexed": 1}
    assert report["documents"]["items"][0]["source_sha256"]


def test_preflight_blocks_missing_and_size_mismatched_files(tmp_path):
    db = tmp_path / "knowledge.db"
    uploads = tmp_path / "uploads"
    uploads.mkdir()
    (uploads / "doc-2.txt").write_bytes(b"short")
    _database(
        db,
        [
            ("doc-2", "notes.txt", 100, "ready", "pending"),
            ("doc-3", "missing.pdf", 20, "ready", "failed"),
        ],
    )
    connection = sqlite3.connect(db)
    connection.row_factory = sqlite3.Row
    report = inspect_migration_source(connection, uploads, sqlite_database_path=db)
    connection.close()

    assert report["ready_for_migration"] is False
    assert report["documents"]["files_size_mismatch"] == 1
    assert report["documents"]["files_missing"] == 1
    codes = {item["code"] for item in report["blockers"]}
    assert "source_file_size_mismatch" in codes
    assert "source_file_missing" in codes


def test_preflight_warns_about_missing_chunks_and_embeddings(tmp_path):
    db = tmp_path / "knowledge.db"
    uploads = tmp_path / "uploads"
    uploads.mkdir()
    content = b"no chunks"
    (uploads / "doc-4.txt").write_bytes(content)
    _database(db, [("doc-4", "notes.txt", len(content), "ready", "pending")])
    connection = sqlite3.connect(db)
    connection.row_factory = sqlite3.Row
    report = inspect_migration_source(connection, uploads, sqlite_database_path=db)
    connection.close()

    warning_codes = {item["code"] for item in report["warnings"]}
    assert "documents_without_chunks" in warning_codes
    assert report["ready_for_migration"] is True


def test_preflight_blocks_missing_upload_directory(tmp_path):
    db = tmp_path / "knowledge.db"
    _database(db)
    connection = sqlite3.connect(db)
    connection.row_factory = sqlite3.Row
    report = inspect_migration_source(connection, tmp_path / "does-not-exist", sqlite_database_path=db)
    connection.close()

    assert report["ready_for_migration"] is False
    assert "source_directory_missing" in {item["code"] for item in report["blockers"]}


def test_markdown_report_contains_inventory_and_blockers():
    report = {
        "generated_at": "2026-12-02T00:00:00+00:00",
        "source_engine": "sqlite",
        "complete": True,
        "ready_for_migration": False,
        "database": {"table_counts": {"documents": 2}},
        "documents": {
            "total": 2,
            "chunk_count": 3,
            "files_verified": 1,
            "files_missing": 1,
            "files_size_mismatch": 0,
            "files_unreadable": 0,
            "chunks_without_embeddings": 1,
            "items": [],
        },
        "blockers": [{"code": "source_file_missing", "message": "A source file is missing."}],
        "warnings": [],
    }
    markdown = render_markdown_report(report)
    assert "Production migration preflight report" in markdown
    assert "source_file_missing" in markdown
    assert "| documents | 2 |" in markdown


def test_preflight_detects_orphan_chunks_as_blocker(tmp_path):
    db = tmp_path / "knowledge.db"
    uploads = tmp_path / "uploads"
    uploads.mkdir()
    _database(db, [], [("orphan-1", "missing-document", None)])
    connection = sqlite3.connect(db)
    connection.row_factory = sqlite3.Row
    report = inspect_migration_source(connection, uploads, sqlite_database_path=db)
    connection.close()

    assert report["documents"]["orphan_chunk_count"] == 1
    assert report["ready_for_migration"] is False
    assert "orphan_chunks_detected" in {item["code"] for item in report["blockers"]}


def test_preflight_continues_after_missing_tables_without_aborting_connection(tmp_path):
    db = tmp_path / "knowledge.db"
    connection = sqlite3.connect(db)
    connection.row_factory = sqlite3.Row
    connection.execute(
        "CREATE TABLE documents (id TEXT PRIMARY KEY, filename TEXT, size INTEGER, status TEXT)"
    )
    connection.execute(
        "INSERT INTO documents (id, filename, size, status) VALUES ('doc-1', 'one.txt', 0, 'ready')"
    )
    connection.commit()
    uploads = tmp_path / "uploads"
    uploads.mkdir()

    report = inspect_migration_source(connection, uploads, sqlite_database_path=db)
    # A later statement must still work even though several inventory tables are absent.
    assert connection.execute("SELECT 1").fetchone()[0] == 1
    connection.close()

    assert report["complete"] is False
    assert any(item["table"] == "document_chunks" for item in report["database"]["missing_or_unreadable_tables"])
