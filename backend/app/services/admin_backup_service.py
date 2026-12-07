from __future__ import annotations

import os
import re
import secrets
import shutil
import stat
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.services import document_service
from app.storage.demo_backup import (
    DemoBackupError,
    backup_demo_data,
    validate_demo_runtime_configuration,
)
from app.storage.postgres_backup import BackupError, _load_encryption_key

DOWNLOAD_TTL_SECONDS = 10 * 60
_TOKEN_PATTERN = re.compile(r"^[A-Za-z0-9_-]{40,64}$")
_ARCHIVE_NAME = "enterprise-knowledge-agent-demo-backup.zip"


class AdminBackupError(RuntimeError):
    """Safe error suitable for an administrator-facing response."""


def _backup_root() -> Path:
    return Path(document_service.DATA_DIR).expanduser() / ".admin-backups"


def _cleanup_expired_downloads(now: float | None = None) -> None:
    root = _backup_root()
    if not root.exists() or root.is_symlink():
        return
    current = now if now is not None else datetime.now(timezone.utc).timestamp()
    for item in root.iterdir():
        if item.is_symlink() or not item.is_dir() or not _TOKEN_PATTERN.fullmatch(item.name):
            continue
        try:
            if current - item.stat().st_mtime > DOWNLOAD_TTL_SECONDS:
                shutil.rmtree(item)
        except OSError:
            # Cleanup is best-effort; never follow symlinks or block a new backup.
            continue


def create_admin_backup() -> dict[str, Any]:
    """Create an encrypted A5a bundle under a short-lived, unguessable token."""
    try:
        validate_demo_runtime_configuration()
        if os.getenv("APP_ENV", "").strip().lower() != "demo":
            raise AdminBackupError("Online backup is available only in the free Demo profile.")
        if os.getenv("DATABASE_URL", "").strip():
            raise AdminBackupError("Online backup requires the local SQLite database.")
        if os.getenv("STORAGE_BACKEND", "local").strip().lower() != "local":
            raise AdminBackupError("Online backup requires LocalObjectStorage.")
        key = _load_encryption_key()
    except (BackupError, DemoBackupError) as error:
        raise AdminBackupError(str(error)) from None

    root = _backup_root()
    if root.is_symlink():
        raise AdminBackupError("The temporary backup directory is not safe.")
    root.mkdir(parents=True, exist_ok=True)
    if root.is_symlink():
        raise AdminBackupError("The temporary backup directory is not safe.")
    _cleanup_expired_downloads()

    token = secrets.token_urlsafe(32)
    work_dir = root / token
    work_dir.mkdir(mode=0o700)
    os.chmod(work_dir, 0o700)
    bundle_dir = work_dir / "bundle"
    archive_path = work_dir / _ARCHIVE_NAME
    try:
        summary = backup_demo_data(
            bundle_dir,
            database_path=document_service.DB_PATH,
            objects_directory=document_service.UPLOAD_DIR,
            encryption_key=key,
            key_reference=os.getenv("BACKUP_ENCRYPTION_KEY_ID", "BACKUP_ENCRYPTION_KEY").strip()
            or "BACKUP_ENCRYPTION_KEY",
        )
        with zipfile.ZipFile(archive_path, mode="w", compression=zipfile.ZIP_STORED) as archive:
            for relative in ("manifest.json", "database/knowledge.db.enc", "objects/objects.tar.enc"):
                source = bundle_dir / relative
                if not source.is_file() or source.is_symlink():
                    raise AdminBackupError("The generated backup is incomplete.")
                info = zipfile.ZipInfo(relative)
                info.compress_type = zipfile.ZIP_STORED
                info.external_attr = (stat.S_IFREG | 0o600) << 16
                with source.open("rb") as input_stream, archive.open(info, "w") as output_stream:
                    shutil.copyfileobj(input_stream, output_stream, length=1024 * 1024)
        shutil.rmtree(bundle_dir, ignore_errors=True)
        os.chmod(archive_path, 0o600)
        os.utime(work_dir, None)
        return {
            "status": "ready",
            "backup_id": summary["backup_id"],
            "download_token": token,
            "expires_in_seconds": DOWNLOAD_TTL_SECONDS,
            "archive_size": archive_path.stat().st_size,
            "database_size": summary["database_size"],
            "objects_count": summary["objects_count"],
            "objects_size": summary["objects_size"],
        }
    except (BackupError, DemoBackupError) as error:
        shutil.rmtree(work_dir, ignore_errors=True)
        raise AdminBackupError(str(error)) from None
    except Exception:
        shutil.rmtree(work_dir, ignore_errors=True)
        raise


def claim_admin_backup_download(token: str | None) -> tuple[Path, Path] | None:
    """Atomically claim a short-lived token so it can be downloaded only once."""
    if not isinstance(token, str) or not _TOKEN_PATTERN.fullmatch(token):
        return None
    root = _backup_root()
    if root.is_symlink():
        return None
    directory = root / token
    try:
        if directory.is_symlink() or not directory.is_dir():
            return None
        if datetime.now(timezone.utc).timestamp() - directory.stat().st_mtime > DOWNLOAD_TTL_SECONDS:
            shutil.rmtree(directory, ignore_errors=True)
            return None
        archive_path = directory / _ARCHIVE_NAME
        if archive_path.is_symlink() or not archive_path.is_file():
            return None
        claim_path = directory / ".claimed"
        descriptor = os.open(claim_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(descriptor)
        return archive_path, directory
    except (FileExistsError, OSError):
        return None


def cleanup_admin_backup_download(directory: Path) -> None:
    root = _backup_root()
    try:
        resolved = directory.resolve()
        if resolved.parent == root.resolve() and _TOKEN_PATTERN.fullmatch(resolved.name):
            shutil.rmtree(resolved, ignore_errors=True)
    except OSError:
        return
