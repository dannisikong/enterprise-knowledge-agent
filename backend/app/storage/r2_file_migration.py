from __future__ import annotations

import argparse
import hashlib
import json
import logging
import re
from pathlib import Path

from app.storage.database import connect_database_compat, connect_sqlite
from app.storage.migration_manifest import MigrationManifest, sha256_file
from app.storage.object_storage import ObjectStorage, R2ObjectStorage

logger = logging.getLogger(__name__)
_SAFE_EXTENSION = re.compile(r"^\\.[a-zA-Z0-9]{1,10}$")


def _document_key(document_id: str, filename: str) -> str:
    suffix = Path(filename or "").suffix.lower()
    if suffix and not _SAFE_EXTENSION.fullmatch(suffix):
        suffix = ""
    return f"{document_id}{suffix}"


def _safe_source_path(source_dir: Path, key: str) -> Path:
    root = source_dir.resolve()
    candidate = (root / key).resolve()
    if candidate != root and root not in candidate.parents:
        raise ValueError("Document source path is outside the configured upload directory.")
    return candidate


def _digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def migrate_local_files(connection, source_dir: str | Path, storage: ObjectStorage, manifest: MigrationManifest) -> dict:
    """Copy registered local uploads to object storage and verify every byte.

    The source is never modified. One file is held in memory at a time because
    the current ObjectStorage protocol accepts bytes; app uploads are capped at 10 MiB.
    """
    root = Path(source_dir).expanduser().resolve()
    rows = connection.execute("SELECT id, filename, size FROM documents ORDER BY id").fetchall()
    manifest.start()
    result = {"total": len(rows), "verified": 0, "skipped": 0, "failed": 0, "failures": []}

    for row in rows:
        document_id = str(row["id"])
        source_key = _document_key(document_id, str(row["filename"] or ""))
        target_key = source_key
        source_size = None
        source_sha256 = None
        try:
            source_path = _safe_source_path(root, source_key)
            if not source_path.is_file():
                manifest.record_object(
                    object_id=document_id, source_key=source_key, target_key=target_key,
                    size=None, sha256=None, status="failed", error="Source file is missing.",
                )
                result["failed"] += 1
                result["failures"].append({"document_id": document_id, "reason": "source_missing"})
                continue

            source_size = source_path.stat().st_size
            expected_size = row["size"]
            if expected_size is not None and int(expected_size) != source_size:
                manifest.record_object(
                    object_id=document_id, source_key=source_key, target_key=target_key,
                    size=source_size, sha256=sha256_file(source_path), status="failed",
                    error="Source file size does not match document metadata.",
                )
                result["failed"] += 1
                result["failures"].append({"document_id": document_id, "reason": "source_size_mismatch"})
                continue

            source_sha256 = sha256_file(source_path)
            existing = manifest.payload["objects"]["items"].get(document_id, {})
            if existing.get("status") == "verified" and existing.get("sha256") == source_sha256:
                try:
                    remote = storage.get(target_key)
                    if len(remote) == source_size and _digest(remote) == source_sha256:
                        result["verified"] += 1
                        result["skipped"] += 1
                        continue
                except Exception:
                    # Repair missing or unreadable remote objects by uploading again.
                    pass

            content = source_path.read_bytes()
            storage.put(target_key, content)
            manifest.record_object(
                object_id=document_id, source_key=source_key, target_key=target_key,
                size=source_size, sha256=source_sha256, status="uploaded",
            )
            remote = storage.get(target_key)
            if len(remote) != source_size or _digest(remote) != source_sha256:
                manifest.record_object(
                    object_id=document_id, source_key=source_key, target_key=target_key,
                    size=source_size, sha256=source_sha256, status="failed",
                    error="Uploaded object checksum verification failed.",
                )
                result["failed"] += 1
                result["failures"].append({"document_id": document_id, "reason": "checksum_mismatch"})
                continue

            manifest.record_object(
                object_id=document_id, source_key=source_key, target_key=target_key,
                size=source_size, sha256=source_sha256, status="verified",
            )
            result["verified"] += 1
        except Exception as error:
            # Store a safe category only; provider messages may contain sensitive details.
            try:
                manifest.record_object(
                    object_id=document_id,
                    source_key=source_key,
                    target_key=target_key,
                    size=source_size,
                    sha256=source_sha256,
                    status="failed",
                    error="Object migration operation failed.",
                )
            except Exception:
                manifest.add_error("object_migration", f"Could not persist migration failure for document {document_id}.")
            result["failed"] += 1
            result["failures"].append({"document_id": document_id, "reason": "migration_error"})
            logger.warning("Object migration failed for document %s (%s)", document_id, type(error).__name__)

    manifest.mark_objects_complete()
    manifest.finish()
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Migrate local document uploads to Cloudflare R2.")
    parser.add_argument("--source-dir", required=True, help="Directory containing the legacy uploaded files.")
    parser.add_argument("--manifest", required=True, help="Path to the D5 migration manifest JSON.")
    parser.add_argument(
        "--database-path",
        help="SQLite database path when using SQLite; defaults to DATA_DIR/knowledge.db. Ignored for PostgreSQL.",
    )
    args = parser.parse_args()

    manifest_path = Path(args.manifest)
    if manifest_path.exists():
        manifest = MigrationManifest.load(manifest_path)
    else:
        manifest = MigrationManifest.create(
            manifest_path, source_database="configured-database", source_files="local-upload-directory",
        )

    storage = R2ObjectStorage.from_environment()
    if args.database_path:
        connection = connect_sqlite(args.database_path)
        try:
            report = migrate_local_files(connection, args.source_dir, storage, manifest)
        finally:
            connection.close()
    else:
        with connect_database_compat() as connection:
            report = migrate_local_files(connection, args.source_dir, storage, manifest)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
