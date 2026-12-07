from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from app.storage.demo_backup import (
    DemoBackupError,
    _validate_object_key,
    backup_demo_data,
    restore_demo_backup,
    validate_demo_runtime_configuration,
)
from app.storage.object_storage import LocalObjectStorage


def _source_data(tmp_path: Path) -> tuple[Path, Path]:
    database = tmp_path / "source" / "knowledge.db"
    database.parent.mkdir(parents=True)
    connection = sqlite3.connect(database)
    connection.execute("CREATE TABLE sample (id INTEGER PRIMARY KEY, value TEXT NOT NULL)")
    connection.execute("INSERT INTO sample(value) VALUES (?)", ("backup me",))
    connection.commit()
    connection.close()

    objects = tmp_path / "source" / "uploads"
    storage = LocalObjectStorage(objects)
    storage.put("session-a/document-1/source.txt", b"source document bytes")
    storage.put("session-b/document-2/source.pdf", b"%PDF-demo-bytes")
    return database, objects


def test_demo_backup_and_restore_round_trip_sqlite_and_local_objects(tmp_path):
    database, objects = _source_data(tmp_path)
    backup_directory = tmp_path / "backup"
    restore_directory = tmp_path / "restored"
    key = bytes(range(32))

    result = backup_demo_data(
        backup_directory,
        database_path=database,
        objects_directory=objects,
        encryption_key=key,
        key_reference="TEST_BACKUP_KEY",
    )

    assert result["status"] == "completed"
    assert result["objects_count"] == 2
    manifest = json.loads((backup_directory / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "completed"
    assert manifest["source"] == {"database": "sqlite", "object_storage": "local"}
    assert {item["component"] for item in manifest["artifacts"]} == {"database", "objects"}
    assert all(item["encryption"]["algorithm"] == "AES-256-GCM" for item in manifest["artifacts"])
    assert b"backup me" not in (backup_directory / "database/knowledge.db.enc").read_bytes()

    restored = restore_demo_backup(backup_directory, restore_directory, encryption_key=key)
    assert restored["status"] == "completed"
    connection = sqlite3.connect(restore_directory / "knowledge.db")
    try:
        assert connection.execute("SELECT value FROM sample").fetchone()[0] == "backup me"
        assert connection.execute("PRAGMA quick_check").fetchone()[0] == "ok"
    finally:
        connection.close()

    restored_objects = LocalObjectStorage(restore_directory / "uploads")
    assert restored_objects.get("session-a/document-1/source.txt") == b"source document bytes"
    assert restored_objects.get("session-b/document-2/source.pdf") == b"%PDF-demo-bytes"


def test_demo_backup_supports_empty_object_storage(tmp_path):
    database, _objects = _source_data(tmp_path)
    result = backup_demo_data(
        tmp_path / "backup",
        database_path=database,
        objects_directory=tmp_path / "no-uploads",
        encryption_key=b"k" * 32,
    )
    assert result["status"] == "completed"
    assert result["objects_count"] == 0

    restored = tmp_path / "restored-empty"
    restore_demo_backup(tmp_path / "backup", restored, encryption_key=b"k" * 32)
    assert (restored / "uploads").is_dir()
    assert list((restored / "uploads").iterdir()) == []


def test_demo_backup_refuses_existing_output_and_cleans_failed_staging(tmp_path, monkeypatch):
    database, objects = _source_data(tmp_path)
    existing = tmp_path / "existing"
    existing.mkdir()
    with pytest.raises(DemoBackupError, match="already exists"):
        backup_demo_data(
            existing,
            database_path=database,
            objects_directory=objects,
            encryption_key=b"k" * 32,
        )

    import app.storage.demo_backup as module

    def fail_archive(*_args, **_kwargs):
        raise DemoBackupError("simulated archive failure")

    monkeypatch.setattr(module, "_create_objects_archive", fail_archive)
    with pytest.raises(DemoBackupError, match="simulated"):
        backup_demo_data(
            tmp_path / "failed-backup",
            database_path=database,
            objects_directory=objects,
            encryption_key=b"k" * 32,
        )
    assert not (tmp_path / "failed-backup").exists()
    assert not list(tmp_path.glob(".failed-backup.backup-*"))


def test_restore_refuses_to_overwrite_existing_directory(tmp_path):
    database, objects = _source_data(tmp_path)
    backup = tmp_path / "backup"
    backup_demo_data(
        backup,
        database_path=database,
        objects_directory=objects,
        encryption_key=b"r" * 32,
    )
    destination = tmp_path / "existing-restore"
    destination.mkdir()
    marker = destination / "keep.txt"
    marker.write_text("keep", encoding="utf-8")

    with pytest.raises(DemoBackupError, match="refusing to overwrite"):
        restore_demo_backup(backup, destination, encryption_key=b"r" * 32)
    assert marker.read_text(encoding="utf-8") == "keep"


def test_restore_rejects_wrong_key_and_does_not_publish_partial_data(tmp_path):
    database, objects = _source_data(tmp_path)
    backup = tmp_path / "backup"
    backup_demo_data(
        backup,
        database_path=database,
        objects_directory=objects,
        encryption_key=b"a" * 32,
    )

    destination = tmp_path / "wrong-key-restore"
    with pytest.raises(Exception):
        restore_demo_backup(backup, destination, encryption_key=b"b" * 32)
    assert not destination.exists()
    assert not list(tmp_path.glob(".wrong-key-restore.restore-*"))


def test_restore_detects_ciphertext_tampering(tmp_path):
    database, objects = _source_data(tmp_path)
    backup = tmp_path / "backup"
    backup_demo_data(
        backup,
        database_path=database,
        objects_directory=objects,
        encryption_key=b"c" * 32,
    )
    artifact = backup / "objects/objects.tar.enc"
    changed = bytearray(artifact.read_bytes())
    changed[len(changed) // 2] ^= 0x01
    artifact.write_bytes(changed)

    destination = tmp_path / "tampered-restore"
    with pytest.raises(DemoBackupError, match="SHA-256"):
        restore_demo_backup(backup, destination, encryption_key=b"c" * 32)
    assert not destination.exists()


def test_restore_rejects_corrupted_manifest(tmp_path):
    database, objects = _source_data(tmp_path)
    backup = tmp_path / "backup"
    backup_demo_data(
        backup,
        database_path=database,
        objects_directory=objects,
        encryption_key=b"d" * 32,
    )
    (backup / "manifest.json").write_text("{not-json", encoding="utf-8")

    with pytest.raises(DemoBackupError, match="manifest"):
        restore_demo_backup(backup, tmp_path / "restore", encryption_key=b"d" * 32)


@pytest.mark.parametrize("key", ["../escape", "/absolute", "a//b", "a/./b", "a/../b", r"a\\b"])
def test_object_archive_key_validation_rejects_path_traversal(key):
    with pytest.raises(DemoBackupError):
        _validate_object_key(key)


def test_demo_runtime_requires_local_sqlite_profile(monkeypatch):
    monkeypatch.setenv("APP_ENV", "demo")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    validate_demo_runtime_configuration()

    monkeypatch.setenv("DATABASE_URL", "sqlite:///unexpected.db")
    with pytest.raises(DemoBackupError, match="DATABASE_URL"):
        validate_demo_runtime_configuration()

    monkeypatch.delenv("DATABASE_URL")
    monkeypatch.setenv("STORAGE_BACKEND", "r2")
    with pytest.raises(DemoBackupError, match="STORAGE_BACKEND"):
        validate_demo_runtime_configuration()
