import hashlib
import sqlite3

from app.storage.migration_manifest import MigrationManifest
from app.storage.r2_file_migration import migrate_local_files


class MemoryStorage:
    def __init__(self):
        self.objects = {}
        self.corrupt_reads = False
        self.unavailable = False
        self.fail_put = False

    def put(self, key, content):
        if self.fail_put:
            raise RuntimeError("provider unavailable")
        self.objects[key] = content

    def get(self, key):
        if self.unavailable:
            raise RuntimeError("provider unavailable")
        value = self.objects[key]
        return value + b"corrupt" if self.corrupt_reads else value

    def delete(self, key):
        self.objects.pop(key, None)

    def exists(self, key):
        return key in self.objects

    def list(self, prefix):
        return sorted(key for key in self.objects if key.startswith(prefix))


def _connection():
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute("CREATE TABLE documents (id TEXT, filename TEXT, size INTEGER)")
    return connection


def _manifest(tmp_path):
    return MigrationManifest.create(
        tmp_path / "manifest.json", source_database="test-database", source_files="test-uploads",
    )


def test_migrates_and_verifies_local_files(tmp_path):
    source = tmp_path / "uploads"
    source.mkdir()
    content = b"employee handbook"
    (source / "doc-1.pdf").write_bytes(content)
    connection = _connection()
    connection.execute("INSERT INTO documents VALUES (?, ?, ?)", ("doc-1", "handbook.pdf", len(content)))
    storage = MemoryStorage()
    manifest = _manifest(tmp_path)

    report = migrate_local_files(connection, source, storage, manifest)

    assert report == {"total": 1, "verified": 1, "skipped": 0, "failed": 0, "failures": []}
    assert storage.objects["doc-1.pdf"] == content
    item = manifest.payload["objects"]["items"]["doc-1"]
    assert item["status"] == "verified"
    assert item["sha256"] == hashlib.sha256(content).hexdigest()


def test_verified_object_is_skipped_on_repeat_run(tmp_path):
    source = tmp_path / "uploads"
    source.mkdir()
    content = b"repeatable"
    (source / "doc-2.txt").write_bytes(content)
    connection = _connection()
    connection.execute("INSERT INTO documents VALUES (?, ?, ?)", ("doc-2", "notes.txt", len(content)))
    storage = MemoryStorage()
    manifest = _manifest(tmp_path)

    first = migrate_local_files(connection, source, storage, manifest)
    second = migrate_local_files(connection, source, storage, manifest)

    assert first["verified"] == 1
    assert second["skipped"] == 1
    assert second["failed"] == 0


def test_missing_source_is_recorded_without_fake_checksum(tmp_path):
    source = tmp_path / "uploads"
    source.mkdir()
    connection = _connection()
    connection.execute("INSERT INTO documents VALUES (?, ?, ?)", ("doc-3", "missing.pdf", 12))
    manifest = _manifest(tmp_path)

    report = migrate_local_files(connection, source, MemoryStorage(), manifest)

    assert report["failed"] == 1
    item = manifest.payload["objects"]["items"]["doc-3"]
    assert item["status"] == "failed"
    assert item["sha256"] is None
    assert item["size"] is None


def test_checksum_mismatch_is_not_marked_verified(tmp_path):
    source = tmp_path / "uploads"
    source.mkdir()
    content = b"original"
    (source / "doc-4.pdf").write_bytes(content)
    connection = _connection()
    connection.execute("INSERT INTO documents VALUES (?, ?, ?)", ("doc-4", "original.pdf", len(content)))
    storage = MemoryStorage()
    storage.corrupt_reads = True
    manifest = _manifest(tmp_path)

    report = migrate_local_files(connection, source, storage, manifest)

    assert report["failed"] == 1
    assert manifest.payload["objects"]["items"]["doc-4"]["status"] == "failed"


def test_one_failed_file_does_not_stop_later_files(tmp_path):
    source = tmp_path / "uploads"
    source.mkdir()
    (source / "doc-5.pdf").write_bytes(b"missing from metadata")
    (source / "doc-6.txt").write_bytes(b"available")
    connection = _connection()
    connection.executemany(
        "INSERT INTO documents VALUES (?, ?, ?)",
        [("doc-5", "missing.pdf", 999), ("doc-6", "available.txt", 9)],
    )
    storage = MemoryStorage()
    manifest = _manifest(tmp_path)

    report = migrate_local_files(connection, source, storage, manifest)

    assert report["failed"] == 1
    assert report["verified"] == 1
    assert storage.objects["doc-6.txt"] == b"available"



def test_failed_retry_does_not_leave_previous_verified_status(tmp_path):
    source = tmp_path / "uploads"
    source.mkdir()
    content = b"retry this"
    (source / "doc-7.txt").write_bytes(content)
    connection = _connection()
    connection.execute("INSERT INTO documents VALUES (?, ?, ?)", ("doc-7", "retry.txt", len(content)))
    storage = MemoryStorage()
    manifest = _manifest(tmp_path)

    first = migrate_local_files(connection, source, storage, manifest)
    assert first["verified"] == 1

    storage.unavailable = True
    storage.fail_put = True
    second = migrate_local_files(connection, source, storage, manifest)

    assert second["failed"] == 1
    assert manifest.payload["objects"]["items"]["doc-7"]["status"] == "failed"
    assert manifest.payload["objects"]["status"] != "verified"
