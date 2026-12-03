from __future__ import annotations

import argparse
import base64
import json
import os
from typing import Mapping
from urllib.parse import urlparse

from sqlalchemy.engine import make_url


_TLS_MODES = {"require", "verify-ca", "verify-full"}


def _check(checks: list[dict[str, object]], check_id: str, status: str, message: str, variables: list[str] | None = None) -> None:
    item: dict[str, object] = {"id": check_id, "status": status, "message": message}
    if variables:
        item["required_env"] = variables
    checks.append(item)


def _https_endpoint(value: str) -> tuple[bool, str | None]:
    try:
        parsed = urlparse(value)
        valid = (
            parsed.scheme.lower() == "https"
            and bool(parsed.hostname)
            and parsed.username is None
            and parsed.password is None
            and not parsed.query
            and not parsed.fragment
            and parsed.path in {"", "/"}
        )
        return valid, parsed.hostname.lower() if valid and parsed.hostname else None
    except (TypeError, ValueError):
        return False, None


def _valid_prefix(value: str) -> bool:
    if not value:
        return True
    return (
        not value.startswith("/")
        and not value.endswith("/")
        and "\\" not in value
        and "\x00" not in value
        and all(part not in {"", ".", ".."} for part in value.split("/"))
    )


def build_resource_preflight_report(environ: Mapping[str, str] | None = None) -> dict[str, object]:
    """Validate production resource configuration without contacting providers.

    The report intentionally contains only check identifiers, safe messages and
    environment-variable names. It never includes configured values or URLs.
    """
    env = os.environ if environ is None else environ
    checks: list[dict[str, object]] = []

    database_url = env.get("DATABASE_URL", "").strip()
    database_host: str | None = None
    if not database_url:
        _check(checks, "database_url", "blocked", "DATABASE_URL is missing.", ["DATABASE_URL"])
    else:
        try:
            parsed_db = make_url(database_url)
            database_host = parsed_db.host.lower() if parsed_db.host else None
            if parsed_db.get_backend_name() not in {"postgres", "postgresql"}:
                _check(checks, "database_engine", "blocked", "DATABASE_URL must use PostgreSQL.", ["DATABASE_URL"])
            elif not parsed_db.host or not parsed_db.database or not parsed_db.username:
                _check(checks, "database_shape", "blocked", "DATABASE_URL must include a host, database and username.", ["DATABASE_URL"])
            else:
                _check(checks, "database_engine", "passed", "PostgreSQL connection URL shape is valid.")
            sslmode = str(parsed_db.query.get("sslmode", "")).lower()
            if sslmode in _TLS_MODES:
                _check(checks, "database_tls", "passed", "PostgreSQL TLS mode is explicitly enabled.")
            else:
                _check(checks, "database_tls", "blocked", "PostgreSQL URL must set sslmode=require, verify-ca or verify-full.", ["DATABASE_URL"])
            if database_host and ".neon.tech" not in database_host:
                _check(checks, "database_provider", "warning", "Database host does not look like a standard Neon hostname; verify the intended target.")
            else:
                _check(checks, "database_provider", "passed", "Database hostname matches the expected Neon hostname pattern.")
        except Exception:
            _check(checks, "database_url", "blocked", "DATABASE_URL is malformed; its value was not included in this report.", ["DATABASE_URL"])

    bucket = env.get("R2_BUCKET_NAME", "").strip()
    access_key = env.get("R2_ACCESS_KEY_ID", "").strip()
    secret_key = env.get("R2_SECRET_ACCESS_KEY", "").strip()
    account_id = env.get("R2_ACCOUNT_ID", "").strip()
    endpoint = env.get("R2_ENDPOINT_URL", "").strip()
    if not bucket:
        _check(checks, "r2_bucket", "blocked", "R2_BUCKET_NAME is missing.", ["R2_BUCKET_NAME"])
    elif "/" in bucket or "\\" in bucket:
        _check(checks, "r2_bucket", "blocked", "R2_BUCKET_NAME must be a bucket name, not a path.", ["R2_BUCKET_NAME"])
    else:
        _check(checks, "r2_bucket", "passed", "R2 bucket name is present.")
    if not access_key or not secret_key:
        missing = [name for name, value in (("R2_ACCESS_KEY_ID", access_key), ("R2_SECRET_ACCESS_KEY", secret_key)) if not value]
        _check(checks, "r2_credentials", "blocked", "R2 access credentials are incomplete.", missing)
    else:
        _check(checks, "r2_credentials", "passed", "R2 access credential variables are present.")
    if not endpoint and account_id:
        endpoint = f"https://{account_id}.r2.cloudflarestorage.com"
    if not endpoint:
        _check(checks, "r2_endpoint", "blocked", "Configure R2_ENDPOINT_URL or R2_ACCOUNT_ID.", ["R2_ENDPOINT_URL", "R2_ACCOUNT_ID"])
        source_host = None
    else:
        valid_endpoint, source_host = _https_endpoint(endpoint)
        if valid_endpoint:
            _check(checks, "r2_endpoint", "passed", "R2 endpoint uses HTTPS and contains no embedded credentials or query parameters.")
        else:
            _check(checks, "r2_endpoint", "blocked", "R2 endpoint must be a valid HTTPS URL without embedded credentials, query or fragment.", ["R2_ENDPOINT_URL"])
    prefix = env.get("R2_PREFIX", "").strip()
    if _valid_prefix(prefix):
        _check(checks, "r2_prefix", "passed", "R2 object prefix is safe.")
    else:
        _check(checks, "r2_prefix", "blocked", "R2_PREFIX contains an unsafe path segment.", ["R2_PREFIX"])

    encoded_key = env.get("BACKUP_ENCRYPTION_KEY", "").strip()
    try:
        encryption_key = base64.b64decode(encoded_key, validate=True) if encoded_key else b""
    except (ValueError, TypeError):
        encryption_key = b""
    if len(encryption_key) == 32:
        _check(checks, "backup_encryption_key", "passed", "Backup encryption key decodes to exactly 32 bytes.")
    else:
        _check(checks, "backup_encryption_key", "blocked", "BACKUP_ENCRYPTION_KEY must be Base64 for exactly 32 random bytes.", ["BACKUP_ENCRYPTION_KEY"])
    key_id = env.get("BACKUP_ENCRYPTION_KEY_ID", "").strip()
    if key_id and "://" not in key_id:
        _check(checks, "backup_key_reference", "passed", "Backup encryption key reference is present and opaque.")
    elif key_id:
        _check(checks, "backup_key_reference", "blocked", "BACKUP_ENCRYPTION_KEY_ID must be an opaque identifier, not a URL.", ["BACKUP_ENCRYPTION_KEY_ID"])
    else:
        _check(checks, "backup_key_reference", "warning", "BACKUP_ENCRYPTION_KEY_ID is optional but recommended for key rotation and recovery records.")

    backup_bucket = env.get("BACKUP_S3_BUCKET", "").strip()
    backup_endpoint = env.get("BACKUP_S3_ENDPOINT_URL", "").strip()
    backup_access = env.get("BACKUP_S3_ACCESS_KEY_ID", "").strip()
    backup_secret = env.get("BACKUP_S3_SECRET_ACCESS_KEY", "").strip()
    backup_missing = [
        name for name, value in (
            ("BACKUP_S3_BUCKET", backup_bucket),
            ("BACKUP_S3_ENDPOINT_URL", backup_endpoint),
            ("BACKUP_S3_ACCESS_KEY_ID", backup_access),
            ("BACKUP_S3_SECRET_ACCESS_KEY", backup_secret),
        ) if not value
    ]
    if backup_missing:
        _check(checks, "backup_destination", "blocked", "Independent S3-compatible backup destination configuration is incomplete.", backup_missing)
    else:
        valid_backup_endpoint, backup_host = _https_endpoint(backup_endpoint)
        if not valid_backup_endpoint:
            _check(checks, "backup_endpoint", "blocked", "BACKUP_S3_ENDPOINT_URL must be a valid HTTPS URL without embedded credentials or query parameters.", ["BACKUP_S3_ENDPOINT_URL"])
        elif source_host and (
            backup_host == source_host
            or (source_host.endswith(".r2.cloudflarestorage.com") and backup_host.endswith(".r2.cloudflarestorage.com"))
        ):
            _check(checks, "backup_isolation", "blocked", "Backup destination must not use the production R2 provider endpoint.")
        elif backup_bucket == bucket:
            _check(checks, "backup_isolation", "blocked", "Backup bucket must not be the same bucket as the production R2 bucket.")
        else:
            _check(checks, "backup_destination", "passed", "Independent S3-compatible backup destination variables are present.")
            _check(checks, "backup_isolation", "passed", "Backup endpoint and bucket are not identical to the production R2 target; provider separation still requires external verification.")
    backup_prefix = env.get("BACKUP_S3_PREFIX", "").strip()
    if _valid_prefix(backup_prefix):
        _check(checks, "backup_prefix", "passed", "Backup object prefix is safe.")
    else:
        _check(checks, "backup_prefix", "blocked", "BACKUP_S3_PREFIX contains an unsafe path segment.", ["BACKUP_S3_PREFIX"])

    statuses = {str(item["status"]) for item in checks}
    overall = "blocked" if "blocked" in statuses else ("warning" if "warning" in statuses else "ready")
    return {
        "format_version": 1,
        "scope": "configuration_shape_only_no_network_calls_no_resource_mutations",
        "status": overall,
        "checks": checks,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Read-only production resource configuration preflight; makes no network calls and never prints secret values."
    )
    parser.parse_args()
    report = build_resource_preflight_report()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["status"] == "blocked":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
