from __future__ import annotations

"""Local-first encrypted backup and isolated restore for the free Demo profile.

The CLI must be run with the application stopped so the SQLite snapshot and
filesystem object snapshot describe one consistent application state.
"""

import argparse
import hashlib
import io
import json
import os
import shutil
import sqlite3
import tarfile
import tempfile
from pathlib import Path
from typing import Any

from app.storage.backup_manifest import BackupManifest
from app.storage.object_storage import LocalObjectStorage
from app.storage.postgres_backup import (
    BackupError,
    LocalBackupStorage,
    _encrypt_stream,
    _load_encryption_key,
    decrypt_backup_file,
)

_DATA_DIR = Path(os.getenv("DATA_DIR", str(Path(__file__).resolve().parents[2] / "data"))).expanduser()
_DEFAULT_DATABASE = _DATA_DIR / "knowledge.db"
_DEFAULT_OBJECTS = _DATA_DIR / "uploads"
_DATABASE_ARTIFACT = "database/knowledge.db.enc"
_OBJECTS_ARTIFACT = "objects/objects.tar.enc"
_OBJECT_INDEX = "manifest.json"
_MAX_OBJECTS = 10_000
_MAX_OBJECT_BYTES = 512 * 1024 * 1024
_MAX_SINGLE_OBJECT_BYTES = 10 * 1024 * 1024
_CHUNK_SIZE = 1024 * 1024


class DemoBackupError(RuntimeError):
    """Safe, user-facing Demo backup or restore failure."""


def validate_demo_runtime_configuration() -> None:
    """Prevent the Demo CLI from accidentally backing up cloud resources."""
    if os.getenv("APP_ENV", "").strip().lower() != "demo":
        raise DemoBackupError("Set APP_ENV=demo before using the Demo backup CLI.")
    if os.getenv("DATABASE_URL", "").strip():
        raise DemoBackupError("Demo backup requires the default local SQLite database; DATABASE_URL must be unset.")
    if os.getenv("STORAGE_BACKEND", "local").strip().lower() != "local":
        raise DemoBackupError("Demo backup requires STORAGE_BACKEND=local.")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(_CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def _validate_object_key(key: str) -> str:
    if (
        not isinstance(key, str)
        or not key
        or key.startswith("/")
        or "\\" in key
        or "\x00" in key
        or any(part in {"", ".", ".."} for part in key.split("/"))
        or len(key.encode("utf-8")) > 1024
    ):
        raise DemoBackupError("Backup contains an unsafe object key.")
    return key


def _encrypt_file(source: Path, destination: Path, key: bytes) -> tuple[int, str]:
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        with source.open("rb") as input_stream, destination.open("xb") as output_stream:
            os.chmod(destination, 0o600)
            return _encrypt_stream(input_stream, output_stream, key)
    except Exception:
        destination.unlink(missing_ok=True)
        raise


def _snapshot_sqlite(source_path: Path, destination_path: Path) -> None:
    if not source_path.is_file():
        raise DemoBackupError("The Demo SQLite database does not exist.")
    destination_path.parent.mkdir(parents=True, exist_ok=True)
    source = None
    target = None
    try:
        source = sqlite3.connect(f"file:{source_path.resolve().as_posix()}?mode=ro", uri=True)
        target = sqlite3.connect(destination_path)
        source.backup(target)
        check = target.execute("PRAGMA quick_check").fetchone()
        if not check or check[0] != "ok":
            raise DemoBackupError("SQLite snapshot failed its integrity check.")
        target.commit()
    except sqlite3.Error:
        raise DemoBackupError("SQLite snapshot failed.") from None
    finally:
        if target is not None:
            target.close()
        if source is not None:
            source.close()


def _create_objects_archive(objects_directory: Path, archive_path: Path) -> dict[str, Any]:
    storage = LocalObjectStorage(objects_directory)
    keys = sorted(storage.list(""))
    if len(keys) > _MAX_OBJECTS:
        raise DemoBackupError("Local object storage contains too many files for a Demo backup.")

    entries: list[dict[str, Any]] = []
    total_size = 0
    archive_path.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive_path, mode="w:gz") as archive:
        for key in keys:
            safe_key = _validate_object_key(key)
            content = storage.get(safe_key)
            if len(content) > _MAX_SINGLE_OBJECT_BYTES:
                raise DemoBackupError("A local object exceeds the 10 MiB Demo backup file limit.")
            total_size += len(content)
            if total_size > _MAX_OBJECT_BYTES:
                raise DemoBackupError("Local object storage exceeds the Demo backup size limit.")
            entries.append({
                "key": safe_key,
                "size": len(content),
                "sha256": hashlib.sha256(content).hexdigest(),
            })
            info = tarfile.TarInfo(name=f"objects/{safe_key}")
            info.size = len(content)
            info.mode = 0o600
            info.mtime = 0
            archive.addfile(info, io.BytesIO(content))

        index = json.dumps(
            {"format_version": 1, "objects": entries},
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        info = tarfile.TarInfo(name=_OBJECT_INDEX)
        info.size = len(index)
        info.mode = 0o600
        info.mtime = 0
        archive.addfile(info, io.BytesIO(index))
    return {"count": len(entries), "total_size": total_size}


def backup_demo_data(
    output_directory: str | Path,
    *,
    database_path: str | Path = _DEFAULT_DATABASE,
    objects_directory: str | Path = _DEFAULT_OBJECTS,
    encryption_key: bytes,
    key_reference: str = "BACKUP_ENCRYPTION_KEY",
) -> dict[str, Any]:
    """Create a complete encrypted SQLite + local-object backup in a new directory."""
    if len(encryption_key) != 32:
        raise DemoBackupError("Backup encryption key must contain exactly 32 bytes.")
    output = Path(output_directory).expanduser().resolve()
    if output.exists():
        raise DemoBackupError("Backup output directory already exists; refusing to overwrite.")
    output.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{output.name}.backup-", dir=output.parent))
    manifest = BackupManifest.create(
        staging / "manifest.json",
        source_database="sqlite",
        source_object_storage="local",
        destination="local-directory",
    )
    manifest.start()
    try:
        plain_database = staging / ".work" / "knowledge.db"
        plain_objects = staging / ".work" / "objects.tar.gz"
        _snapshot_sqlite(Path(database_path).expanduser().resolve(), plain_database)
        database_size, database_digest = _encrypt_file(
            plain_database, staging / _DATABASE_ARTIFACT, encryption_key
        )
        manifest.record_artifact(
            artifact_id="sqlite-snapshot",
            component="database",
            storage="local-directory",
            key=_DATABASE_ARTIFACT,
            size=database_size,
            sha256=database_digest,
            status="encrypted",
            encryption_status="encrypted",
            encryption_algorithm="AES-256-GCM",
            key_reference=key_reference,
        )
        manifest.record_component("database", "completed")

        object_summary = _create_objects_archive(
            Path(objects_directory).expanduser().resolve(), plain_objects
        )
        objects_size, objects_digest = _encrypt_file(
            plain_objects, staging / _OBJECTS_ARTIFACT, encryption_key
        )
        manifest.record_artifact(
            artifact_id="local-objects-snapshot",
            component="objects",
            storage="local-directory",
            key=_OBJECTS_ARTIFACT,
            size=objects_size,
            sha256=objects_digest,
            status="encrypted",
            encryption_status="encrypted",
            encryption_algorithm="AES-256-GCM",
            key_reference=key_reference,
        )
        manifest.record_component("objects", "completed")
        manifest.record_encryption(
            status="encrypted",
            algorithm="AES-256-GCM",
            key_reference=key_reference,
        )
        status = manifest.finish()
        if status != "completed":
            raise DemoBackupError("Demo backup did not complete all components.")
        shutil.rmtree(staging / ".work", ignore_errors=True)
        os.rename(staging, output)
        return {
            "status": "completed",
            "backup_id": manifest.backup_id,
            "backup_directory": str(output),
            "database_size": database_size,
            "objects_count": object_summary["count"],
            "objects_size": object_summary["total_size"],
            "manifest": str(output / "manifest.json"),
        }
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise


def _verified_artifact(manifest: BackupManifest, component: str, expected_key: str) -> dict[str, Any]:
    matches = [
        item for item in manifest.payload["artifacts"]
        if item.get("component") == component
        and item.get("key") == expected_key
        and item.get("status") == "encrypted"
        and item.get("encryption", {}).get("status") == "encrypted"
    ]
    if len(matches) != 1:
        raise DemoBackupError(f"Backup manifest does not contain exactly one verified {component} artifact.")
    item = matches[0]
    if not isinstance(item.get("size"), int) or not isinstance(item.get("sha256"), str):
        raise DemoBackupError("Backup manifest integrity metadata is incomplete.")
    if item.get("encryption", {}).get("algorithm") != "AES-256-GCM":
        raise DemoBackupError("Backup artifact encryption algorithm is unsupported.")
    return item


def _verify_ciphertext(backup: LocalBackupStorage, artifact: dict[str, Any], target: Path, encryption_key: bytes) -> None:
    artifact_key = artifact.get("key")
    if not isinstance(artifact_key, str) or artifact_key.startswith("/") or any(part in {"", ".", ".."} for part in artifact_key.split("/")) or "\\" in artifact_key:
        raise DemoBackupError("Backup manifest contains an unsafe artifact path.")
    source = backup._path(artifact_key)
    if not source.is_file():
        raise DemoBackupError("A required encrypted backup artifact is missing.")
    if source.stat().st_size != artifact["size"] or _sha256_file(source) != artifact["sha256"]:
        raise DemoBackupError("Encrypted backup artifact failed size or SHA-256 verification.")
    target.parent.mkdir(parents=True, exist_ok=True)
    decrypt_backup_file(source, target, encryption_key)




def _restore_sqlite(plain_database: Path, destination: Path) -> None:
    if not plain_database.is_file():
        raise DemoBackupError("Decrypted SQLite snapshot is missing.")
    try:
        connection = sqlite3.connect(f"file:{plain_database.resolve().as_posix()}?mode=ro", uri=True)
        try:
            result = connection.execute("PRAGMA quick_check").fetchone()
            if not result or result[0] != "ok":
                raise DemoBackupError("Restored SQLite database failed its integrity check.")
        finally:
            connection.close()
    except sqlite3.Error:
        raise DemoBackupError("Restored SQLite database failed its integrity check.") from None
    shutil.copyfile(plain_database, destination)
    os.chmod(destination, 0o600)


def _restore_objects_archive(archive_path: Path, destination: Path) -> dict[str, int]:
    destination.mkdir(parents=True, exist_ok=True)
    destination_storage = LocalObjectStorage(destination)
    try:
        with tarfile.open(archive_path, mode="r:gz") as archive:
            members = archive.getmembers()
            indexes = [item for item in members if item.name == _OBJECT_INDEX]
            if len(indexes) != 1 or not indexes[0].isfile() or indexes[0].size > 5 * 1024 * 1024:
                raise DemoBackupError("Object archive manifest is missing or invalid.")
            index_stream = archive.extractfile(indexes[0])
            if index_stream is None:
                raise DemoBackupError("Object archive manifest cannot be read.")
            index = json.loads(index_stream.read().decode("utf-8"))
            if not isinstance(index, dict) or index.get("format_version") != 1 or not isinstance(index.get("objects"), list):
                raise DemoBackupError("Object archive manifest format is invalid.")
            entries = index["objects"]
            if len(entries) > _MAX_OBJECTS:
                raise DemoBackupError("Object archive contains too many files.")
            expected_names = {_OBJECT_INDEX}
            total_size = 0
            seen: set[str] = set()
            for entry in entries:
                if not isinstance(entry, dict):
                    raise DemoBackupError("Object archive entry is invalid.")
                key = _validate_object_key(entry.get("key"))
                if key in seen:
                    raise DemoBackupError("Object archive contains duplicate keys.")
                seen.add(key)
                size = entry.get("size")
                digest = entry.get("sha256")
                if not isinstance(size, int) or size < 0 or size > _MAX_SINGLE_OBJECT_BYTES or not isinstance(digest, str) or len(digest) != 64:
                    raise DemoBackupError("Object archive integrity metadata is invalid.")
                total_size += size
                if total_size > _MAX_OBJECT_BYTES:
                    raise DemoBackupError("Object archive exceeds the Demo restore size limit.")
                member_name = f"objects/{key}"
                expected_names.add(member_name)
                matches = [item for item in members if item.name == member_name]
                if len(matches) != 1 or not matches[0].isfile() or matches[0].size != size:
                    raise DemoBackupError("Object archive file list does not match its manifest.")
                stream = archive.extractfile(matches[0])
                if stream is None:
                    raise DemoBackupError("Object archive file cannot be read.")
                content = stream.read(_MAX_SINGLE_OBJECT_BYTES + 1)
                if len(content) != size or hashlib.sha256(content).hexdigest() != digest:
                    raise DemoBackupError("Restored object failed size or SHA-256 verification.")
                destination_storage.put(key, content)

            actual_names = {item.name for item in members}
            if actual_names != expected_names or any(not item.isfile() for item in members):
                raise DemoBackupError("Object archive contains unexpected or unsafe entries.")
            return {"count": len(entries), "total_size": total_size}
    except (tarfile.TarError, UnicodeDecodeError, json.JSONDecodeError, OSError):
        raise DemoBackupError("Object archive is damaged or invalid.") from None


def restore_demo_backup(
    backup_directory: str | Path,
    output_directory: str | Path,
    *,
    encryption_key: bytes,
) -> dict[str, Any]:
    """Restore into a brand-new directory; never overwrite live application data."""
    if len(encryption_key) != 32:
        raise DemoBackupError("Backup encryption key must contain exactly 32 bytes.")
    backup_root = Path(backup_directory).expanduser().resolve()
    output = Path(output_directory).expanduser().resolve()
    if output.exists():
        raise DemoBackupError("Restore output directory already exists; refusing to overwrite.")
    manifest_path = backup_root / "manifest.json"
    try:
        manifest = BackupManifest.load(manifest_path)
    except Exception:
        raise DemoBackupError("Backup manifest is missing, damaged or unsupported.") from None
    if manifest.payload.get("status") != "completed":
        raise DemoBackupError("Only a completed backup can be restored.")
    if manifest.payload.get("source") != {"database": "sqlite", "object_storage": "local"}:
        raise DemoBackupError("Backup source is not the local Demo storage profile.")
    if any(manifest.payload["components"][name]["status"] != "completed" for name in ("database", "objects")):
        raise DemoBackupError("Backup manifest reports an incomplete component.")
    if manifest.payload.get("encryption", {}).get("status") != "encrypted" or len(manifest.payload.get("artifacts", [])) != 2:
        raise DemoBackupError("Backup manifest is incomplete or contains unexpected artifacts.")

    output.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{output.name}.restore-", dir=output.parent))
    plain_database = staging / ".work" / "knowledge.db"
    plain_objects = staging / ".work" / "objects.tar.gz"
    try:
        backup = LocalBackupStorage(backup_root)
        database_artifact = _verified_artifact(manifest, "database", _DATABASE_ARTIFACT)
        objects_artifact = _verified_artifact(manifest, "objects", _OBJECTS_ARTIFACT)
        _verify_ciphertext(backup, database_artifact, plain_database, encryption_key)
        _verify_ciphertext(backup, objects_artifact, plain_objects, encryption_key)

        _restore_sqlite(plain_database, staging / "knowledge.db")
        object_summary = _restore_objects_archive(plain_objects, staging / "uploads")
        shutil.rmtree(staging / ".work", ignore_errors=True)
        os.rename(staging, output)
        return {
            "status": "completed",
            "backup_id": manifest.backup_id,
            "restore_directory": str(output),
            "database": str(output / "knowledge.db"),
            "objects_directory": str(output / "uploads"),
            "objects_count": object_summary["count"],
            "objects_size": object_summary["total_size"],
        }
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise


def _keygen() -> None:
    import base64
    import secrets
    print(base64.b64encode(secrets.token_bytes(32)).decode("ascii"))
    print("Store this key outside the backup directory. Never commit it or send it in chat.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Encrypted local backup/restore for the free Demo profile.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("keygen", help="Generate a random 256-bit backup key.")
    backup_parser = commands.add_parser("backup", help="Create an encrypted backup; stop the app first.")
    backup_parser.add_argument("--output-dir", required=True)
    backup_parser.add_argument("--confirm-app-stopped", action="store_true", required=True)
    restore_parser = commands.add_parser("restore", help="Restore into a new, isolated directory.")
    restore_parser.add_argument("--backup-dir", required=True)
    restore_parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()

    if args.command == "keygen":
        _keygen()
        return
    validate_demo_runtime_configuration()
    try:
        key = _load_encryption_key()
        key_reference = os.getenv("BACKUP_ENCRYPTION_KEY_ID", "BACKUP_ENCRYPTION_KEY").strip()
        if args.command == "backup":
            result = backup_demo_data(
                args.output_dir,
                encryption_key=key,
                key_reference=key_reference or "BACKUP_ENCRYPTION_KEY",
            )
        else:
            result = restore_demo_backup(args.backup_dir, args.output_dir, encryption_key=key)
    except (BackupError, DemoBackupError, ValueError, OSError) as error:
        raise SystemExit(str(error)) from None
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
