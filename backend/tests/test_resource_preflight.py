from __future__ import annotations

import base64

from app.storage.resource_preflight import build_resource_preflight_report


def _valid_environment() -> dict[str, str]:
    return {
        "DATABASE_URL": "postgresql+psycopg://eka:db-secret@ep-example-pooler.us-east-2.aws.neon.tech/eka?sslmode=require",
        "R2_ACCOUNT_ID": "a" * 32,
        "R2_BUCKET_NAME": "eka-production-private",
        "R2_ACCESS_KEY_ID": "r2-access-secret",
        "R2_SECRET_ACCESS_KEY": "r2-secret-secret",
        "R2_PREFIX": "documents",
        "BACKUP_ENCRYPTION_KEY": base64.b64encode(b"k" * 32).decode("ascii"),
        "BACKUP_ENCRYPTION_KEY_ID": "eka-backup-key-v1",
        "BACKUP_S3_BUCKET": "eka-independent-backups",
        "BACKUP_S3_ENDPOINT_URL": "https://s3.us-west-004.backblazeb2.com",
        "BACKUP_S3_ACCESS_KEY_ID": "backup-access-secret",
        "BACKUP_S3_SECRET_ACCESS_KEY": "backup-secret-secret",
        "BACKUP_S3_PREFIX": "enterprise-knowledge-agent",
    }


def test_complete_resource_configuration_is_ready():
    report = build_resource_preflight_report(_valid_environment())

    assert report["status"] == "ready"
    assert report["scope"] == "configuration_shape_only_no_network_calls_no_resource_mutations"
    assert all(item["status"] == "passed" for item in report["checks"])


def test_report_never_contains_secret_values_or_database_url():
    environment = _valid_environment()
    report_text = str(build_resource_preflight_report(environment))

    for secret in (
        "db-secret",
        "r2-access-secret",
        "r2-secret-secret",
        "backup-access-secret",
        "backup-secret-secret",
        environment["BACKUP_ENCRYPTION_KEY"],
    ):
        assert secret not in report_text
    assert "ep-example-pooler" not in report_text


def test_missing_database_tls_and_backup_key_are_blockers():
    environment = _valid_environment()
    environment["DATABASE_URL"] = "postgresql://eka:secret@db.example.invalid/eka"
    environment["BACKUP_ENCRYPTION_KEY"] = "not-base64"

    report = build_resource_preflight_report(environment)
    blockers = {item["id"] for item in report["checks"] if item["status"] == "blocked"}

    assert report["status"] == "blocked"
    assert "database_tls" in blockers
    assert "backup_encryption_key" in blockers


def test_sqlite_database_is_rejected():
    environment = _valid_environment()
    environment["DATABASE_URL"] = "sqlite:///./knowledge.db"

    report = build_resource_preflight_report(environment)
    blockers = {item["id"] for item in report["checks"] if item["status"] == "blocked"}

    assert "database_engine" in blockers


def test_backup_destination_must_be_independent_from_r2():
    environment = _valid_environment()
    environment["BACKUP_S3_ENDPOINT_URL"] = "https://aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.r2.cloudflarestorage.com"
    environment["BACKUP_S3_BUCKET"] = environment["R2_BUCKET_NAME"]

    report = build_resource_preflight_report(environment)
    blockers = {item["id"] for item in report["checks"] if item["status"] == "blocked"}

    assert report["status"] == "blocked"
    assert "backup_isolation" in blockers


def test_backup_destination_on_another_r2_account_is_not_independent():
    environment = _valid_environment()
    environment["BACKUP_S3_ENDPOINT_URL"] = "https://different-account.r2.cloudflarestorage.com"
    environment["BACKUP_S3_BUCKET"] = "separate-bucket"

    report = build_resource_preflight_report(environment)
    blockers = {item["id"] for item in report["checks"] if item["status"] == "blocked"}

    assert "backup_isolation" in blockers


def test_backup_configuration_is_required_for_full_resource_readiness():
    environment = _valid_environment()
    del environment["BACKUP_S3_SECRET_ACCESS_KEY"]

    report = build_resource_preflight_report(environment)
    destination = next(item for item in report["checks"] if item["id"] == "backup_destination")

    assert report["status"] == "blocked"
    assert destination["status"] == "blocked"
    assert "BACKUP_S3_SECRET_ACCESS_KEY" in destination["required_env"]


def test_invalid_endpoint_and_unsafe_prefix_are_blockers():
    environment = _valid_environment()
    environment["R2_ENDPOINT_URL"] = "http://user:password@r2.example.invalid/path?token=secret"
    environment["R2_PREFIX"] = "../private"

    report = build_resource_preflight_report(environment)
    blockers = {item["id"] for item in report["checks"] if item["status"] == "blocked"}

    assert "r2_endpoint" in blockers
    assert "r2_prefix" in blockers


def test_non_neon_database_hostname_is_a_warning_not_a_secret_leak():
    environment = _valid_environment()
    environment["DATABASE_URL"] = "postgresql://eka:secret@db.internal.example/eka?sslmode=verify-full"

    report = build_resource_preflight_report(environment)
    provider = next(item for item in report["checks"] if item["id"] == "database_provider")

    assert report["status"] == "warning"
    assert provider["status"] == "warning"
    assert "db.internal.example" not in str(report)
