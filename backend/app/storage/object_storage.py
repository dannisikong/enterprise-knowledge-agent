from __future__ import annotations

import os
from pathlib import Path
from typing import Protocol
from urllib.parse import urlparse

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError


class ObjectStorageError(RuntimeError):
    """Safe, provider-neutral object storage failure."""


class ObjectStorage(Protocol):
    """Minimal object API shared by local and remote storage adapters."""

    def put(self, key: str, content: bytes) -> None: ...
    def get(self, key: str) -> bytes: ...
    def delete(self, key: str) -> None: ...
    def exists(self, key: str) -> bool: ...
    def list(self, prefix: str) -> list[str]: ...


def _validate_key(key: str, *, allow_empty: bool = False) -> str:
    if not isinstance(key, str) or (not key and not allow_empty):
        raise ValueError("Invalid object key.")
    if len(key.encode("utf-8")) > 1024 or "\x00" in key or "\\" in key:
        raise ValueError("Invalid object key.")
    if key.startswith("/"):
        raise ValueError("Invalid object key.")
    if any(part in {".", ".."} for part in key.split("/")):
        raise ValueError("Invalid object key.")
    return key


class LocalObjectStorage:
    """Filesystem-backed object storage for local development and tests."""

    def __init__(self, root: str | Path):
        self.root = Path(root)

    def _path(self, key: str) -> Path:
        normalized = _validate_key(key)
        path = (self.root / normalized).resolve()
        root = self.root.resolve()
        if path != root and root not in path.parents:
            raise ValueError("Invalid object key.")
        return path

    def put(self, key: str, content: bytes) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    def get(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def list(self, prefix: str) -> list[str]:
        _validate_key(prefix, allow_empty=True)
        if not self.root.exists():
            return []
        return [
            path.relative_to(self.root).as_posix()
            for path in self.root.rglob("*")
            if path.is_file()
            and path.relative_to(self.root).as_posix().startswith(prefix)
        ]


class R2ObjectStorage:
    """Private Cloudflare R2 bucket adapter using its S3-compatible API.

    The adapter never creates buckets or changes bucket access policy. Keep the
    bucket private and expose file access only through authenticated app routes.
    """

    def __init__(
        self,
        *,
        bucket_name: str,
        endpoint_url: str,
        access_key_id: str,
        secret_access_key: str,
        prefix: str = "",
        client=None,
    ):
        if not all((bucket_name, endpoint_url, access_key_id, secret_access_key)):
            raise ValueError("R2 storage configuration is incomplete.")
        parsed_endpoint = urlparse(endpoint_url)
        if parsed_endpoint.scheme != "https" or not parsed_endpoint.netloc or parsed_endpoint.username or parsed_endpoint.password:
            raise ValueError("R2 endpoint must be a valid HTTPS URL.")
        self.bucket_name = bucket_name
        self.prefix = _validate_key(prefix.strip("/"), allow_empty=True)
        self.client = client or boto3.client(
            "s3",
            endpoint_url=endpoint_url.rstrip("/"),
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            region_name="auto",
            config=Config(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
                retries={"mode": "standard", "max_attempts": 3},
                connect_timeout=5,
                read_timeout=30,
            ),
        )

    @classmethod
    def from_environment(cls) -> "R2ObjectStorage":
        account_id = os.getenv("R2_ACCOUNT_ID", "").strip()
        endpoint_url = os.getenv("R2_ENDPOINT_URL", "").strip()
        if not endpoint_url and account_id:
            endpoint_url = f"https://{account_id}.r2.cloudflarestorage.com"
        return cls(
            bucket_name=os.getenv("R2_BUCKET_NAME", "").strip(),
            endpoint_url=endpoint_url,
            access_key_id=os.getenv("R2_ACCESS_KEY_ID", "").strip(),
            secret_access_key=os.getenv("R2_SECRET_ACCESS_KEY", "").strip(),
            prefix=os.getenv("R2_PREFIX", ""),
        )

    def _key(self, key: str) -> str:
        key = _validate_key(key)
        return f"{self.prefix}/{key}" if self.prefix else key

    def _prefix(self, prefix: str) -> str:
        prefix = _validate_key(prefix, allow_empty=True)
        return f"{self.prefix}/{prefix}" if self.prefix and prefix else (
            f"{self.prefix}/" if self.prefix else prefix
        )

    def check_bucket_access(self) -> None:
        """Verify the configured private bucket is reachable with current credentials."""
        try:
            self.client.head_bucket(Bucket=self.bucket_name)
        except (BotoCoreError, ClientError) as error:
            self._raise_storage_error("health check", error)

    @staticmethod
    def _raise_storage_error(operation: str, error: Exception) -> None:
        raise ObjectStorageError(f"R2 object {operation} failed.") from error

    def put(self, key: str, content: bytes) -> None:
        try:
            self.client.put_object(Bucket=self.bucket_name, Key=self._key(key), Body=content)
        except (BotoCoreError, ClientError) as error:
            self._raise_storage_error("upload", error)

    def get(self, key: str) -> bytes:
        try:
            response = self.client.get_object(Bucket=self.bucket_name, Key=self._key(key))
            return response["Body"].read()
        except ClientError as error:
            code = str(error.response.get("Error", {}).get("Code", ""))
            status = error.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if code in {"NoSuchKey", "NotFound", "404"} or status == 404:
                raise FileNotFoundError("Object not found.") from error
            self._raise_storage_error("download", error)
        except BotoCoreError as error:
            self._raise_storage_error("download", error)

    def delete(self, key: str) -> None:
        try:
            self.client.delete_object(Bucket=self.bucket_name, Key=self._key(key))
        except (BotoCoreError, ClientError) as error:
            self._raise_storage_error("delete", error)

    def exists(self, key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket_name, Key=self._key(key))
            return True
        except ClientError as error:
            code = str(error.response.get("Error", {}).get("Code", ""))
            status = error.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if code in {"NoSuchKey", "NotFound", "404"} or status == 404:
                return False
            self._raise_storage_error("metadata lookup", error)
        except BotoCoreError as error:
            self._raise_storage_error("metadata lookup", error)

    def list(self, prefix: str) -> list[str]:
        object_prefix = self._prefix(prefix)
        keys: list[str] = []
        continuation_token = None
        try:
            while True:
                request = {"Bucket": self.bucket_name, "Prefix": object_prefix}
                if continuation_token:
                    request["ContinuationToken"] = continuation_token
                response = self.client.list_objects_v2(**request)
                for item in response.get("Contents", []):
                    key = item.get("Key", "")
                    if self.prefix:
                        base = f"{self.prefix}/"
                        if not key.startswith(base):
                            continue
                        key = key[len(base):]
                    keys.append(key)
                if not response.get("IsTruncated"):
                    break
                continuation_token = response.get("NextContinuationToken")
                if not continuation_token:
                    raise ObjectStorageError("R2 object listing returned an invalid continuation token.")
            return sorted(keys)
        except (BotoCoreError, ClientError) as error:
            self._raise_storage_error("listing", error)
