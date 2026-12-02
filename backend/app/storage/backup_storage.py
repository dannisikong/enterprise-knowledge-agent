from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Protocol
from urllib.parse import urlparse
from uuid import uuid4

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError


class BackupStorageError(RuntimeError):
    """Safe, provider-neutral backup destination failure."""


class BackupArtifactStorage(Protocol):
    def put_file(self, key: str, source: str | Path, *, overwrite: bool = False) -> None: ...
    def get_file(self, key: str, destination: str | Path) -> None: ...
    def put_bytes(self, key: str, content: bytes, *, overwrite: bool = False) -> None: ...
    def get_bytes(self, key: str) -> bytes: ...
    def exists(self, key: str) -> bool: ...
    def list_keys(self, prefix: str) -> list[str]: ...


def _validate_key(key: str) -> str:
    if (
        not isinstance(key, str) or not key or key.startswith("/")
        or "\\" in key or "\x00" in key
        or any(part in {"", ".", ".."} for part in key.split("/"))
    ):
        raise ValueError("Invalid backup artifact key.")
    return key


class LocalBackupArtifactStorage:
    """Local filesystem destination for development and CI."""

    def __init__(self, root: str | Path):
        self.root = Path(root).expanduser().resolve()

    def _path(self, key: str) -> Path:
        path = (self.root / _validate_key(key)).resolve()
        if self.root not in path.parents:
            raise ValueError("Invalid backup artifact key.")
        return path

    def put_file(self, key: str, source: str | Path, *, overwrite: bool = False) -> None:
        destination = self._path(key)
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(f".{destination.name}.{uuid4().hex}.tmp")
        try:
            with Path(source).open("rb") as src, temporary.open("xb") as dst:
                os.chmod(temporary, 0o600)
                shutil.copyfileobj(src, dst, length=1024 * 1024)
                dst.flush()
                os.fsync(dst.fileno())
            if overwrite:
                os.replace(temporary, destination)
            else:
                os.link(temporary, destination)
        except FileExistsError:
            raise FileExistsError("Backup artifact already exists; refusing to overwrite.") from None
        finally:
            temporary.unlink(missing_ok=True)

    def get_file(self, key: str, destination: str | Path) -> None:
        target = Path(destination)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(self._path(key), target)
        os.chmod(target, 0o600)

    def put_bytes(self, key: str, content: bytes, *, overwrite: bool = False) -> None:
        destination = self._path(key)
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(f".{destination.name}.{uuid4().hex}.tmp")
        try:
            with temporary.open("xb") as stream:
                os.chmod(temporary, 0o600)
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            if overwrite:
                os.replace(temporary, destination)
            else:
                os.link(temporary, destination)
        except FileExistsError:
            raise FileExistsError("Backup artifact already exists; refusing to overwrite.") from None
        finally:
            temporary.unlink(missing_ok=True)

    def get_bytes(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def list_keys(self, prefix: str) -> list[str]:
        _validate_key(prefix.rstrip("/"))
        root = self._path(prefix.rstrip("/")) if prefix.rstrip("/") else self.root
        if not root.exists():
            return []
        return sorted(path.relative_to(self.root).as_posix() for path in root.rglob("*") if path.is_file())


class S3CompatibleBackupStorage:
    """Private S3-compatible offsite destination (e.g. Backblaze B2).

    This adapter never creates buckets or changes access policies. Credentials
    are read from environment variables and are never persisted in artifacts.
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
            raise ValueError("Offsite backup storage configuration is incomplete.")
        parsed = urlparse(endpoint_url)
        if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
            raise ValueError("Offsite backup endpoint must be a valid HTTPS URL.")
        self.bucket_name = bucket_name
        self.prefix = prefix.strip("/")
        if self.prefix:
            _validate_key(self.prefix)
        self.client = client or boto3.client(
            "s3",
            endpoint_url=endpoint_url.rstrip("/"),
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            region_name=os.getenv("BACKUP_S3_REGION", "us-west-004"),
            config=Config(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
                retries={"mode": "standard", "max_attempts": 3},
                connect_timeout=5,
                read_timeout=60,
            ),
        )

    @classmethod
    def from_environment(cls) -> "S3CompatibleBackupStorage":
        return cls(
            bucket_name=os.getenv("BACKUP_S3_BUCKET", "").strip(),
            endpoint_url=os.getenv("BACKUP_S3_ENDPOINT_URL", "").strip(),
            access_key_id=os.getenv("BACKUP_S3_ACCESS_KEY_ID", "").strip(),
            secret_access_key=os.getenv("BACKUP_S3_SECRET_ACCESS_KEY", "").strip(),
            prefix=os.getenv("BACKUP_S3_PREFIX", ""),
        )

    def _key(self, key: str) -> str:
        key = _validate_key(key)
        return f"{self.prefix}/{key}" if self.prefix else key

    @staticmethod
    def _raise(operation: str, error: Exception) -> None:
        raise BackupStorageError(f"Offsite backup {operation} failed.") from error

    def exists(self, key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket_name, Key=self._key(key))
            return True
        except ClientError as error:
            code = str(error.response.get("Error", {}).get("Code", ""))
            status = error.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if code in {"NoSuchKey", "NotFound", "404"} or status == 404:
                return False
            self._raise("metadata lookup", error)
        except BotoCoreError as error:
            self._raise("metadata lookup", error)

    def put_file(self, key: str, source: str | Path, *, overwrite: bool = False) -> None:
        object_key = self._key(key)
        if not overwrite and self.exists(key):
            raise FileExistsError("Backup artifact already exists; refusing to overwrite.")
        try:
            with Path(source).open("rb") as stream:
                self.client.upload_fileobj(stream, self.bucket_name, object_key)
        except (BotoCoreError, ClientError, OSError) as error:
            self._raise("upload", error)

    def get_file(self, key: str, destination: str | Path) -> None:
        target = Path(destination)
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.client.download_file(self.bucket_name, self._key(key), str(target))
            os.chmod(target, 0o600)
        except (BotoCoreError, ClientError, OSError) as error:
            self._raise("download", error)

    def put_bytes(self, key: str, content: bytes, *, overwrite: bool = False) -> None:
        if not overwrite and self.exists(key):
            raise FileExistsError("Backup artifact already exists; refusing to overwrite.")
        try:
            self.client.put_object(Bucket=self.bucket_name, Key=self._key(key), Body=content)
        except (BotoCoreError, ClientError) as error:
            self._raise("upload", error)

    def list_keys(self, prefix: str) -> list[str]:
        normalized_prefix = prefix.rstrip("/")
        object_prefix = f"{self._key(normalized_prefix)}/" if normalized_prefix else (f"{self.prefix}/" if self.prefix else "")
        paginator = self.client.get_paginator("list_objects_v2")
        keys: list[str] = []
        try:
            for page in paginator.paginate(Bucket=self.bucket_name, Prefix=object_prefix):
                for item in page.get("Contents", []):
                    key = item.get("Key", "")
                    if self.prefix:
                        base = f"{self.prefix}/"
                        if key.startswith(base):
                            key = key[len(base):]
                    keys.append(key)
            return sorted(keys)
        except (BotoCoreError, ClientError) as error:
            self._raise("listing", error)

    def get_bytes(self, key: str) -> bytes:
        try:
            response = self.client.get_object(Bucket=self.bucket_name, Key=self._key(key))
            with response["Body"] as body:
                return body.read()
        except ClientError as error:
            code = str(error.response.get("Error", {}).get("Code", ""))
            status = error.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if code in {"NoSuchKey", "NotFound", "404"} or status == 404:
                raise FileNotFoundError("Backup artifact not found.") from error
            self._raise("download", error)
        except BotoCoreError as error:
            self._raise("download", error)
