from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4


MANIFEST_VERSION = 1
STATUSES = {"pending", "running", "completed", "partial", "failed"}
DATABASE_STATUSES = {"pending", "exported", "imported", "verified", "failed"}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_identifier(value: str, label: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 256:
        raise ValueError(f"Invalid {label}.")
    normalized = value.strip()
    # Identifiers are labels, never connection strings or credential-bearing URLs.
    if "://" in normalized or "\\n" in normalized or "\\r" in normalized:
        raise ValueError(f"Invalid {label}.")
    return normalized


def _atomic_write(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_name, path)
    except Exception:
        try:
            os.unlink(temporary_name)
        except OSError:
            pass
        raise


class MigrationManifest:
    """Durable, secret-free progress record for a storage migration run.

    The manifest is intentionally local/operator-managed in this phase. It
    contains identifiers and checksums only; never store database URLs,
    credentials, access keys, or signed URLs in it.
    """

    def __init__(self, path: str | Path, payload: dict[str, Any]):
        self.path = Path(path).expanduser().resolve()
        self.payload = payload
        self._validate()

    @classmethod
    def create(
        cls,
        path: str | Path,
        *,
        source_database: str,
        source_files: str,
        target_database: str = "postgresql",
        target_object_storage: str = "r2",
    ) -> "MigrationManifest":
        now = _utc_now()
        payload = {
            "format_version": MANIFEST_VERSION,
            "migration_id": str(uuid4()),
            "created_at": now,
            "updated_at": now,
            "started_at": None,
            "completed_at": None,
            "status": "pending",
            "source": {
                "database": _safe_identifier(source_database, "source database identifier"),
                "files": _safe_identifier(source_files, "source files identifier"),
            },
            "target": {
                "database": _safe_identifier(target_database, "target database identifier"),
                "object_storage": _safe_identifier(target_object_storage, "target storage identifier"),
            },
            "database": {
                "status": "pending",
                "bundle_path": None,
                "tables": {},
                "error": None,
            },
            "objects": {
                "status": "pending",
                "total": 0,
                "verified": 0,
                "failed": 0,
                "items": {},
            },
            "errors": [],
        }
        manifest = cls(path, payload)
        manifest.save()
        return manifest

    @classmethod
    def load(cls, path: str | Path) -> "MigrationManifest":
        manifest_path = Path(path).expanduser().resolve()
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        return cls(manifest_path, payload)

    def _validate(self) -> None:
        if self.payload.get("format_version") != MANIFEST_VERSION:
            raise ValueError("Unsupported migration manifest format version.")
        if self.payload.get("status") not in STATUSES:
            raise ValueError("Invalid migration manifest status.")
        if not self.payload.get("migration_id"):
            raise ValueError("Migration manifest is missing migration_id.")
        for section in ("source", "target", "database", "objects"):
            if not isinstance(self.payload.get(section), dict):
                raise ValueError(f"Migration manifest section is invalid: {section}.")
        if self.payload["database"].get("status") not in DATABASE_STATUSES:
            raise ValueError("Invalid database migration status.")
        if not isinstance(self.payload["objects"].get("items"), dict):
            raise ValueError("Invalid object migration items.")

    @property
    def migration_id(self) -> str:
        return self.payload["migration_id"]

    def save(self) -> None:
        self.payload["updated_at"] = _utc_now()
        self._validate()
        _atomic_write(self.path, self.payload)

    def start(self) -> None:
        if self.payload["status"] == "completed" and self.payload["objects"].get("status") == "verified":
            raise ValueError("A fully completed migration manifest cannot be restarted.")
        self.payload["status"] = "running"
        self.payload["started_at"] = self.payload["started_at"] or _utc_now()
        self.payload["completed_at"] = None
        self.save()

    def record_database_export(self, bundle_path: str | Path, table_stats: dict[str, Any]) -> None:
        bundle = Path(bundle_path).expanduser().resolve()
        if not bundle.is_dir() or not (bundle / "manifest.json").is_file():
            raise ValueError("Database export bundle is missing manifest.json.")
        self.payload["database"].update({
            "status": "exported",
            "bundle_path": str(bundle),
            "tables": table_stats,
            "error": None,
        })
        self.save()

    def record_database_import(self, report: dict[str, Any]) -> None:
        if report.get("verified") is not True:
            raise ValueError("Database import report must be verified before recording success.")
        self.payload["database"].update({
            "status": "verified",
            "tables": report.get("tables", {}),
            "error": None,
        })
        self.save()

    def record_database_failure(self, safe_message: str) -> None:
        self.payload["database"].update({
            "status": "failed",
            "error": str(safe_message)[:500],
        })
        self.add_error("database", safe_message)

    def record_object(
        self,
        *,
        object_id: str,
        source_key: str,
        target_key: str,
        size: int | None,
        sha256: str | None,
        status: str,
        error: str | None = None,
    ) -> None:
        object_id = _safe_identifier(object_id, "object identifier")
        if status not in {"pending", "uploaded", "verified", "failed"}:
            raise ValueError("Invalid object migration status.")
        if status == "failed" and size is None and sha256 is None:
            pass
        elif (
            size is None or size < 0 or sha256 is None or len(sha256) != 64
            or any(c not in "0123456789abcdef" for c in sha256.lower())
        ):
            raise ValueError("Invalid object size or SHA-256 checksum.")
        self.payload["objects"]["items"][object_id] = {
            "source_key": _safe_identifier(source_key, "source object key"),
            "target_key": _safe_identifier(target_key, "target object key"),
            "size": size,
            "sha256": sha256.lower() if sha256 else None,
            "status": status,
            "error": str(error)[:500] if error else None,
            "updated_at": _utc_now(),
        }
        self._refresh_object_counts()
        self.save()

    def _refresh_object_counts(self) -> None:
        items = self.payload["objects"]["items"].values()
        statuses = [item["status"] for item in items]
        self.payload["objects"].update({
            "total": len(statuses),
            "verified": statuses.count("verified"),
            "failed": statuses.count("failed"),
            "status": (
                "verified" if statuses and all(value == "verified" for value in statuses)
                else "failed" if statuses and all(value == "failed" for value in statuses)
                else "partial" if any(value in {"verified", "failed"} for value in statuses)
                else "pending"
            ),
        })

    def mark_objects_complete(self) -> None:
        items = self.payload["objects"]["items"].values()
        if all(item["status"] == "verified" for item in items):
            self.payload["objects"]["status"] = "verified"
            self._refresh_object_counts()
            self.payload["objects"]["status"] = "verified"
            self.save()

    def add_error(self, stage: str, message: str) -> None:
        self.payload["errors"].append({
            "stage": _safe_identifier(stage, "error stage"),
            "message": str(message)[:500],
            "recorded_at": _utc_now(),
        })
        self.save()

    def finish(self) -> str:
        database_ok = self.payload["database"]["status"] == "verified"
        object_items = list(self.payload["objects"]["items"].values())
        objects_ok = self.payload["objects"].get("status") == "verified"
        objects_failed = any(item["status"] == "failed" for item in object_items)
        if database_ok and objects_ok:
            status = "completed"
        elif database_ok or object_items or objects_failed:
            status = "partial"
        else:
            status = "failed"
        self.payload["status"] = status
        self.payload["completed_at"] = _utc_now()
        self.save()
        return status


def sha256_file(path: str | Path, *, chunk_size: int = 1024 * 1024) -> str:
    """Calculate a file digest with bounded memory."""
    if chunk_size < 1:
        raise ValueError("chunk_size must be positive.")
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        while chunk := stream.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()
