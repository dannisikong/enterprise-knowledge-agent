from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import main
from app.storage import production_preflight
from app.storage.object_storage import LocalObjectStorage, R2ObjectStorage


def _set_valid_production_environment(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://eka:secret@ep-example-pooler.us-east-2.aws.neon.tech/eka?sslmode=require",
    )
    monkeypatch.setenv("STORAGE_BACKEND", "r2")
    monkeypatch.setenv("R2_ACCOUNT_ID", "account-id")
    monkeypatch.setenv("R2_BUCKET_NAME", "private-bucket")
    monkeypatch.setenv("R2_ACCESS_KEY_ID", "access-key")
    monkeypatch.setenv("R2_SECRET_ACCESS_KEY", "secret-key")


def test_development_keeps_local_defaults(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("STORAGE_BACKEND", raising=False)

    production_preflight.validate_production_configuration()


def test_production_requires_postgres_and_r2(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("STORAGE_BACKEND", "local")

    with pytest.raises(RuntimeError) as error:
        production_preflight.validate_production_configuration()

    message = str(error.value)
    assert "DATABASE_URL is required" in message
    assert "PostgreSQL" in message
    assert "STORAGE_BACKEND must be r2" in message
    assert "secret" not in message


def test_production_rejects_postgres_without_required_tls(monkeypatch):
    _set_valid_production_environment(monkeypatch)
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://eka:secret@localhost/eka",
    )

    with pytest.raises(RuntimeError, match="sslmode=require"):
        production_preflight.validate_production_configuration()


def test_valid_production_configuration_passes(monkeypatch):
    _set_valid_production_environment(monkeypatch)

    production_preflight.validate_production_configuration()


def test_production_requires_all_r2_credentials(monkeypatch):
    _set_valid_production_environment(monkeypatch)
    monkeypatch.delenv("R2_SECRET_ACCESS_KEY")

    with pytest.raises(RuntimeError, match="R2_SECRET_ACCESS_KEY"):
        production_preflight.validate_production_configuration()


def test_production_rejects_non_https_r2_endpoint(monkeypatch):
    _set_valid_production_environment(monkeypatch)
    monkeypatch.setenv("R2_ENDPOINT_URL", "http://r2.example.invalid")

    with pytest.raises(RuntimeError, match="must use HTTPS"):
        production_preflight.validate_production_configuration()


def test_runtime_readiness_reports_each_dependency_without_leaking_errors(monkeypatch, tmp_path):
    monkeypatch.setattr(production_preflight, "check_database_connection", lambda: True)
    monkeypatch.setattr(
        production_preflight,
        "check_object_storage",
        lambda _storage: (_ for _ in ()).throw(RuntimeError("secret endpoint details")),
    )

    result = production_preflight.runtime_readiness(
        lambda: LocalObjectStorage(tmp_path / "uploads")
    )

    assert result == {
        "ready": False,
        "checks": {"database": "ok", "object_storage": "failed"},
    }
    assert "secret" not in str(result)


def test_runtime_readiness_passes_when_both_dependencies_are_healthy(monkeypatch, tmp_path):
    monkeypatch.setattr(production_preflight, "check_database_connection", lambda: True)
    monkeypatch.setattr(production_preflight, "check_object_storage", lambda _storage: True)

    result = production_preflight.runtime_readiness(
        lambda: LocalObjectStorage(tmp_path / "uploads")
    )

    assert result == {
        "ready": True,
        "checks": {"database": "ok", "object_storage": "ok"},
    }


def test_r2_readiness_checks_bucket_access():
    class FakeClient:
        def __init__(self):
            self.called_with = None

        def head_bucket(self, **kwargs):
            self.called_with = kwargs

    client = FakeClient()
    storage = R2ObjectStorage(
        bucket_name="private-bucket",
        endpoint_url="https://account-id.r2.cloudflarestorage.com",
        access_key_id="access-key",
        secret_access_key="secret-key",
        client=client,
    )

    assert production_preflight.check_object_storage(storage) is True
    assert client.called_with == {"Bucket": "private-bucket"}



def test_ready_endpoint_returns_503_when_dependency_is_unavailable(monkeypatch):
    monkeypatch.setattr(main, "validate_production_configuration", lambda: None)
    monkeypatch.setattr(main, "initialize_storage", lambda: None)
    monkeypatch.setattr(main, "initialize_sessions", lambda: None)
    monkeypatch.setattr(main, "initialize_conversations", lambda: None)
    monkeypatch.setattr(main, "cleanup_expired_data", lambda: None)
    monkeypatch.setattr(
        main,
        "runtime_readiness",
        lambda _factory: {
            "ready": False,
            "checks": {"database": "ok", "object_storage": "failed"},
        },
    )

    with TestClient(main.app) as client:
        response = client.get("/ready")

    assert response.status_code == 503
    assert response.json()["detail"] == {
        "status": "not_ready",
        "checks": {"database": "ok", "object_storage": "failed"},
    }


def test_ready_endpoint_returns_200_when_dependencies_are_healthy(monkeypatch):
    monkeypatch.setattr(main, "validate_production_configuration", lambda: None)
    monkeypatch.setattr(main, "initialize_storage", lambda: None)
    monkeypatch.setattr(main, "initialize_sessions", lambda: None)
    monkeypatch.setattr(main, "initialize_conversations", lambda: None)
    monkeypatch.setattr(main, "cleanup_expired_data", lambda: None)
    monkeypatch.setattr(
        main,
        "runtime_readiness",
        lambda _factory: {
            "ready": True,
            "checks": {"database": "ok", "object_storage": "ok"},
        },
    )

    with TestClient(main.app) as client:
        response = client.get("/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "checks": {"database": "ok", "object_storage": "ok"},
    }
