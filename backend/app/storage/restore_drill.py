from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import make_url

from app.storage.backup_manifest import BackupManifest
from app.storage.backup_storage import BackupArtifactStorage, LocalBackupArtifactStorage
from app.storage.object_storage import LocalObjectStorage, ObjectStorage
from app.storage.postgres_backup import BackupError, _load_encryption_key, decrypt_backup_file

logger = logging.getLogger(__name__)
_CHUNK_SIZE = 1024 * 1024


class RestoreError(RuntimeError):
    """Safe, provider-neutral restore failure."""


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(_CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def _validate_key(key: str, *, allow_prefix: bool = False) -> str:
    if (
        not isinstance(key, str)
        or not key
        or key.startswith("/")
        or "\\" in key
        or "\x00" in key
        or any(part in {"", ".", ".."} for part in key.split("/"))
    ):
        raise RestoreError("Backup contains an invalid object key.")
    if len(key.encode("utf-8")) > 1024:
        raise RestoreError("Backup contains an invalid object key.")
    return key


def _manifest_artifact(manifest: BackupManifest, *, component: str, key: str | None = None) -> dict[str, Any]:
    matches = [
        item for item in manifest.payload["artifacts"]
        if item.get("component") == component
        and item.get("status") == "encrypted"
        and item.get("encryption", {}).get("status") == "encrypted"
        and (key is None or item.get("key") == key)
    ]
    if len(matches) != 1:
        raise RestoreError(f"Backup manifest does not identify exactly one {component} artifact.")
    artifact = matches[0]
    if not isinstance(artifact.get("size"), int) or not isinstance(artifact.get("sha256"), str):
        raise RestoreError("Backup manifest artifact integrity metadata is incomplete.")
    return artifact


def _download_verified(
    storage: BackupArtifactStorage,
    artifact: dict[str, Any],
    destination: Path,
) -> None:
    key = _validate_key(artifact["key"])
    storage.get_file(key, destination)
    if destination.stat().st_size != artifact["size"] or _file_sha256(destination) != artifact["sha256"]:
        destination.unlink(missing_ok=True)
        raise RestoreError("Encrypted backup artifact failed size or SHA-256 verification.")


def _isolated_database_options(database_url: str) -> tuple[list[str], dict[str, str], str]:
    try:
        url = make_url(database_url)
    except Exception:
        raise RestoreError("Restore database connection configuration is invalid.") from None
    if url.get_backend_name() not in {"postgres", "postgresql"}:
        raise RestoreError("Restore target must be PostgreSQL.")
    if not url.host or not url.username or not url.database:
        raise RestoreError("Restore target connection configuration is incomplete.")
    if not url.database.startswith("eka_restore_"):
        raise RestoreError("Restore target database name must start with eka_restore_.")
    allowed_hosts = {"localhost", "127.0.0.1", "::1"}
    configured_hosts = {
        item.strip().lower()
        for item in os.getenv("RESTORE_ALLOWED_HOSTS", "").split(",")
        if item.strip()
    }
    if url.host.lower() not in allowed_hosts | configured_hosts:
        raise RestoreError("Restore target host is not allowlisted for isolated recovery.")
    if url.password is None:
        raise RestoreError("Restore target password is required.")
    arguments = [
        "--no-password",
        "--exit-on-error",
        "--single-transaction",
        "--no-owner",
        "--no-acl",
        "--host", url.host,
        "--port", str(url.port or 5432),
        "--username", url.username,
        "--dbname", url.database,
    ]
    environment = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": os.environ.get("HOME", ""),
        "LANG": os.environ.get("LANG", "C.UTF-8"),
    }
    query = dict(url.query)
    if query.get("sslmode"):
        environment["PGSSLMODE"] = str(query["sslmode"])
    if query.get("sslrootcert"):
        environment["PGSSLROOTCERT"] = str(query["sslrootcert"])
    passfile = (
        f"{url.host}:{url.port or 5432}:{url.database}:{url.username}:"
        f"{url.password.replace(chr(92), chr(92) * 2).replace(':', chr(92) + ':')}\n"
    )
    return arguments, environment, passfile


def restore_postgres_backup(
    manifest: BackupManifest,
    storage: BackupArtifactStorage,
    target_database_url: str,
    *,
    encryption_key: bytes | None = None,
    pg_restore_path: str = "pg_restore",
) -> dict[str, Any]:
    """Restore a verified encrypted dump into an empty, explicitly isolated DB."""
    import subprocess

    key = encryption_key if encryption_key is not None else _load_encryption_key()
    if len(key) != 32:
        raise RestoreError("Backup encryption key must contain exactly 32 bytes.")
    artifact = _manifest_artifact(manifest, component="database")
    arguments, environment, passfile_content = _isolated_database_options(target_database_url)

    # Refuse to restore over any existing application tables. The database name
    # and host checks are independent safeguards, not substitutes for this check.
    engine = create_engine(target_database_url, pool_pre_ping=True)
    try:
        if inspect(engine).get_table_names(schema="public"):
            raise RestoreError("Restore target database is not empty.")
    finally:
        engine.dispose()

    with tempfile.TemporaryDirectory(prefix="eka-pg-restore-") as temporary:
        root = Path(temporary)
        encrypted = root / "database.dump.enc"
        plaintext = root / "database.dump"
        passfile_path = root / ".pgpass"
        _download_verified(storage, artifact, encrypted)
        decrypt_backup_file(encrypted, plaintext, key)
        os.chmod(plaintext, 0o600)
        passfile_path.write_text(passfile_content, encoding="utf-8")
        os.chmod(passfile_path, 0o600)
        process_environment = dict(environment)
        process_environment["PGPASSFILE"] = str(passfile_path)
        try:
            completed = subprocess.run(
                [pg_restore_path, *arguments, str(plaintext)],
                check=False,
                capture_output=True,
                text=True,
                env=process_environment,
                shell=False,
            )
        except FileNotFoundError:
            raise RestoreError("pg_restore executable is not available.") from None
        if completed.returncode != 0:
            logger.error("PostgreSQL restore failed (exit=%s).", completed.returncode)
            raise RestoreError("PostgreSQL restore failed; isolated target may be incomplete.")
    verification_engine = create_engine(target_database_url, pool_pre_ping=True)
    try:
        tables = sorted(inspect(verification_engine).get_table_names(schema="public"))
        if not tables:
            raise RestoreError("PostgreSQL restore completed without restoring public tables.")
    finally:
        verification_engine.dispose()
    return {"status": "completed", "tables": tables, "table_count": len(tables)}


def restore_r2_objects(
    manifest: BackupManifest,
    storage: BackupArtifactStorage,
    destination: ObjectStorage,
    *,
    destination_prefix: str,
    encryption_key: bytes | None = None,
) -> dict[str, Any]:
    """Restore the current full snapshot into an empty isolated object prefix."""
    key = encryption_key if encryption_key is not None else _load_encryption_key()
    if len(key) != 32:
        raise RestoreError("Backup encryption key must contain exactly 32 bytes.")
    prefix = _validate_key(destination_prefix.rstrip("/")) + "/"
    if destination.list(prefix):
        raise RestoreError("Restore destination prefix must be empty.")

    index_artifacts = [
        item for item in manifest.payload["artifacts"]
        if item.get("component") == "objects"
        and item.get("key", "").startswith("objects/index/")
        and item.get("key", "").endswith(".json.enc")
        and item.get("status") == "encrypted"
    ]
    if len(index_artifacts) != 1:
        raise RestoreError("Backup manifest must identify exactly one object snapshot index.")
    index_artifact = index_artifacts[0]

    result: dict[str, Any] = {
        "status": "completed", "total": 0, "restored": 0, "failed": 0, "failures": []
    }
    with tempfile.TemporaryDirectory(prefix="eka-object-restore-") as temporary:
        root = Path(temporary)
        encrypted_index = root / "index.json.enc"
        plaintext_index = root / "index.json"
        _download_verified(storage, index_artifact, encrypted_index)
        decrypt_backup_file(encrypted_index, plaintext_index, key)
        try:
            snapshot = json.loads(plaintext_index.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            raise RestoreError("Object snapshot index is invalid.") from None
        if (
            snapshot.get("format_version") != 1
            or snapshot.get("backup_id") != manifest.backup_id
            or not isinstance(snapshot.get("objects"), dict)
        ):
            raise RestoreError("Object snapshot index version, backup ID, or structure is unsupported.")
        objects = snapshot["objects"]
        result["total"] = len(objects)

        for source_key, entry in sorted(objects.items()):
            try:
                source_key = _validate_key(source_key)
                if not isinstance(entry, dict):
                    raise RestoreError("Object snapshot entry is invalid.")
                artifact_key = _validate_key(entry.get("artifact_key", ""))
                if not artifact_key.startswith("objects/data/") or not artifact_key.endswith(".enc"):
                    raise RestoreError("Object snapshot artifact key is outside the data namespace.")
                expected_size = entry.get("size")
                expected_digest = entry.get("sha256")
                if not isinstance(expected_size, int) or expected_size < 0:
                    raise RestoreError("Object snapshot size is invalid.")
                if not isinstance(expected_digest, str) or len(expected_digest) != 64:
                    raise RestoreError("Object snapshot checksum is invalid.")

                encrypted_object = root / "object.enc"
                plaintext_object = root / "object.bin"
                encrypted_object.unlink(missing_ok=True)
                plaintext_object.unlink(missing_ok=True)
                storage.get_file(artifact_key, encrypted_object)
                decrypt_backup_file(encrypted_object, plaintext_object, key)
                content = plaintext_object.read_bytes()
                if len(content) != expected_size or hashlib.sha256(content).hexdigest() != expected_digest:
                    raise RestoreError("Restored object failed plaintext integrity verification.")
                destination.put(prefix + source_key, content)
                result["restored"] += 1
            except Exception as error:
                result["failed"] += 1
                result["failures"].append({"source_key": str(source_key)[:256], "reason": "object_restore_failed"})
                logger.warning("One object restore failed (%s).", type(error).__name__)
        if result["failed"]:
            result["status"] = "partial"
    return result


def run_restore_drill(
    manifest: BackupManifest,
    backup_storage: BackupArtifactStorage,
    object_destination: ObjectStorage,
    *,
    target_database_url: str,
    object_destination_prefix: str,
    encryption_key: bytes | None = None,
) -> dict[str, Any]:
    """Restore both backup components and report success only after both verify."""
    started_at = datetime.now(timezone.utc)
    try:
        backup_created_at = datetime.fromisoformat(manifest.payload["created_at"])
        if backup_created_at.tzinfo is None:
            backup_created_at = backup_created_at.replace(tzinfo=timezone.utc)
        backup_age_seconds = max(0.0, (started_at - backup_created_at).total_seconds())
    except (KeyError, TypeError, ValueError):
        backup_age_seconds = None
    report: dict[str, Any] = {
        "backup_id": manifest.backup_id,
        "started_at": started_at.isoformat(),
        "backup_age_seconds_at_restore_start": backup_age_seconds,
        "status": "failed",
        "database": {"status": "not_started"},
        "objects": {"status": "not_started"},
    }
    try:
        report["database"] = restore_postgres_backup(
            manifest, backup_storage, target_database_url, encryption_key=encryption_key
        )
    except Exception as error:
        report["database"] = {"status": "failed", "reason": "database_restore_failed"}
        logger.error("Database restore drill failed (%s).", type(error).__name__)
    try:
        report["objects"] = restore_r2_objects(
            manifest, backup_storage, object_destination,
            destination_prefix=object_destination_prefix,
            encryption_key=encryption_key,
        )
    except Exception as error:
        report["objects"] = {"status": "failed", "reason": "object_restore_failed"}
        logger.error("Object restore drill failed (%s).", type(error).__name__)
    finished_at = datetime.now(timezone.utc)
    report["finished_at"] = finished_at.isoformat()
    report["duration_seconds"] = round((finished_at - started_at).total_seconds(), 3)
    if report["database"].get("status") == "completed" and report["objects"].get("status") == "completed":
        report["status"] = "completed"
    elif report["database"].get("status") != "not_started" or report["objects"].get("status") != "not_started":
        report["status"] = "partial"
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a D6 isolated backup restore drill.")
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--backup-directory", required=True, help="Local directory containing encrypted backup artifacts.")
    parser.add_argument("--target-database-url-env", default="RESTORE_DATABASE_URL")
    parser.add_argument("--objects-directory", required=True, help="Empty local directory for restored objects.")
    parser.add_argument("--objects-prefix", required=True, help="New isolated prefix within the restore object store.")
    parser.add_argument("--report", required=True, help="Path for the JSON restore report.")
    args = parser.parse_args()

    target_url = os.getenv(args.target_database_url_env, "")
    if not target_url:
        raise SystemExit("Restore target database URL environment variable is not configured.")
    manifest = BackupManifest.load(args.manifest)
    report = run_restore_drill(
        manifest,
        LocalBackupArtifactStorage(args.backup_directory),
        LocalObjectStorage(args.objects_directory),
        target_database_url=target_url,
        object_destination_prefix=args.objects_prefix,
    )
    report_path = Path(args.report)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["status"] != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
