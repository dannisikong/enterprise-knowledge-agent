from __future__ import annotations

import argparse
import hashlib
import io
import json
import logging
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.storage.backup_manifest import BackupManifest
from app.storage.backup_storage import (
    BackupArtifactStorage,
    LocalBackupArtifactStorage,
    S3CompatibleBackupStorage,
)
from app.storage.object_storage import ObjectStorage, R2ObjectStorage
from app.storage.postgres_backup import (
    BackupError,
    _ENCRYPTION_ALGORITHM,
    _encrypt_stream,
    _load_encryption_key,
    decrypt_backup_file,
)

logger = logging.getLogger(__name__)
_INDEX_VERSION = 1
_INDEX_PREFIX = "objects/index/"
_OBJECT_PREFIX = "objects/data/"


def _sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _encrypt_bytes(content: bytes, key: bytes, destination: Path) -> tuple[int, str]:
    with io.BytesIO(content) as source, destination.open("wb") as encrypted:
        os.chmod(destination, 0o600)
        return _encrypt_stream(source, encrypted, key)


def _load_latest_index(
    destination: BackupArtifactStorage,
    key: bytes,
    *,
    prefix: str,
) -> dict[str, Any]:
    prefix_id = hashlib.sha256(prefix.encode("utf-8")).hexdigest()[:16]
    candidates = destination.list_keys(f"{_INDEX_PREFIX}{prefix_id}/")
    candidates = [item for item in candidates if item.endswith(".json.enc")]
    for artifact_key in sorted(candidates, reverse=True):
        with tempfile.TemporaryDirectory(prefix="eka-object-index-") as temporary:
            encrypted = Path(temporary) / "index.enc"
            plaintext = Path(temporary) / "index.json"
            try:
                destination.get_file(artifact_key, encrypted)
                decrypt_backup_file(encrypted, plaintext, key)
                payload = json.loads(plaintext.read_text(encoding="utf-8"))
                if payload.get("format_version") == _INDEX_VERSION and isinstance(payload.get("objects"), dict):
                    return payload
            except Exception as error:
                logger.warning("Skipping unreadable prior object index (%s).", type(error).__name__)
                continue
    return {"format_version": _INDEX_VERSION, "objects": {}}


def backup_r2_objects(
    source: ObjectStorage,
    destination: BackupArtifactStorage,
    manifest: BackupManifest,
    *,
    prefix: str = "",
    encryption_key: bytes | None = None,
    key_reference: str | None = None,
) -> dict[str, Any]:
    """Incrementally copy and authenticate R2 objects to a separate destination.

    A versioned encrypted index records the complete current source inventory.
    Unchanged objects reference artifacts from the previous index; deleted source
    keys are reported but historical backup artifacts are never deleted here.
    """
    key = encryption_key if encryption_key is not None else _load_encryption_key()
    if len(key) != 32:
        raise BackupError("Backup encryption key must contain exactly 32 bytes.")
    reference = key_reference or os.getenv("BACKUP_ENCRYPTION_KEY_ID", "BACKUP_ENCRYPTION_KEY")
    if not reference or "://" in reference:
        raise BackupError("Backup encryption key reference is invalid.")

    manifest.record_component("objects", "running")
    manifest.record_encryption(
        status="encrypted",
        algorithm=_ENCRYPTION_ALGORITHM,
        key_reference=reference,
    )

    try:
        previous = _load_latest_index(destination, key, prefix=prefix)
        source_keys = sorted(source.list(prefix))
    except Exception as error:
        manifest.record_component("objects", "failed", error_code="OBJECT_LIST_FAILED")
        manifest.add_error(stage="r2_object_listing", code="OBJECT_LIST_FAILED")
        logger.error("R2 object backup could not enumerate source objects (%s).", type(error).__name__)
        raise BackupError("R2 object backup could not enumerate source objects.") from None

    previous_objects = previous.get("objects", {})
    current_objects: dict[str, dict[str, Any]] = {}
    result = {
        "total": len(source_keys),
        "uploaded": 0,
        "recovered": 0,
        "reused": 0,
        "removed_from_source": sorted(set(previous_objects) - set(source_keys)),
        "failed": 0,
        "failures": [],
    }

    for source_key in source_keys:
        try:
            content = source.get(source_key)
            source_size = len(content)
            source_digest = _sha256(content)
            prior = previous_objects.get(source_key, {})
            prior_artifact = prior.get("artifact_key")
            if (
                prior.get("size") == source_size
                and prior.get("sha256") == source_digest
                and isinstance(prior_artifact, str)
                and destination.exists(prior_artifact)
            ):
                try:
                    with tempfile.TemporaryDirectory(prefix="eka-reuse-check-") as temporary:
                        encrypted_prior = Path(temporary) / "prior.enc"
                        plaintext_prior = Path(temporary) / "prior.object"
                        destination.get_file(prior_artifact, encrypted_prior)
                        decrypt_backup_file(encrypted_prior, plaintext_prior, key)
                        prior_content = plaintext_prior.read_bytes()
                    if len(prior_content) == source_size and _sha256(prior_content) == source_digest:
                        current_objects[source_key] = {
                            "size": source_size,
                            "sha256": source_digest,
                            "artifact_key": prior_artifact,
                        }
                        result["reused"] += 1
                        continue
                    logger.warning("Prior backup artifact checksum mismatch; recopying source object.")
                except Exception as error:
                    logger.warning("Prior backup artifact could not be verified; recopying (%s).", type(error).__name__)

            key_digest = hashlib.sha256(source_key.encode("utf-8")).hexdigest()
            artifact_key = f"{_OBJECT_PREFIX}{manifest.backup_id}/{key_digest}.enc"
            artifact_id = f"object-{key_digest[:32]}"

            with tempfile.TemporaryDirectory(prefix="eka-r2-backup-") as temporary:
                encrypted_path = Path(temporary) / "object.enc"
                plaintext_path = Path(temporary) / "object.verify"
                encrypted_size, encrypted_digest = _encrypt_bytes(content, key, encrypted_path)

                stored_path = Path(temporary) / "stored.enc"
                artifact_already_exists = destination.exists(artifact_key)
                if artifact_already_exists:
                    # Recover safely from a crash after upload but before manifest/index update.
                    destination.get_file(artifact_key, stored_path)
                else:
                    destination.put_file(artifact_key, encrypted_path, overwrite=False)
                    destination.get_file(artifact_key, stored_path)

                decrypt_backup_file(stored_path, plaintext_path, key)
                verified_content = plaintext_path.read_bytes()
                if len(verified_content) != source_size or _sha256(verified_content) != source_digest:
                    raise BackupError("Stored object failed checksum verification.")
                encrypted_size = stored_path.stat().st_size
                encrypted_hasher = hashlib.sha256()
                with stored_path.open("rb") as stored_stream:
                    while chunk := stored_stream.read(1024 * 1024):
                        encrypted_hasher.update(chunk)
                encrypted_digest = encrypted_hasher.hexdigest()

            manifest.record_artifact(
                artifact_id=artifact_id,
                component="objects",
                storage="configured-offsite-backup-storage",
                key=artifact_key,
                size=encrypted_size,
                sha256=encrypted_digest,
                status="encrypted",
                encryption_status="encrypted",
                encryption_algorithm=_ENCRYPTION_ALGORITHM,
                key_reference=reference,
            )
            current_objects[source_key] = {
                "size": source_size,
                "sha256": source_digest,
                "artifact_key": artifact_key,
            }
            if artifact_already_exists:
                result["recovered"] += 1
            else:
                result["uploaded"] += 1
        except Exception as error:
            result["failed"] += 1
            result["failures"].append({
                "source_key": source_key,
                "reason": "object_backup_failed",
            })
            try:
                manifest.add_error(stage="r2_object_copy", code="OBJECT_COPY_FAILED")
            except Exception:
                logger.error("Could not persist object backup failure.")
            logger.warning("Object backup failed for one source key (%s).", type(error).__name__)

    if result["failed"]:
        manifest.record_component("objects", "failed", error_code="OBJECT_COPY_FAILED")
        # Do not publish a new index: it must describe a fully verified snapshot.
        return result

    snapshot = {
        "format_version": _INDEX_VERSION,
        "backup_id": manifest.backup_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source_prefix": prefix,
        "objects": current_objects,
    }
    prefix_id = hashlib.sha256(prefix.encode("utf-8")).hexdigest()[:16]
    index_key = (
        f"{_INDEX_PREFIX}{prefix_id}/{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')}-"
        f"{manifest.backup_id}.json.enc"
    )
    try:
        with tempfile.TemporaryDirectory(prefix="eka-object-index-write-") as temporary:
            encrypted_index = Path(temporary) / "index.json.enc"
            plaintext_index = Path(temporary) / "index.json"
            index_bytes = (json.dumps(snapshot, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
            encrypted_size, encrypted_digest = _encrypt_bytes(index_bytes, key, encrypted_index)
            destination.put_file(index_key, encrypted_index, overwrite=False)
            destination.get_file(index_key, Path(temporary) / "index-readback.enc")
            decrypt_backup_file(Path(temporary) / "index-readback.enc", plaintext_index, key)
            if plaintext_index.read_bytes() != index_bytes:
                raise BackupError("Object backup index failed checksum verification.")
    except Exception as error:
        manifest.record_component("objects", "failed", error_code="OBJECT_INDEX_FAILED")
        manifest.add_error(stage="r2_object_index", code="OBJECT_INDEX_FAILED")
        logger.error("Object backup index publication failed (%s).", type(error).__name__)
        raise BackupError("Object backup index publication failed.") from None

    index_digest = hashlib.sha256(index_bytes).hexdigest()
    manifest.record_artifact(
        artifact_id=f"object-index-{manifest.backup_id}",
        component="objects",
        storage="configured-offsite-backup-storage",
        key=index_key,
        size=encrypted_size,
        sha256=encrypted_digest,
        status="encrypted",
        encryption_status="encrypted",
        encryption_algorithm=_ENCRYPTION_ALGORITHM,
        key_reference=reference,
    )
    manifest.record_component("objects", "completed")
    result["index_key"] = index_key
    result["index_sha256"] = index_digest
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Incrementally back up R2 objects to a separate encrypted destination.")
    parser.add_argument("--manifest", required=True, help="Path to the D6 Backup Manifest JSON.")
    parser.add_argument("--prefix", default="", help="Optional source R2 key prefix.")
    parser.add_argument("--destination", choices=("local", "s3"), default="local")
    parser.add_argument("--destination-dir", default="offsite-backup", help="Local destination directory.")
    args = parser.parse_args()

    manifest_path = Path(args.manifest)
    manifest = BackupManifest.load(manifest_path) if manifest_path.exists() else BackupManifest.create(manifest_path)
    if manifest.payload["status"] == "completed":
        raise SystemExit("This backup manifest is already completed; create a new manifest for another run.")
    if manifest.payload["status"] in {"partial", "failed"}:
        raise SystemExit("This backup manifest is no longer resumable; create a new manifest for another run.")
    if manifest.payload["status"] == "pending":
        manifest.start()

    source = R2ObjectStorage.from_environment()
    destination: BackupArtifactStorage
    if args.destination == "s3":
        destination = S3CompatibleBackupStorage.from_environment()
    else:
        destination = LocalBackupArtifactStorage(args.destination_dir)

    report = backup_r2_objects(source, destination, manifest, prefix=args.prefix)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
