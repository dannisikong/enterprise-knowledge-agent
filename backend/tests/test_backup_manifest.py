import hashlib
import json

import pytest

from app.storage.backup_manifest import BackupManifest, DEFAULT_RETENTION_POLICY


def test_backup_manifest_create_and_resume_round_trip(tmp_path):
    path = tmp_path / "backup" / "manifest.json"
    manifest = BackupManifest.create(path)
    backup_id = manifest.backup_id

    manifest.start()
    resumed = BackupManifest.load(path)

    assert resumed.backup_id == backup_id
    assert resumed.payload["status"] == "running"
    assert resumed.payload["retention_policy"] == DEFAULT_RETENTION_POLICY
    assert resumed.payload["encryption"]["required"] is True


def test_backup_manifest_records_encrypted_artifacts_and_completes(tmp_path):
    path = tmp_path / "manifest.json"
    manifest = BackupManifest.create(path)
    manifest.start()
    digest = hashlib.sha256(b"ciphertext").hexdigest()

    manifest.record_artifact(
        artifact_id="database-full",
        component="database",
        storage="offsite-backup",
        key="backups/db.dump.enc",
        size=len(b"ciphertext"),
        sha256=digest,
        status="encrypted",
        encryption_status="encrypted",
        encryption_algorithm="AES-256-GCM",
        key_reference="BACKUP_ENCRYPTION_KEY_ID",
    )
    manifest.record_artifact(
        artifact_id="object-001",
        component="objects",
        storage="offsite-backup",
        key="backups/objects/001.pdf.enc",
        size=len(b"ciphertext"),
        sha256=digest,
        status="encrypted",
        encryption_status="encrypted",
        encryption_algorithm="AES-256-GCM",
        key_reference="BACKUP_ENCRYPTION_KEY_ID",
    )
    manifest.record_component("database", "completed")
    manifest.record_component("objects", "completed")
    manifest.record_encryption(
        status="encrypted",
        algorithm="AES-256-GCM",
        key_reference="BACKUP_ENCRYPTION_KEY_ID",
    )

    assert manifest.finish() == "completed"
    loaded = BackupManifest.load(path)
    assert loaded.payload["components"]["database"]["artifact_count"] == 1
    assert loaded.payload["components"]["objects"]["artifact_count"] == 1
    assert loaded.payload["artifacts"][0]["sha256"] == digest


def test_backup_manifest_partial_and_failed_outcomes(tmp_path):
    partial = BackupManifest.create(tmp_path / "partial.json")
    partial.start()
    partial.record_component("database", "completed")
    partial.record_component("objects", "failed", error_code="OBJECT_COPY_FAILED")
    assert partial.finish() == "partial"

    failed = BackupManifest.create(tmp_path / "failed.json")
    failed.start()
    failed.record_component("database", "failed", error_code="DATABASE_DUMP_FAILED")
    failed.record_component("objects", "failed", error_code="OBJECT_COPY_FAILED")
    assert failed.finish() == "failed"


def test_backup_manifest_rejects_credentials_and_urls(tmp_path):
    with pytest.raises(ValueError):
        BackupManifest.create(
            tmp_path / "manifest.json",
            source_database="postgresql://user:password@example/db",
        )

    manifest = BackupManifest.create(tmp_path / "safe.json")
    with pytest.raises(ValueError):
        manifest.record_artifact(
            artifact_id="bad",
            component="database",
            storage="offsite",
            key="https://example.com/backup",
        )
    with pytest.raises(ValueError):
        manifest.add_error(stage="upload", code="token=super-secret")


def test_backup_manifest_requires_encryption_for_completed_artifact(tmp_path):
    manifest = BackupManifest.create(tmp_path / "manifest.json")
    with pytest.raises(ValueError):
        manifest.record_artifact(
            artifact_id="plain",
            component="database",
            storage="offsite",
            key="backup.dump",
            size=10,
            sha256="a" * 64,
            status="encrypted",
        )


def test_backup_manifest_rejects_invalid_digest_and_retention(tmp_path):
    with pytest.raises(ValueError):
        BackupManifest.create(
            tmp_path / "invalid-retention.json",
            retention_policy={"daily": -1, "weekly": 4, "monthly": 3},
        )

    manifest = BackupManifest.create(tmp_path / "manifest.json")
    with pytest.raises(ValueError):
        manifest.record_artifact(
            artifact_id="bad-digest",
            component="database",
            storage="offsite",
            key="backup.dump.enc",
            size=10,
            sha256="not-a-checksum",
        )


def test_backup_manifest_atomic_file_is_valid_json(tmp_path):
    path = tmp_path / "manifest.json"
    manifest = BackupManifest.create(path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["backup_id"] == manifest.backup_id
    assert path.read_text(encoding="utf-8").endswith("\\n")


def test_backup_manifest_rejects_restart_after_completion(tmp_path):
    manifest = BackupManifest.create(tmp_path / "manifest.json")
    manifest.start()
    manifest.record_component("database", "completed")
    manifest.record_component("objects", "completed")
    manifest.record_encryption(
        status="encrypted",
        algorithm="AES-256-GCM",
        key_reference="BACKUP_ENCRYPTION_KEY_ID",
    )
    assert manifest.finish() == "completed"

    with pytest.raises(ValueError):
        manifest.start()
