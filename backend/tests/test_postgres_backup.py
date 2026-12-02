from __future__ import annotations

import hashlib
import io
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from app.storage.backup_manifest import BackupManifest
from app.storage.postgres_backup import (
    BackupError,
    LocalBackupStorage,
    backup_postgres_database,
    decrypt_backup_file,
)


class FakeProcess:
    def __init__(self, payload: bytes, return_code: int = 0):
        self.stdout = io.BytesIO(payload)
        self.return_code = return_code

    def wait(self):
        return self.return_code

    def poll(self):
        return self.return_code

    def kill(self):
        self.return_code = -9


def _database_url():
    return "postgresql+psycopg://backup-user:p%40ss%3Aword@db.example.test:5433/knowledge?sslmode=require"


def test_postgres_backup_encrypts_streams_and_records_manifest(tmp_path, monkeypatch):
    key = bytes(range(32))
    dump_bytes = b"fake-postgres-custom-dump" * 100
    calls = {}

    def fake_popen(command, **kwargs):
        calls["command"] = command
        calls["env"] = kwargs["env"]
        calls["shell"] = kwargs["shell"]
        passfile = Path(kwargs["env"]["PGPASSFILE"])
        calls["passfile_mode"] = passfile.stat().st_mode & 0o777
        calls["passfile"] = passfile.read_text(encoding="utf-8")
        return FakeProcess(dump_bytes)

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    manifest = BackupManifest.create(tmp_path / "manifest.json")
    manifest.start()
    storage = LocalBackupStorage(tmp_path / "backup")

    result = backup_postgres_database(
        _database_url(),
        storage,
        manifest,
        encryption_key=key,
        key_reference="BACKUP_ENCRYPTION_KEY_ID",
    )

    encrypted_path = tmp_path / "backup" / result.artifact_key
    assert encrypted_path.is_file()
    assert encrypted_path.read_bytes() != dump_bytes
    assert result.sha256 == hashlib.sha256(encrypted_path.read_bytes()).hexdigest()
    assert result.size == encrypted_path.stat().st_size
    assert calls["shell"] is False
    assert "--no-password" in calls["command"]
    assert "--file" not in calls["command"]
    assert "p@ss:word" not in " ".join(calls["command"])
    assert calls["env"]["PGSSLMODE"] == "require"
    assert "DATABASE_URL" not in calls["env"]
    assert "PGPASSWORD" not in calls["env"]
    assert calls["passfile_mode"] == 0o600
    assert "db.example.test:5433:knowledge:backup-user:p@ss\\:word" in calls["passfile"]

    restored_dump = tmp_path / "restored.dump"
    decrypt_backup_file(encrypted_path, restored_dump, key)
    assert restored_dump.read_bytes() == dump_bytes

    artifact = manifest.payload["artifacts"][0]
    assert artifact["status"] == "encrypted"
    assert artifact["sha256"] == result.sha256
    assert manifest.payload["components"]["database"]["status"] == "completed"
    assert manifest.payload["components"]["objects"]["status"] == "pending"


def test_backup_storage_refuses_to_overwrite_existing_artifact(tmp_path):
    storage = LocalBackupStorage(tmp_path / "backup")
    source = tmp_path / "source.bin"
    source.write_bytes(b"first")
    storage.put_file("database/backup.dump.enc", source)

    source.write_bytes(b"second")
    with pytest.raises(FileExistsError):
        storage.put_file("database/backup.dump.enc", source)

    assert (tmp_path / "backup/database/backup.dump.enc").read_bytes() == b"first"


def test_pg_dump_failure_is_recorded_without_leaking_stderr(tmp_path, monkeypatch):
    def fake_popen(_command, **_kwargs):
        return FakeProcess(b"partial dump", return_code=1)

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    manifest = BackupManifest.create(tmp_path / "manifest.json")
    manifest.start()

    with pytest.raises(BackupError, match="pg_dump failed"):
        backup_postgres_database(
            _database_url(),
            LocalBackupStorage(tmp_path / "backup"),
            manifest,
            encryption_key=b"k" * 32,
        )

    assert manifest.payload["components"]["database"]["status"] == "failed"
    assert manifest.payload["errors"][-1]["code"] == "DATABASE_BACKUP_FAILED"
    if (tmp_path / "backup").exists():
        assert list((tmp_path / "backup").rglob("*.enc")) == []


def test_invalid_database_url_and_encryption_key_are_rejected(tmp_path):
    manifest = BackupManifest.create(tmp_path / "manifest.json")
    manifest.start()
    storage = LocalBackupStorage(tmp_path / "backup")

    with pytest.raises(BackupError, match="PostgreSQL"):
        backup_postgres_database(
            "sqlite:///not-postgres.db", storage, manifest, encryption_key=b"k" * 32
        )

    with pytest.raises(BackupError, match="32 bytes"):
        backup_postgres_database(
            _database_url(), storage, manifest, encryption_key=b"short"
        )


def test_decryption_detects_tampered_ciphertext(tmp_path):
    key = bytes(range(32))
    monkeypatch = pytest.MonkeyPatch()
    try:
        monkeypatch.setattr(subprocess, "Popen", lambda *_args, **_kwargs: FakeProcess(b"authenticated dump"))
        manifest = BackupManifest.create(tmp_path / "manifest.json")
        manifest.start()
        result = backup_postgres_database(
            _database_url(),
            LocalBackupStorage(tmp_path / "backup"),
            manifest,
            encryption_key=key,
        )
    finally:
        monkeypatch.undo()

    encrypted_path = tmp_path / "backup" / result.artifact_key
    corrupted = bytearray(encrypted_path.read_bytes())
    corrupted[len(corrupted) // 2] ^= 0x01
    encrypted_path.write_bytes(corrupted)

    with pytest.raises(BackupError, match="authentication"):
        decrypt_backup_file(encrypted_path, tmp_path / "should-not-exist.dump", key)
    assert not (tmp_path / "should-not-exist.dump").exists()


def test_real_pg_dump_produces_authenticated_restorable_archive(tmp_path, monkeypatch):
    if not os.getenv("DATABASE_URL", "").startswith(("postgres://", "postgresql://", "postgresql+psycopg://")):
        pytest.skip("PostgreSQL integration database is not configured.")
    if not shutil.which("pg_dump") or not shutil.which("pg_restore"):
        pytest.skip("PostgreSQL client tools are not installed.")

    database_url = os.environ["DATABASE_URL"]
    key = bytes(range(32))
    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY", __import__("base64").b64encode(key).decode("ascii"))
    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY_ID", "CI_BACKUP_KEY")
    manifest = BackupManifest.create(tmp_path / "manifest.json")
    manifest.start()

    result = backup_postgres_database(
        database_url,
        LocalBackupStorage(tmp_path / "backup"),
        manifest,
    )
    encrypted_path = tmp_path / "backup" / result.artifact_key
    assert hashlib.sha256(encrypted_path.read_bytes()).hexdigest() == result.sha256

    dump_path = tmp_path / "database.dump"
    decrypt_backup_file(encrypted_path, dump_path, key)
    assert dump_path.stat().st_size > 5
    listing = subprocess.run(
        ["pg_restore", "--list", str(dump_path)],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "TABLE public" in listing.stdout
    assert "sessions" in listing.stdout
