import hashlib
import sqlite3

from app.storage.migration_manifest import MigrationManifest
from app.storage.storage_reconciliation import reconcile_storage, render_markdown_report


class MemoryStorage:
    def __init__(self, objects=None):
        self.objects = dict(objects or {})
        self.fail_list = False
        self.fail_get = set()

    def put(self, key, content):
        self.objects[key] = content

    def get(self, key):
        if key in self.fail_get:
            raise RuntimeError("provider credentials should not leak")
        if key not in self.objects:
            raise FileNotFoundError(key)
        return self.objects[key]

    def delete(self, key):
        self.objects.pop(key, None)

    def exists(self, key):
        return key in self.objects

    def list(self, prefix):
        if self.fail_list:
            raise RuntimeError("listing failed")
        return sorted(key for key in self.objects if key.startswith(prefix))


def _connection():
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute("CREATE TABLE documents (id TEXT, filename TEXT, size INTEGER)")
    return connection


def _manifest(tmp_path, document_id="doc-1", content=b"handbook", status="verified"):
    manifest = MigrationManifest.create(
        tmp_path / "manifest.json",
        source_database="test-database",
        source_files="test-files",
    )
    manifest.record_object(
        object_id=document_id,
        source_key=f"{document_id}.pdf",
        target_key=f"{document_id}.pdf",
        size=len(content),
        sha256=hashlib.sha256(content).hexdigest(),
        status=status,
    )
    return manifest


def test_reconciliation_reports_matching_document_and_manifest(tmp_path):
    content = b"handbook"
    connection = _connection()
    connection.execute("INSERT INTO documents VALUES (?, ?, ?)", ("doc-1", "handbook.pdf", len(content)))
    report = reconcile_storage(
        connection,
        MemoryStorage({"doc-1.pdf": content}),
        _manifest(tmp_path),
    )
    assert report["complete"] is True
    assert report["matched_count"] == 1
    assert report["issue_count"] == 0
    assert report["items"][0]["actual_sha256"] == hashlib.sha256(content).hexdigest()


def test_reconciliation_detects_missing_object_and_manifest_item(tmp_path):
    connection = _connection()
    connection.execute("INSERT INTO documents VALUES (?, ?, ?)", ("doc-2", "missing.txt", 10))
    report = reconcile_storage(connection, MemoryStorage(), _manifest(tmp_path, "other"))
    issues = report["items"][0]["issues"]
    assert "missing_object" in issues
    assert "manifest_missing" in issues


def test_reconciliation_detects_orphan_object(tmp_path):
    connection = _connection()
    report = reconcile_storage(connection, MemoryStorage({"orphan.pdf": b"orphan"}))
    assert report["items"][0]["status"] == "orphan_object"


def test_reconciliation_detects_size_and_checksum_mismatch(tmp_path):
    expected = b"original"
    connection = _connection()
    connection.execute("INSERT INTO documents VALUES (?, ?, ?)", ("doc-3", "file.pdf", len(expected)))
    manifest = _manifest(tmp_path, "doc-3", expected)
    report = reconcile_storage(connection, MemoryStorage({"doc-3.pdf": b"tampered"}), manifest)
    issues = report["items"][0]["issues"]
    assert "size_mismatch" in issues
    assert "checksum_mismatch" in issues


def test_unverified_manifest_is_reported(tmp_path):
    connection = _connection()
    content = b"unverified"
    connection.execute("INSERT INTO documents VALUES (?, ?, ?)", ("doc-4", "file.txt", len(content)))
    report = reconcile_storage(
        connection,
        MemoryStorage({"doc-4.txt": content}),
        _manifest(tmp_path, "doc-4", content, status="uploaded"),
    )
    assert "manifest_unverified" in report["items"][0]["issues"]


def test_listing_failure_marks_report_incomplete_and_does_not_claim_orphans(tmp_path):
    connection = _connection()
    storage = MemoryStorage({"orphan.pdf": b"orphan"})
    storage.fail_list = True
    report = reconcile_storage(connection, storage)
    assert report["complete"] is False
    assert report["items"] == []
    assert report["issue_count"] == 0


def test_single_object_verification_error_does_not_stop_other_objects(tmp_path):
    connection = _connection()
    connection.executemany(
        "INSERT INTO documents VALUES (?, ?, ?)",
        [("doc-5", "broken.txt", 3), ("doc-6", "healthy.txt", 3)],
    )
    storage = MemoryStorage({"doc-5.txt": b"bad", "doc-6.txt": b"yes"})
    storage.fail_get.add("doc-5.txt")
    report = reconcile_storage(connection, storage)
    assert report["complete"] is False
    assert "verification_error" in report["items"][0]["issues"]
    assert report["items"][1]["status"] == "matched"


def test_markdown_report_contains_summary_and_issues(tmp_path):
    connection = _connection()
    connection.execute("INSERT INTO documents VALUES (?, ?, ?)", ("doc-7", "missing.pdf", 5))
    report = reconcile_storage(connection, MemoryStorage())
    markdown = render_markdown_report(report)
    assert "Storage reconciliation report" in markdown
    assert "missing_object" in markdown
