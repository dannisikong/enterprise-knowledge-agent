from __future__ import annotations

import base64
import os
import time
from pathlib import Path

import pytest

from app.services import admin_backup_service, document_service
from app.storage.demo_backup import DemoBackupError


def _configure_demo(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("APP_ENV", "demo")
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY", base64.b64encode(b"k" * 32).decode())
    monkeypatch.setattr(document_service, "DATA_DIR", tmp_path)
    monkeypatch.setattr(document_service, "DB_PATH", tmp_path / "knowledge.db")
    monkeypatch.setattr(document_service, "UPLOAD_DIR", tmp_path / "uploads")
    document_service.initialize_storage()


def test_backup_generation_failure_removes_temporary_work_directory(tmp_path, monkeypatch):
    _configure_demo(tmp_path, monkeypatch)

    def fail_backup(*_args, **_kwargs):
        raise DemoBackupError("simulated snapshot failure")

    monkeypatch.setattr(admin_backup_service, "backup_demo_data", fail_backup)

    with pytest.raises(admin_backup_service.AdminBackupError, match="simulated snapshot failure"):
        admin_backup_service.create_admin_backup()

    root = tmp_path / ".admin-backups"
    assert root.is_dir()
    assert list(root.iterdir()) == []


def test_zip_packaging_failure_removes_temporary_work_directory(tmp_path, monkeypatch):
    _configure_demo(tmp_path, monkeypatch)

    class FailingZipFile:
        def __init__(self, *_args, **_kwargs):
            raise OSError("simulated ZIP packaging failure")

    monkeypatch.setattr(admin_backup_service.zipfile, "ZipFile", FailingZipFile)

    with pytest.raises(OSError, match="simulated ZIP packaging failure"):
        admin_backup_service.create_admin_backup()

    root = tmp_path / ".admin-backups"
    assert root.is_dir()
    assert list(root.iterdir()) == []


def test_expired_download_token_is_rejected_and_directory_is_removed(tmp_path, monkeypatch):
    _configure_demo(tmp_path, monkeypatch)
    root = tmp_path / ".admin-backups"
    token = "A" * 43
    directory = root / token
    directory.mkdir(parents=True)
    (directory / "enterprise-knowledge-agent-demo-backup.zip").write_bytes(b"expired")
    expired_at = time.time() - admin_backup_service.DOWNLOAD_TTL_SECONDS - 1
    os.utime(directory, (expired_at, expired_at))

    assert admin_backup_service.claim_admin_backup_download(token) is None
    assert not directory.exists()
