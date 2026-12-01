from __future__ import annotations

import io

import pytest
from botocore.exceptions import ClientError

from app.storage.object_storage import LocalObjectStorage, ObjectStorageError, R2ObjectStorage


class FakeR2Client:
    def __init__(self):
        self.objects = {}
        self.put_calls = []
        self.delete_calls = []
        self.list_calls = []
        self.fail_put = False
        self.fail_delete = False

    def put_object(self, **kwargs):
        if self.fail_put:
            raise ClientError({"Error": {"Code": "InternalError"}}, "PutObject")
        self.put_calls.append(kwargs)
        self.objects[kwargs["Key"]] = kwargs["Body"]

    def get_object(self, **kwargs):
        if kwargs["Key"] not in self.objects:
            raise ClientError(
                {"Error": {"Code": "NoSuchKey"}, "ResponseMetadata": {"HTTPStatusCode": 404}},
                "GetObject",
            )
        return {"Body": io.BytesIO(self.objects[kwargs["Key"]])}

    def delete_object(self, **kwargs):
        if self.fail_delete:
            raise ClientError({"Error": {"Code": "InternalError"}}, "DeleteObject")
        self.delete_calls.append(kwargs)
        self.objects.pop(kwargs["Key"], None)

    def head_object(self, **kwargs):
        if kwargs["Key"] not in self.objects:
            raise ClientError(
                {"Error": {"Code": "NotFound"}, "ResponseMetadata": {"HTTPStatusCode": 404}},
                "HeadObject",
            )
        return {}

    def list_objects_v2(self, **kwargs):
        self.list_calls.append(kwargs)
        keys = sorted(key for key in self.objects if key.startswith(kwargs["Prefix"]))
        return {"Contents": [{"Key": key} for key in keys], "IsTruncated": False}


def _r2(client=None, prefix=""):
    return R2ObjectStorage(
        bucket_name="private-documents",
        endpoint_url="https://account.r2.cloudflarestorage.com",
        access_key_id="test-access",
        secret_access_key="test-secret",
        prefix=prefix,
        client=client or FakeR2Client(),
    )


def test_r2_round_trip_exists_delete_and_prefix_listing():
    client = FakeR2Client()
    storage = _r2(client, prefix="production")
    storage.put("session-a/doc-1.txt", b"private content")

    assert client.put_calls[0]["Bucket"] == "private-documents"
    assert client.put_calls[0]["Key"] == "production/session-a/doc-1.txt"
    assert storage.get("session-a/doc-1.txt") == b"private content"
    assert storage.exists("session-a/doc-1.txt") is True
    assert storage.list("session-a/") == ["session-a/doc-1.txt"]

    storage.delete("session-a/doc-1.txt")
    assert storage.exists("session-a/doc-1.txt") is False


def test_r2_missing_object_maps_to_file_not_found():
    storage = _r2()
    with pytest.raises(FileNotFoundError, match="Object not found"):
        storage.get("missing.txt")
    assert storage.exists("missing.txt") is False


def test_r2_provider_failures_are_wrapped_without_leaking_details():
    client = FakeR2Client()
    client.fail_put = True
    storage = _r2(client)
    with pytest.raises(ObjectStorageError, match="upload failed") as error:
        storage.put("document.txt", b"content")
    assert "InternalError" not in str(error.value)


def test_r2_delete_failure_is_reported():
    client = FakeR2Client()
    client.fail_delete = True
    storage = _r2(client)
    with pytest.raises(ObjectStorageError, match="delete failed"):
        storage.delete("document.txt")


@pytest.mark.parametrize(
    "key",
    ["../outside.txt", "folder/../../outside.txt", "/absolute.txt", r"folder\file.txt", "folder/./file.txt"],
)
def test_r2_rejects_unsafe_object_keys(key):
    with pytest.raises(ValueError, match="Invalid object key"):
        _r2().put(key, b"content")


def test_r2_requires_complete_configuration():
    with pytest.raises(ValueError, match="configuration is incomplete"):
        R2ObjectStorage(
            bucket_name="",
            endpoint_url="https://account.r2.cloudflarestorage.com",
            access_key_id="access",
            secret_access_key="secret",
        )


def test_local_object_storage_exists_and_key_validation(tmp_path):
    storage = LocalObjectStorage(tmp_path / "uploads")
    assert storage.exists("not-yet.txt") is False
    storage.put("nested/document.txt", b"body")
    assert storage.exists("nested/document.txt") is True
    assert storage.get("nested/document.txt") == b"body"
    with pytest.raises(ValueError, match="Invalid object key"):
        storage.exists("../escape.txt")


def test_r2_list_follows_continuation_tokens():
    class PagedClient(FakeR2Client):
        def list_objects_v2(self, **kwargs):
            self.list_calls.append(kwargs)
            if "ContinuationToken" not in kwargs:
                return {
                    "Contents": [{"Key": "tenant/a.txt"}],
                    "IsTruncated": True,
                    "NextContinuationToken": "page-2",
                }
            return {"Contents": [{"Key": "tenant/b.txt"}], "IsTruncated": False}

    client = PagedClient()
    storage = _r2(client, prefix="tenant")
    assert storage.list("") == ["a.txt", "b.txt"]
    assert len(client.list_calls) == 2
    assert client.list_calls[1]["ContinuationToken"] == "page-2"


def test_r2_list_provider_failure_is_sanitized():
    class FailedListClient(FakeR2Client):
        def list_objects_v2(self, **kwargs):
            raise ClientError(
                {"Error": {"Code": "AccessDenied", "Message": "private credentials"}},
                "ListObjectsV2",
            )

    with pytest.raises(ObjectStorageError, match="listing failed") as error:
        _r2(FailedListClient()).list("")
    assert "credentials" not in str(error.value)



def test_r2_rejects_non_https_endpoint():
    with pytest.raises(ValueError, match="HTTPS URL"):
        R2ObjectStorage(
            bucket_name="private-documents",
            endpoint_url="http://account.r2.cloudflarestorage.com",
            access_key_id="access",
            secret_access_key="secret",
            client=FakeR2Client(),
        )
