from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4


BACKUP_MANIFEST_VERSION = 1
BACKUP_STATUSES = {"pending", "running", "completed", "partial", "failed"}
COMPONENT_STATUSES = {"pending", "running", "completed", "failed"}
COMPONENTS = {"database", "objects"}
ARTIFACT_STATUSES = {"pending", "encrypted", "failed"}
DEFAULT_RETENTION_POLICY = {"daily": 7, "weekly": 4, "monthly": 3}
_SECRET_PATTERN = re.compile(
    r"(?i)(password|passwd|secret|access[_-]?key|api[_-]?key|token)\\s*[:=]"
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_text(value: str, label: str, *, max_length: int = 1024) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > max_length:
        raise ValueError(f"Invalid {label}.")
    normalized = value.strip()
    if "://" in normalized or "\\n" in normalized or "\\r" in normalized:
        raise ValueError(f"Invalid {label}.")
    if _SECRET_PATTERN.search(normalized):
        raise ValueError(f"Secret-like values are not allowed in {label}.")
    return normalized


def _validate_digest(value: str) -> str:
    if not isinstance(value, str) or len(value) != 64:
        raise ValueError("Invalid SHA-256 checksum.")
    normalized = value.lower()
    if any(character not in "0123456789abcdef" for character in normalized):
        raise ValueError("Invalid SHA-256 checksum.")
    return normalized


def _atomic_write(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    try:
        # mkstemp creates a private file (0600 on supported platforms).
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_name, path)
    except Exception:
        try:
            os.unlink(temporary_name)
        except OSError:
            pass
        raise


class BackupManifest:
    """Versioned, secret-free record of one backup run.

    This is metadata only: it does not create backups, encrypt data, upload
    artifacts, or restore production resources. Credentials and encryption
    key material must never be stored in this manifest.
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
        source_database: str = "postgresql",
        source_object_storage: str = "r2",
        destination: str = "offsite-backup",
        retention_policy: dict[str, int] | None = None,
    ) -> "BackupManifest":
        now = _utc_now()
        policy = dict(retention_policy or DEFAULT_RETENTION_POLICY)
        payload = {
            "format_version": BACKUP_MANIFEST_VERSION,
            "backup_id": str(uuid4()),
            "created_at": now,
            "updated_at": now,
            "started_at": None,
            "completed_at": None,
            "status": "pending",
            "source": {
                "database": _safe_text(source_database, "source database identifier"),
                "object_storage": _safe_text(source_object_storage, "source object storage identifier"),
            },
            "destination": _safe_text(destination, "backup destination identifier"),
            "retention_policy": policy,
            "encryption": {
                "required": True,
                "status": "pending",
                "algorithm": None,
                "key_reference": None,
            },
            "components": {
                "database": {"status": "pending", "artifact_count": 0, "error_code": None},
                "objects": {"status": "pending", "artifact_count": 0, "error_code": None},
            },
            "artifacts": [],
            "errors": [],
        }
        manifest = cls(path, payload)
        manifest.save()
        return manifest

    @classmethod
    def load(cls, path: str | Path) -> "BackupManifest":
        manifest_path = Path(path).expanduser().resolve()
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        return cls(manifest_path, payload)

    def _validate(self) -> None:
        if not isinstance(self.payload, dict):
            raise ValueError("Backup manifest payload must be an object.")
        if self.payload.get("format_version") != BACKUP_MANIFEST_VERSION:
            raise ValueError("Unsupported backup manifest format version.")
        if self.payload.get("status") not in BACKUP_STATUSES:
            raise ValueError("Invalid backup manifest status.")
        _safe_text(self.payload.get("backup_id"), "backup identifier", max_length=64)
        for section in ("source", "components", "encryption", "retention_policy"):
            if not isinstance(self.payload.get(section), dict):
                raise ValueError(f"Backup manifest section is invalid: {section}.")
        _safe_text(self.payload.get("destination"), "backup destination identifier")
        if set(self.payload["components"]) != COMPONENTS:
            raise ValueError("Backup manifest components are invalid.")
        for name, component in self.payload["components"].items():
            if not isinstance(component, dict) or component.get("status") not in COMPONENT_STATUSES:
                raise ValueError(f"Invalid backup component: {name}.")
            if not isinstance(component.get("artifact_count"), int) or component["artifact_count"] < 0:
                raise ValueError(f"Invalid artifact count for component: {name}.")
        for name in ("database", "object_storage"):
            _safe_text(self.payload["source"].get(name), f"source {name} identifier")
        policy = self.payload["retention_policy"]
        if set(policy) != {"daily", "weekly", "monthly"} or any(
            not isinstance(value, int) or isinstance(value, bool) or value < 0
            for value in policy.values()
        ):
            raise ValueError("Invalid backup retention policy.")
        encryption = self.payload["encryption"]
        if encryption.get("required") is not True or encryption.get("status") not in {"pending", "encrypted", "failed"}:
            raise ValueError("Invalid backup encryption metadata.")
        if not isinstance(self.payload.get("artifacts"), list):
            raise ValueError("Backup manifest artifacts must be a list.")
        if not isinstance(self.payload.get("errors"), list):
            raise ValueError("Backup manifest errors must be a list.")
        artifact_ids: set[str] = set()
        for artifact in self.payload["artifacts"]:
            if not isinstance(artifact, dict):
                raise ValueError("Invalid backup artifact.")
            artifact_id = _safe_text(artifact.get("artifact_id"), "artifact identifier", max_length=128)
            if artifact_id in artifact_ids:
                raise ValueError("Duplicate backup artifact identifier.")
            artifact_ids.add(artifact_id)
            if artifact.get("component") not in COMPONENTS or artifact.get("status") not in ARTIFACT_STATUSES:
                raise ValueError("Invalid backup artifact component or status.")
            _safe_text(artifact.get("storage"), "artifact storage identifier")
            _safe_text(artifact.get("key"), "artifact key")
            size = artifact.get("size")
            if size is not None and (not isinstance(size, int) or isinstance(size, bool) or size < 0):
                raise ValueError("Invalid backup artifact size.")
            digest = artifact.get("sha256")
            if digest is not None:
                _validate_digest(digest)
            encryption_meta = artifact.get("encryption")
            if not isinstance(encryption_meta, dict) or encryption_meta.get("status") not in {"pending", "encrypted", "failed"}:
                raise ValueError("Invalid artifact encryption metadata.")
            if artifact["status"] == "encrypted":
                if encryption_meta.get("status") != "encrypted":
                    raise ValueError("Encrypted artifact must have encrypted metadata.")
                _safe_text(encryption_meta.get("algorithm"), "encryption algorithm", max_length=128)
                _safe_text(encryption_meta.get("key_reference"), "encryption key reference", max_length=256)

    @property
    def backup_id(self) -> str:
        return self.payload["backup_id"]

    def save(self) -> None:
        self.payload["updated_at"] = _utc_now()
        self._validate()
        _atomic_write(self.path, self.payload)

    def start(self) -> None:
        if self.payload["status"] == "completed":
            raise ValueError("A completed backup manifest cannot be restarted.")
        self.payload["status"] = "running"
        self.payload["started_at"] = self.payload["started_at"] or _utc_now()
        self.payload["completed_at"] = None
        self.save()

    def record_component(
        self,
        component: str,
        status: str,
        *,
        error_code: str | None = None,
    ) -> None:
        if component not in COMPONENTS or status not in COMPONENT_STATUSES:
            raise ValueError("Invalid backup component or status.")
        if error_code is not None:
            error_code = _safe_text(error_code, "error code", max_length=128)
        self.payload["components"][component].update({
            "status": status,
            "error_code": error_code,
        })
        self.save()

    def record_artifact(
        self,
        *,
        artifact_id: str,
        component: str,
        storage: str,
        key: str,
        size: int | None = None,
        sha256: str | None = None,
        status: str = "pending",
        encryption_status: str = "pending",
        encryption_algorithm: str | None = None,
        key_reference: str | None = None,
    ) -> None:
        artifact_id = _safe_text(artifact_id, "artifact identifier", max_length=128)
        storage = _safe_text(storage, "artifact storage identifier")
        key = _safe_text(key, "artifact key")
        if component not in COMPONENTS or status not in ARTIFACT_STATUSES:
            raise ValueError("Invalid backup artifact component or status.")
        if encryption_status not in {"pending", "encrypted", "failed"}:
            raise ValueError("Invalid artifact encryption status.")
        if size is not None and (not isinstance(size, int) or isinstance(size, bool) or size < 0):
            raise ValueError("Invalid backup artifact size.")
        digest = _validate_digest(sha256) if sha256 is not None else None
        encryption = {"status": encryption_status, "algorithm": None, "key_reference": None}
        if encryption_status == "encrypted":
            encryption["algorithm"] = _safe_text(encryption_algorithm, "encryption algorithm", max_length=128)
            encryption["key_reference"] = _safe_text(key_reference, "encryption key reference", max_length=256)
            if status != "encrypted":
                raise ValueError("Artifact status must be encrypted when encryption is complete.")
            if size is None or digest is None:
                raise ValueError("Encrypted artifacts require stored size and SHA-256.")
        elif status == "encrypted":
            raise ValueError("Encrypted artifact status requires encryption metadata.")
        artifacts = self.payload["artifacts"]
        existing = next((item for item in artifacts if item["artifact_id"] == artifact_id), None)
        item = {
            "artifact_id": artifact_id,
            "component": component,
            "storage": storage,
            "key": key,
            "size": size,
            "sha256": digest,
            "status": status,
            "encryption": encryption,
            "updated_at": _utc_now(),
        }
        if existing is None:
            artifacts.append(item)
        else:
            artifacts[artifacts.index(existing)] = item
        self.payload["components"][component]["artifact_count"] = sum(
            1 for artifact in artifacts if artifact["component"] == component
        )
        self.save()

    def record_encryption(self, *, status: str, algorithm: str | None = None, key_reference: str | None = None) -> None:
        if status not in {"pending", "encrypted", "failed"}:
            raise ValueError("Invalid backup encryption status.")
        metadata = {"required": True, "status": status, "algorithm": None, "key_reference": None}
        if status == "encrypted":
            metadata["algorithm"] = _safe_text(algorithm, "encryption algorithm", max_length=128)
            metadata["key_reference"] = _safe_text(key_reference, "encryption key reference", max_length=256)
        self.payload["encryption"] = metadata
        self.save()

    def add_error(self, *, stage: str, code: str) -> None:
        self.payload["errors"].append({
            "stage": _safe_text(stage, "error stage", max_length=128),
            "code": _safe_text(code, "error code", max_length=128),
            "recorded_at": _utc_now(),
        })
        self.save()

    def finish(self) -> str:
        statuses = [self.payload["components"][name]["status"] for name in COMPONENTS]
        artifacts = self.payload["artifacts"]
        all_artifacts_encrypted = all(
            item["status"] == "encrypted" and item["encryption"]["status"] == "encrypted"
            for item in artifacts
        )
        encryption_ready = self.payload["encryption"]["status"] == "encrypted"
        if all(status == "completed" for status in statuses) and all_artifacts_encrypted and encryption_ready:
            result = "completed"
        elif any(status == "completed" for status in statuses) or artifacts:
            result = "partial"
        else:
            result = "failed"
        self.payload["status"] = result
        self.payload["completed_at"] = _utc_now()
        self.save()
        return result
