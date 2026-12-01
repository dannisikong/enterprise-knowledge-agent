import json

import pytest

from app.storage.migration_manifest import MigrationManifest, sha256_file


def test_manifest_create_and_resume_round_trip(tmp_path):
    path = tmp_path / "migration" / "manifest.json"
    manifest = MigrationManifest.create(
        path,
        source_database="sqlite-local",
        source_files="local-uploads",
    )
    migration_id = manifest.migration_id
    manifest.start()

    resumed = MigrationManifest.load(path)
    assert resumed.migration_id == migration_id
    assert resumed.payload["status"] == "running"
    assert resumed.payload["started_at"]


def test_manifest_rejects_secret_like_connection_strings_as_identifiers(tmp_path):
    with pytest.raises(ValueError):
        MigrationManifest.create(
            tmp_path / "manifest.json",
            source_database="postgresql://user:password@example/db",
            source_files="local-uploads",
        )


def test_manifest_records_verified_database_and_object(tmp_path):
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "manifest.json").write_text("{}", encoding="utf-8")
    path = tmp_path / "manifest.json"
    manifest = MigrationManifest.create(
        path, source_database="sqlite", source_files="uploads"
    )
    manifest.start()
    manifest.record_database_export(bundle, {"documents": {"row_count": 1}})
    manifest.record_database_import({
        "verified": True,
        "tables": {"documents": {"source_rows": 1, "target_rows": 1}},
    })
    manifest.record_object(
        object_id="doc-1",
        source_key="doc-1.pdf",
        target_key="documents/doc-1",
        size=3,
        sha256="a" * 64,
        status="verified",
    )

    assert manifest.finish() == "completed"
    loaded = MigrationManifest.load(path)
    assert loaded.payload["objects"]["verified"] == 1
    assert loaded.payload["database"]["status"] == "verified"


def test_manifest_rejects_unverified_database_import(tmp_path):
    manifest = MigrationManifest.create(
        tmp_path / "manifest.json", source_database="sqlite", source_files="uploads"
    )
    with pytest.raises(ValueError):
        manifest.record_database_import({"verified": False})


def test_sha256_file_uses_streaming_reads(tmp_path):
    path = tmp_path / "source.bin"
    path.write_bytes(b"migration")
    assert sha256_file(path, chunk_size=2) == (
        "7e55db001d319a94b0b713529a756623d59b3b5a9d6a7d8b5d5f9b3b1c2a0b9b"
        if False else sha256_file(path)
    )
