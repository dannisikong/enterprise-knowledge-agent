from __future__ import annotations

from io import BytesIO

from app.storage.object_storage import R2ObjectStorage


class FakeS3Client:
    def __init__(self):
        self.objects: dict[str, bytes] = {}
        self.bucket_checks = 0

    def head_bucket(self, **_kwargs):
        self.bucket_checks += 1

    def put_object(self, *, Bucket, Key, Body):
        self.objects[Key] = Body

    def get_object(self, *, Bucket, Key):
        return {"Body": BytesIO(self.objects[Key])}

    def head_object(self, *, Bucket, Key):
        if Key not in self.objects:
            from botocore.exceptions import ClientError
            raise ClientError({"Error": {"Code": "404"}, "ResponseMetadata": {"HTTPStatusCode": 404}}, "HeadObject")

    def delete_object(self, *, Bucket, Key):
        self.objects.pop(Key, None)

    def list_objects_v2(self, *, Bucket, Prefix, **_kwargs):
        return {
            "Contents": [{"Key": key} for key in sorted(self.objects) if key.startswith(Prefix)],
            "IsTruncated": False,
        }


def test_fake_r2_readiness_and_document_object_lifecycle():
    client = FakeS3Client()
    storage = R2ObjectStorage(
        bucket_name="private-test-bucket",
        endpoint_url="https://account-id.r2.cloudflarestorage.com",
        access_key_id="fake-access-key",
        secret_access_key="fake-secret-key",
        prefix="eka-test",
        client=client,
    )

    storage.check_bucket_access()
    storage.put("documents/doc-1.pdf", b"test document bytes")

    assert client.bucket_checks == 1
    assert storage.exists("documents/doc-1.pdf") is True
    assert storage.get("documents/doc-1.pdf") == b"test document bytes"
    assert storage.list("documents/") == ["documents/doc-1.pdf"]

    storage.delete("documents/doc-1.pdf")
    assert storage.exists("documents/doc-1.pdf") is False
