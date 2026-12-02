from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.storage.backup_manifest import BackupManifest
from app.storage.backup_storage import LocalBackupArtifactStorage
from app.storage.object_storage import LocalObjectStorage
from app.storage.postgres_backup import backup_postgres_database
from app.storage.r2_object_backup import backup_r2_objects
from app.storage.restore_drill import (
    RestoreError,
    _isolated_database_options,
    restore_postgres_backup,
    restore_r2_objects,
)


class FakeObjectSource:
    def __init__(self, objects):
        self.objects = dict(objects)

    def list(self, prefix):
        return sorted(key for key in self.objects if key.startswith(prefix))

    def get(self, key):
        return self.objects[key]


def _started_manifest(path):
    manifest = BackupManifest.create(path)
    manifest.start()
    return manifest


def test_restore_object_snapshot_to_new_prefix_and_verify_checksums(tmp_path):
    source = FakeObjectSource({
        "docs/a.pdf": b"pdf bytes",
        "docs/nested/b.txt": b"text bytes",
    })
    backup = LocalBackupArtifactStorage(tmp_path / "backup")
    manifest = _started_manifest(tmp_path / "manifest.json")
    key = bytes(range(32))
    backup_r2_objects(source, backup, manifest, prefix="docs/", encryption_key=key)

    restored = LocalObjectStorage(tmp_path / "restored")
    report = restore_r2_objects(
        manifest, backup, restored,
        destination_prefix="restore-drill/run-1",
        encryption_key=key,
    )

    assert report == {
        "status": "completed",
        "total": 2,
        "restored": 2,
        "failed": 0,
        "failures": [],
    }
    assert restored.get("restore-drill/run-1/docs/a.pdf") == b"pdf bytes"
    assert restored.get("restore-drill/run-1/docs/nested/b.txt") == b"text bytes"


def test_object_restore_refuses_nonempty_destination_prefix(tmp_path):
    source = FakeObjectSource({"a.txt": b"hello"})
    backup = LocalBackupArtifactStorage(tmp_path / "backup")
    manifest = _started_manifest(tmp_path / "manifest.json")
    key = b"a" * 32
    backup_r2_objects(source, backup, manifest, encryption_key=key)
    destination = LocalObjectStorage(tmp_path / "restored")
    destination.put("restore/run/existing.txt", b"keep")

    with pytest.raises(RestoreError, match="must be empty"):
        restore_r2_objects(
            manifest, backup, destination,
            destination_prefix="restore/run",
            encryption_key=key,
        )
    assert destination.get("restore/run/existing.txt") == b"keep"


def test_object_restore_rejects_wrong_key_and_corrupted_index(tmp_path):
    source = FakeObjectSource({"a.txt": b"hello"})
    backup = LocalBackupArtifactStorage(tmp_path / "backup")
    manifest = _started_manifest(tmp_path / "manifest.json")
    key = b"b" * 32
    backup_r2_objects(source, backup, manifest, encryption_key=key)
    destination = LocalObjectStorage(tmp_path / "restored")

    with pytest.raises(Exception):
        restore_r2_objects(
            manifest, backup, destination,
            destination_prefix="restore/wrong-key",
            encryption_key=b"c" * 32,
        )
    assert destination.list("restore/wrong-key/") == []

    index = next(item for item in manifest.payload["artifacts"] if item["key"].startswith("objects/index/"))
    index_path = backup.root / index["key"]
    index_path.write_bytes(b"tampered")
    with pytest.raises(RestoreError, match="size or SHA-256"):
        restore_r2_objects(
            manifest, backup, destination,
            destination_prefix="restore/corrupt-index",
            encryption_key=key,
        )


def test_object_restore_rejects_unsafe_snapshot_keys(tmp_path):
    source = FakeObjectSource({"a.txt": b"hello"})
    backup = LocalBackupArtifactStorage(tmp_path / "backup")
    manifest = _started_manifest(tmp_path / "manifest.json")
    key = b"d" * 32
    backup_r2_objects(source, backup, manifest, encryption_key=key)

    index = next(item for item in manifest.payload["artifacts"] if item["key"].startswith("objects/index/"))
    from app.storage.postgres_backup import decrypt_backup_file, _encrypt_stream
    import io

    encrypted = backup.root / index["key"]
    plaintext = tmp_path / "index.json"
    decrypt_backup_file(encrypted, plaintext, key)
    payload = json.loads(plaintext.read_text())
    entry = payload["objects"].pop("a.txt")
    payload["objects"]["../outside.txt"] = entry
    changed = tmp_path / "changed.json"
    changed.write_text(json.dumps(payload), encoding="utf-8")
    changed_encrypted = tmp_path / "changed.enc"
    with changed.open("rb") as src, changed_encrypted.open("wb") as dst:
        _encrypt_stream(src, dst, key)
    encrypted.write_bytes(changed_encrypted.read_bytes())
    index["size"] = encrypted.stat().st_size
    index["sha256"] = hashlib.sha256(encrypted.read_bytes()).hexdigest()

    destination = LocalObjectStorage(tmp_path / "restored")
    report = restore_r2_objects(
        manifest, backup, destination,
        destination_prefix="restore/safe",
        encryption_key=key,
    )
    assert report["status"] == "partial"
    assert report["failed"] == 1
    assert destination.list("restore/safe/") == []


def test_restore_target_requires_explicit_isolated_database_name_and_host():
    with pytest.raises(RestoreError, match="eka_restore_"):
        _isolated_database_options(
            "postgresql+psycopg://user:password@localhost:5432/production"
        )
    with pytest.raises(RestoreError, match="host"):
        _isolated_database_options(
            "postgresql+psycopg://user:password@db.example.com:5432/eka_restore_test"
        )


def test_restore_target_options_do_not_put_password_in_arguments():
    arguments, environment, passfile = _isolated_database_options(
        "postgresql+psycopg://restore-user:p%40ss%3Aword@127.0.0.1:5432/eka_restore_ci?sslmode=disable"
    )
    assert "p@ss:word" not in " ".join(arguments)
    assert environment["PGSSLMODE"] == "disable"
    assert "127.0.0.1:5432:eka_restore_ci:restore-user:p@ss\\:word" in passfile


def test_postgres_restore_refuses_nonempty_database(tmp_path, monkeypatch):
    database_url = os.getenv("DATABASE_URL", "")
    if not database_url.startswith(("postgres://", "postgresql://", "postgresql+psycopg://")):
        pytest.skip("PostgreSQL integration database is not configured.")
    url = make_url(database_url)
    if url.host not in {"localhost", "127.0.0.1", "::1"}:
        pytest.skip("This safety test requires a local PostgreSQL database.")
    target_database = "eka_restore_nonempty_" + uuid.uuid4().hex[:8]
    admin_url = url.set(database="postgres")
    admin_engine = create_engine(admin_url)
    try:
        with admin_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            connection.execute(text(f'CREATE DATABASE "{target_database}"'))
    finally:
        admin_engine.dispose()
    target_url = url.set(database=target_database).render_as_string(hide_password=False)
    engine = create_engine(target_url)
    try:
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE IF NOT EXISTS existing_table (id integer)"))
    finally:
        engine.dispose()

    manifest = _started_manifest(tmp_path / "manifest.json")
    artifact_path = tmp_path / "fake.dump.enc"
    artifact_path.write_bytes(b"encrypted-placeholder")
    manifest.record_artifact(
        artifact_id="database-test", component="database", storage="test",
        key="database/test.dump.enc", size=artifact_path.stat().st_size,
        sha256=hashlib.sha256(artifact_path.read_bytes()).hexdigest(),
        status="encrypted", encryption_status="encrypted",
        encryption_algorithm="AES-256-GCM", key_reference="TEST_KEY",
    )
    storage = LocalBackupArtifactStorage(tmp_path / "backup")
    storage.put_file("database/test.dump.enc", artifact_path)
    try:
        with pytest.raises(RestoreError, match="not empty"):
            restore_postgres_backup(
                manifest, storage, target_url,
                encryption_key=b"x" * 32,
            )
    finally:
        cleanup_engine = create_engine(admin_url)
        try:
            with cleanup_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
                connection.execute(text(f'DROP DATABASE IF EXISTS "{target_database}" WITH (FORCE)'))
        finally:
            cleanup_engine.dispose()


def test_real_postgres_backup_restores_into_new_isolated_database(tmp_path, monkeypatch):
    database_url = os.getenv("DATABASE_URL", "")
    if not database_url.startswith(("postgres://", "postgresql://", "postgresql+psycopg://")):
        pytest.skip("PostgreSQL integration database is not configured.")
    if not shutil.which("pg_dump") or not shutil.which("pg_restore"):
        pytest.skip("PostgreSQL client tools are not installed.")
    source_url = make_url(database_url)
    if source_url.host not in {"localhost", "127.0.0.1", "::1"}:
        pytest.skip("This integration test requires a local PostgreSQL service.")

    source_engine = create_engine(database_url)
    table_name = "restore_drill_source_" + uuid.uuid4().hex[:8]
    try:
        with source_engine.begin() as connection:
            connection.execute(text(f'CREATE TABLE "{table_name}" (id integer PRIMARY KEY, note text NOT NULL)'))
            connection.execute(
                text(f'INSERT INTO "{table_name}" (id, note) VALUES (1, \'restore-ok\'), (2, \'checksum-ok\')')
            )
    finally:
        source_engine.dispose()

    target_database = "eka_restore_" + uuid.uuid4().hex[:12]
    admin_url = source_url.set(database="postgres")
    admin_engine = create_engine(admin_url)
    try:
        with admin_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            connection.execute(text(f'CREATE DATABASE "{target_database}"'))
    finally:
        admin_engine.dispose()
    target_url = source_url.set(database=target_database).render_as_string(hide_password=False)

    key = bytes(range(32))
    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY", __import__("base64").b64encode(key).decode("ascii"))
    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY_ID", "CI_RESTORE_KEY")
    manifest = _started_manifest(tmp_path / "manifest.json")
    storage = LocalBackupArtifactStorage(tmp_path / "backup")
    backup_postgres_database(database_url, storage, manifest, encryption_key=key)

    report = restore_postgres_backup(
        manifest, storage, target_url, encryption_key=key
    )
    assert report["status"] == "completed"
    assert table_name in report["tables"]

    restored_engine = create_engine(target_url)
    try:
        with restored_engine.connect() as connection:
            rows = connection.execute(text(f'SELECT id, note FROM "{table_name}" ORDER BY id')).all()
        assert rows == [(1, "restore-ok"), (2, "checksum-ok")]
    finally:
        restored_engine.dispose()
        cleanup_engine = create_engine(admin_url)
        try:
            with cleanup_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
                connection.execute(text(f'DROP DATABASE IF EXISTS "{target_database}" WITH (FORCE)'))
        finally:
            cleanup_engine.dispose()
            cleanup_source = create_engine(database_url)
            try:
                with cleanup_source.begin() as connection:
                    connection.execute(text(f'DROP TABLE IF EXISTS "{table_name}"'))
            finally:
                cleanup_source.dispose()
