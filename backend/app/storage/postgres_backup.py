from __future__ import annotations

import argparse
import base64
import hashlib
import json
import logging
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from uuid import uuid4

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from sqlalchemy.engine import make_url

from app.storage.backup_manifest import BackupManifest

logger = logging.getLogger(__name__)

_MAGIC = b"EKA-BACKUP\x01"
_NONCE_SIZE = 12
_TAG_SIZE = 16
_CHUNK_SIZE = 1024 * 1024
_ENCRYPTION_ALGORITHM = "AES-256-GCM"


class BackupError(RuntimeError):
    """Safe, provider-neutral backup failure."""


class BackupStorage(Protocol):
    def put_file(self, key: str, source: str | Path) -> None: ...


class LocalBackupStorage:
    """Local destination adapter for development and automated tests.

    Files are created exclusively and atomically; an existing backup is never
    overwritten. Production/offsite adapters can implement the same protocol.
    """

    def __init__(self, root: str | Path):
        self.root = Path(root).expanduser().resolve()

    def _path(self, key: str) -> Path:
        if (
            not isinstance(key, str)
            or not key
            or key.startswith("/")
            or "\\" in key
            or "\x00" in key
            or any(part in {"", ".", ".."} for part in key.split("/"))
        ):
            raise ValueError("Invalid backup artifact key.")
        path = (self.root / key).resolve()
        if path == self.root or self.root not in path.parents:
            raise ValueError("Invalid backup artifact key.")
        return path

    def put_file(self, key: str, source: str | Path) -> None:
        destination = self._path(key)
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(f".{destination.name}.{uuid4().hex}.tmp")
        try:
            with open(source, "rb") as input_stream, open(temporary, "xb") as output_stream:
                os.chmod(temporary, 0o600)
                shutil.copyfileobj(input_stream, output_stream, length=_CHUNK_SIZE)
                output_stream.flush()
                os.fsync(output_stream.fileno())
            # Hard-link is an atomic no-overwrite publish on the same filesystem.
            os.link(temporary, destination)
        except FileExistsError:
            raise FileExistsError("Backup artifact already exists; refusing to overwrite.") from None
        finally:
            temporary.unlink(missing_ok=True)


@dataclass(frozen=True)
class BackupResult:
    backup_id: str
    artifact_key: str
    size: int
    sha256: str
    encryption_algorithm: str
    key_reference: str


def _load_encryption_key(value: str | None = None) -> bytes:
    encoded = value if value is not None else os.getenv("BACKUP_ENCRYPTION_KEY", "")
    try:
        key = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError):
        raise BackupError("Backup encryption key is missing or invalid.") from None
    if len(key) != 32:
        raise BackupError("Backup encryption key must decode to exactly 32 bytes.")
    return key


def _pgpass_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace(":", "\\:")


def _connection_options(database_url: str) -> tuple[list[str], dict[str, str], str]:
    try:
        url = make_url(database_url)
    except Exception:
        raise BackupError("Database connection configuration is invalid.") from None
    if url.get_backend_name() not in {"postgres", "postgresql"}:
        raise BackupError("PostgreSQL backup requires a PostgreSQL DATABASE_URL.")
    if not url.host or not url.username or not url.database:
        raise BackupError("PostgreSQL connection configuration is incomplete.")
    if url.password is None:
        raise BackupError("PostgreSQL password is required for non-interactive backup.")

    host = url.host
    port = str(url.port or 5432)
    username = url.username
    database = url.database
    password = url.password
    arguments = [
        "--no-password",
        "--format=custom",
        "--no-owner",
        "--no-acl",
        "--host", host,
        "--port", port,
        "--username", username,
        "--dbname", database,
        "--file", "-",
    ]
    libpq_environment: dict[str, str] = {}
    for option in ("sslmode", "sslcert", "sslkey", "sslrootcert", "application_name", "connect_timeout"):
        value = url.query.get(option)
        if value:
            env_name = {
                "sslmode": "PGSSLMODE",
                "sslcert": "PGSSLCERT",
                "sslkey": "PGSSLKEY",
                "sslrootcert": "PGSSLROOTCERT",
                "application_name": "PGAPPNAME",
                "connect_timeout": "PGCONNECT_TIMEOUT",
            }[option]
            libpq_environment[env_name] = str(value)
    passfile_content = ":".join(
        _pgpass_escape(part) for part in (host, port, database, username, password)
    ) + "\n"
    return arguments, libpq_environment, passfile_content


def _encrypt_stream(source, destination, key: bytes) -> tuple[int, str]:
    nonce = os.urandom(_NONCE_SIZE)
    encryptor = Cipher(algorithms.AES(key), modes.GCM(nonce)).encryptor()
    digest = hashlib.sha256()
    size = 0

    def write(data: bytes) -> None:
        nonlocal size
        destination.write(data)
        digest.update(data)
        size += len(data)

    write(_MAGIC + nonce)
    while chunk := source.read(_CHUNK_SIZE):
        encrypted = encryptor.update(chunk)
        if encrypted:
            write(encrypted)
    final = encryptor.finalize()
    if final:
        write(final)
    write(encryptor.tag)
    destination.flush()
    os.fsync(destination.fileno())
    return size, digest.hexdigest()


def decrypt_backup_file(source_path: str | Path, destination_path: str | Path, key: bytes) -> None:
    """Decrypt and authenticate an artifact, publishing plaintext only on success."""
    source = Path(source_path)
    destination = Path(destination_path)
    if len(key) != 32:
        raise BackupError("Backup encryption key must contain 32 bytes.")
    temporary = destination.with_name(f".{destination.name}.{uuid4().hex}.tmp")
    try:
        with source.open("rb") as encrypted:
            header = encrypted.read(len(_MAGIC) + _NONCE_SIZE)
            if len(header) != len(_MAGIC) + _NONCE_SIZE or not header.startswith(_MAGIC):
                raise BackupError("Backup artifact format is invalid.")
            nonce = header[len(_MAGIC):]
            encrypted.seek(0, os.SEEK_END)
            total_size = encrypted.tell()
            ciphertext_size = total_size - len(header) - _TAG_SIZE
            if ciphertext_size < 0:
                raise BackupError("Backup artifact is truncated.")
            encrypted.seek(total_size - _TAG_SIZE)
            tag = encrypted.read(_TAG_SIZE)
            encrypted.seek(len(header))
            decryptor = Cipher(algorithms.AES(key), modes.GCM(nonce, tag)).decryptor()
            destination.parent.mkdir(parents=True, exist_ok=True)
            with temporary.open("xb") as plaintext:
                os.chmod(temporary, 0o600)
                remaining = ciphertext_size
                while remaining:
                    chunk = encrypted.read(min(_CHUNK_SIZE, remaining))
                    if not chunk:
                        raise BackupError("Backup artifact is truncated.")
                    remaining -= len(chunk)
                    plaintext.write(decryptor.update(chunk))
                plaintext.write(decryptor.finalize())
                plaintext.flush()
                os.fsync(plaintext.fileno())
        os.replace(temporary, destination)
    except BackupError:
        raise
    except Exception:
        raise BackupError("Backup artifact authentication or decryption failed.") from None
    finally:
        temporary.unlink(missing_ok=True)


def backup_postgres_database(
    database_url: str,
    storage: BackupStorage,
    manifest: BackupManifest,
    *,
    encryption_key: bytes | None = None,
    key_reference: str | None = None,
    pg_dump_path: str = "pg_dump",
) -> BackupResult:
    """Create, encrypt, checksum and store one PostgreSQL custom-format dump.

    The database password is supplied to libpq through a private temporary
    PGPASSFILE, never in command-line arguments, environment values or logs.
    The raw dump is streamed directly into AES-GCM encryption and is not
    written as a plaintext temporary file.
    """
    key = encryption_key if encryption_key is not None else _load_encryption_key()
    if len(key) != 32:
        raise BackupError("Backup encryption key must contain exactly 32 bytes.")
    reference = key_reference or os.getenv("BACKUP_ENCRYPTION_KEY_ID", "BACKUP_ENCRYPTION_KEY")
    if not reference or "://" in reference or any(token in reference.lower() for token in ("password=", "token=", "secret=")):
        raise BackupError("Backup encryption key reference is invalid.")

    arguments, libpq_environment, passfile_content = _connection_options(database_url)
    backup_id = manifest.backup_id
    artifact_key = f"database/{backup_id}/postgres.dump.enc"
    manifest.record_component("database", "running")

    pass_fd, passfile_path = tempfile.mkstemp(prefix="eka-pgpass-")
    encrypted_fd, encrypted_path = tempfile.mkstemp(prefix="eka-pgbackup-", suffix=".enc")
    os.close(encrypted_fd)
    process = None
    try:
        os.fchmod(pass_fd, 0o600)
        with os.fdopen(pass_fd, "w", encoding="utf-8") as passfile:
            passfile.write(passfile_content)
            passfile.flush()
            os.fsync(passfile.fileno())
        # Pass only the process environment required by libpq/pg_dump. In
        # particular, do not inherit DATABASE_URL or unrelated application secrets.
        environment = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": os.environ.get("HOME", ""),
            "LANG": os.environ.get("LANG", "C.UTF-8"),
        }
        environment.update(libpq_environment)
        environment["PGPASSFILE"] = passfile_path
        try:
            process = subprocess.Popen(
                [pg_dump_path, *arguments],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                env=environment,
                shell=False,
            )
        except FileNotFoundError:
            raise BackupError("pg_dump executable is not available.") from None

        assert process.stdout is not None
        with Path(encrypted_path).open("wb") as encrypted_output:
            os.chmod(encrypted_path, 0o600)
            size, checksum = _encrypt_stream(process.stdout, encrypted_output, key)
        return_code = process.wait()
        if return_code != 0:
            raise BackupError("pg_dump failed; database artifact was not published.")

        storage.put_file(artifact_key, encrypted_path)
        manifest.record_artifact(
            artifact_id=f"database-{backup_id}",
            component="database",
            storage="configured-backup-storage",
            key=artifact_key,
            size=size,
            sha256=checksum,
            status="encrypted",
            encryption_status="encrypted",
            encryption_algorithm=_ENCRYPTION_ALGORITHM,
            key_reference=reference,
        )
        manifest.record_component("database", "completed")
        manifest.record_encryption(
            status="encrypted",
            algorithm=_ENCRYPTION_ALGORITHM,
            key_reference=reference,
        )
        return BackupResult(
            backup_id=backup_id,
            artifact_key=artifact_key,
            size=size,
            sha256=checksum,
            encryption_algorithm=_ENCRYPTION_ALGORITHM,
            key_reference=reference,
        )
    except Exception as error:
        if process is not None and process.poll() is None:
            process.kill()
            process.wait()
        try:
            manifest.record_component("database", "failed", error_code="DATABASE_BACKUP_FAILED")
            manifest.add_error(stage="postgres_backup", code="DATABASE_BACKUP_FAILED")
        except Exception:
            logger.error("Could not persist PostgreSQL backup failure status.")
        if isinstance(error, BackupError):
            raise
        logger.error("PostgreSQL backup failed (%s).", type(error).__name__)
        raise BackupError("PostgreSQL backup failed.") from None
    finally:
        if process is not None and process.stdout is not None:
            process.stdout.close()
        Path(passfile_path).unlink(missing_ok=True)
        Path(encrypted_path).unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Create an encrypted PostgreSQL database backup.")
    parser.add_argument("--manifest", required=True, help="Path to the D6 backup manifest JSON.")
    parser.add_argument("--destination", required=True, help="Local backup destination directory.")
    parser.add_argument("--database-url-env", default="DATABASE_URL", help="Environment variable containing the PostgreSQL URL.")
    args = parser.parse_args()

    database_url = os.getenv(args.database_url_env, "")
    if not database_url:
        raise SystemExit("Database URL environment variable is not configured.")
    manifest_path = Path(args.manifest)
    manifest = BackupManifest.load(manifest_path) if manifest_path.exists() else BackupManifest.create(manifest_path)
    if manifest.payload["status"] == "completed":
        raise SystemExit("This backup manifest is already completed; create a new manifest for another run.")
    if manifest.payload["status"] in {"partial", "failed"}:
        raise SystemExit("This backup manifest is no longer resumable; create a new manifest for another run.")
    if manifest.payload["status"] == "pending":
        manifest.start()
    result = backup_postgres_database(
        database_url,
        LocalBackupStorage(args.destination),
        manifest,
    )
    print(json.dumps({
        "backup_id": result.backup_id,
        "artifact_key": result.artifact_key,
        "size": result.size,
        "sha256": result.sha256,
        "encryption_algorithm": result.encryption_algorithm,
        "key_reference": result.key_reference,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
