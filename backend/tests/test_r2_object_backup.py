from __future__ import annotations

import hashlib
import json
from pathlib import Path
from io import BytesIO

from botocore.exceptions import ClientError

import pytest

from app.storage.backup_manifest import BackupManifest
from app.storage.backup_storage import LocalBackupArtifactStorage, S3CompatibleBackupStorage
from app.storage.object_storage import ObjectStorageError
from app.storage.postgres_backup import decrypt_backup_file
from app.storage.r2_object_backup import backup_r2_objects


class FakeObjectSource:
    def __init__(self, objects=None, failures=None):
        self.objects = dict(objects or {})
        self.failures = set(failures or [])

    def list(self, prefix):
        return sorted(key for key in self.objects if key.startswith(prefix))

    def get(self, key):
        if key in self.failures:
            raise ObjectStorageError("simulated provider failure")
        return self.objects[key]

    def put(self, key, content):
        self.objects[key] = content

    def delete(self, key):
        self.objects.pop(key, None)

    def exists(self, key):
        return key in self.objects


def _manifest(path):
    value = BackupManifest.create(path)
    value.start()
    return value


def test_r2_backup_encrypts_verifies_and_records_each_object(tmp_path):
    source = FakeObjectSource({
        "doc-a.pdf": b"pdf content A",
        "doc-b.docx": b"docx content B",
    })
    destination = LocalBackupArtifactStorage(tmp_path / "offsite")
    manifest = _manifest(tmp_path / "manifest.json")
    key = bytes(range(32))

    result = backup_r2_objects(
        source, destination, manifest,
        encryption_key=key,
        key_reference="TEST_BACKUP_KEY",
    )

    assert result["total"] == 2
    assert result["uploaded"] == 2
    assert result["reused"] == 0
    assert result["failed"] == 0
    assert manifest.payload["components"]["objects"]["status"] == "completed"
    assert manifest.payload["components"]["objects"]["artifact_count"] == 3

    object_artifact = next(
        item for item in manifest.payload["artifacts"]
        if item["artifact_id"].startswith("object-")
    )
    encrypted = tmp_path / "object.enc"
    plaintext = tmp_path / "object.bin"
    destination.get_file(object_artifact["key"], encrypted)
    decrypt_backup_file(encrypted, plaintext, key)
    assert plaintext.read_bytes() in source.objects.values()


def test_incremental_backup_reuses_unchanged_objects_and_reports_deletions(tmp_path):
    destination = LocalBackupArtifactStorage(tmp_path / "offsite")
    source = FakeObjectSource({
        "docs/unchanged.pdf": b"same bytes",
        "docs/changed.pdf": b"old bytes",
        "docs/removed.txt": b"will disappear",
    })
    first = _manifest(tmp_path / "first.json")
    first_result = backup_r2_objects(
        source, destination, first, prefix="docs/",
        encryption_key=b"a" * 32, key_reference="TEST_KEY",
    )
    assert first_result["uploaded"] == 3

    original_index = json.loads(
        _decrypt_index(destination, first_result["index_key"], b"a" * 32).decode("utf-8")
    )
    unchanged_artifact = original_index["objects"]["docs/unchanged.pdf"]["artifact_key"]

    source.objects["docs/changed.pdf"] = b"new bytes"
    del source.objects["docs/removed.txt"]
    second = _manifest(tmp_path / "second.json")
    second_result = backup_r2_objects(
        source, destination, second, prefix="docs/",
        encryption_key=b"a" * 32, key_reference="TEST_KEY",
    )

    assert second_result["uploaded"] == 1
    assert second_result["reused"] == 1
    assert second_result["removed_from_source"] == ["docs/removed.txt"]
    latest_index = json.loads(
        _decrypt_index(destination, second_result["index_key"], b"a" * 32).decode("utf-8")
    )
    assert latest_index["objects"]["docs/unchanged.pdf"]["artifact_key"] == unchanged_artifact
    assert latest_index["objects"]["docs/changed.pdf"]["sha256"] == hashlib.sha256(b"new bytes").hexdigest()
    assert "docs/removed.txt" not in latest_index["objects"]


def _decrypt_index(destination, artifact_key, key):
    encrypted = Path(destination.root) / "temporary-index.enc"
    plaintext = Path(destination.root) / "temporary-index.json"
    destination.get_file(artifact_key, encrypted)
    decrypt_backup_file(encrypted, plaintext, key)
    return plaintext.read_bytes()


def test_one_object_failure_does_not_stop_remaining_objects_or_publish_index(tmp_path):
    source = FakeObjectSource(
        {"a.txt": b"good A", "b.txt": b"bad B", "c.txt": b"good C"},
        failures={"b.txt"},
    )
    destination = LocalBackupArtifactStorage(tmp_path / "offsite")
    manifest = _manifest(tmp_path / "manifest.json")

    result = backup_r2_objects(
        source, destination, manifest,
        encryption_key=b"b" * 32, key_reference="TEST_KEY",
    )

    assert result["failed"] == 1
    assert result["uploaded"] == 2
    assert result["failures"] == [{"source_key": "b.txt", "reason": "object_backup_failed"}]
    assert manifest.payload["components"]["objects"]["status"] == "failed"
    assert not destination.list_keys("objects/index/")


def test_empty_source_creates_valid_encrypted_snapshot(tmp_path):
    source = FakeObjectSource()
    destination = LocalBackupArtifactStorage(tmp_path / "offsite")
    manifest = _manifest(tmp_path / "manifest.json")

    result = backup_r2_objects(
        source, destination, manifest,
        encryption_key=b"c" * 32, key_reference="TEST_KEY",
    )

    assert result["total"] == 0
    assert result["uploaded"] == 0
    assert result["failed"] == 0
    assert result["index_key"].endswith(".json.enc")
    assert manifest.payload["components"]["objects"]["status"] == "completed"


def test_destination_never_overwrites_existing_object_artifact(tmp_path):
    destination = LocalBackupArtifactStorage(tmp_path / "offsite")
    existing = tmp_path / "existing.enc"
    existing.write_bytes(b"existing")
    destination.put_file("objects/data/existing.enc", existing)

    replacement = tmp_path / "replacement.enc"
    replacement.write_bytes(b"replacement")
    with pytest.raises(FileExistsError):
        destination.put_file("objects/data/existing.enc", replacement)

    assert (destination.root / "objects/data/existing.enc").read_bytes() == b"existing"



def test_failed_run_can_resume_with_same_manifest_and_backup_id(tmp_path):
    source = FakeObjectSource(
        {"a.txt": b"first", "b.txt": b"second", "c.txt": b"third"},
        failures={"b.txt"},
    )
    destination = LocalBackupArtifactStorage(tmp_path / "offsite")
    manifest = _manifest(tmp_path / "manifest.json")
    backup_id = manifest.backup_id

    first = backup_r2_objects(
        source, destination, manifest,
        encryption_key=b"d" * 32, key_reference="TEST_KEY",
    )
    assert first["failed"] == 1
    assert first["uploaded"] == 2
    assert manifest.backup_id == backup_id
    assert not destination.list_keys("objects/index/")

    source.failures.clear()
    second = backup_r2_objects(
        source, destination, manifest,
        encryption_key=b"d" * 32, key_reference="TEST_KEY",
    )
    assert second["failed"] == 0
    assert second["uploaded"] == 1
    assert second["recovered"] == 2
    assert second["index_key"]
    assert manifest.payload["components"]["objects"]["status"] == "completed"


def test_source_listing_failure_aborts_without_publishing_snapshot(tmp_path):
    class ListingFailure(FakeObjectSource):
        def list(self, prefix):
            raise ObjectStorageError("simulated list outage")

    source = ListingFailure({"a.txt": b"source"})
    destination = LocalBackupArtifactStorage(tmp_path / "offsite")
    manifest = _manifest(tmp_path / "manifest.json")

    with pytest.raises(Exception, match="could not enumerate"):
        backup_r2_objects(
            source, destination, manifest,
            encryption_key=b"e" * 32, key_reference="TEST_KEY",
        )

    assert manifest.payload["components"]["objects"]["status"] == "failed"
    assert not destination.list_keys("objects/index/")


def test_corrupted_existing_run_artifact_is_not_overwritten(tmp_path):
    source = FakeObjectSource({"a.txt": b"source bytes"})
    destination = LocalBackupArtifactStorage(tmp_path / "offsite")
    manifest = _manifest(tmp_path / "manifest.json")
    key = b"f" * 32

    first = backup_r2_objects(source, destination, manifest, encryption_key=key, key_reference="TEST_KEY")
    index = json.loads(_decrypt_index(destination, first["index_key"], key).decode("utf-8"))
    artifact_key = index["objects"]["a.txt"]["artifact_key"]
    stored = destination.root / artifact_key
    stored.write_bytes(b"tampered")

    retry_manifest = _manifest(tmp_path / "retry.json")
    retry = backup_r2_objects(
        source, destination, retry_manifest, encryption_key=key, key_reference="TEST_KEY"
    )
    assert retry["uploaded"] == 1
    assert retry["reused"] == 0
    assert stored.read_bytes() == b"tampered"
    new_index = json.loads(_decrypt_index(destination, retry["index_key"], key).decode("utf-8"))
    assert new_index["objects"]["a.txt"]["artifact_key"] != artifact_key



class FakePaginator:
    def __init__(self, store):
        self.store = store

    def paginate(self, Bucket, Prefix):
        return [{
            "Contents": [{"Key": key} for key in sorted(self.store) if key.startswith(Prefix)]
        }]


class FakeS3Client:
    def __init__(self):
        self.store = {}

    def head_object(self, Bucket, Key):
        if Key not in self.store:
            raise ClientError({"Error": {"Code": "404"}, "ResponseMetadata": {"HTTPStatusCode": 404}}, "HeadObject")
        return {"ContentLength": len(self.store[Key])}

    def upload_fileobj(self, stream, bucket, key):
        self.store[key] = stream.read()

    def download_file(self, bucket, key, destination):
        Path(destination).write_bytes(self.store[key])

    def put_object(self, Bucket, Key, Body):
        self.store[Key] = Body

    def get_object(self, Bucket, Key):
        return {"Body": BytesIO(self.store[Key])}

    def get_paginator(self, operation):
        assert operation == "list_objects_v2"
        return FakePaginator(self.store)


def test_s3_compatible_offsite_destination_prefix_upload_download_and_listing(tmp_path):
    client = FakeS3Client()
    destination = S3CompatibleBackupStorage(
        bucket_name="private-backups",
        endpoint_url="https://s3.example.test",
        access_key_id="test-access",
        secret_access_key="test-secret",
        prefix="eka",
        client=client,
    )
    source = tmp_path / "source.enc"
    source.write_bytes(b"encrypted artifact")

    destination.put_file("objects/data/a.enc", source)
    assert destination.exists("objects/data/a.enc")
    assert destination.list_keys("objects/data/") == ["objects/data/a.enc"]

    downloaded = tmp_path / "downloaded.enc"
    destination.get_file("objects/data/a.enc", downloaded)
    assert downloaded.read_bytes() == b"encrypted artifact"
    assert destination.get_bytes("objects/data/a.enc") == b"encrypted artifact"

    with pytest.raises(FileExistsError):
        destination.put_file("objects/data/a.enc", source)

    destination.put_bytes("objects/index/test.json.enc", b"index", overwrite=False)
    assert destination.get_bytes("objects/index/test.json.enc") == b"index"
    assert destination.list_keys("objects/index/") == ["objects/index/test.json.enc"]
    assert "eka/objects/data/a.enc" in client.store


def test_s3_compatible_destination_requires_https_and_credentials():
    with pytest.raises(ValueError, match="HTTPS"):
        S3CompatibleBackupStorage(
            bucket_name="bucket",
            endpoint_url="http://s3.example.test",
            access_key_id="key",
            secret_access_key="secret",
            client=FakeS3Client(),
        )


def test_incremental_indexes_are_isolated_by_source_prefix(tmp_path):
    source = FakeObjectSource({
        "docs/a.pdf": b"document",
        "images/a.png": b"image",
    })
    destination = LocalBackupArtifactStorage(tmp_path / "offsite")
    key = b"g" * 32

    docs_manifest = _manifest(tmp_path / "docs.json")
    docs = backup_r2_objects(source, destination, docs_manifest, prefix="docs/", encryption_key=key)
    images_manifest = _manifest(tmp_path / "images.json")
    images = backup_r2_objects(source, destination, images_manifest, prefix="images/", encryption_key=key)

    docs_index = json.loads(_decrypt_index(destination, docs["index_key"], key).decode("utf-8"))
    images_index = json.loads(_decrypt_index(destination, images["index_key"], key).decode("utf-8"))
    assert set(docs_index["objects"]) == {"docs/a.pdf"}
    assert set(images_index["objects"]) == {"images/a.png"}
    assert docs["index_key"].split("/")[2] != images["index_key"].split("/")[2]
