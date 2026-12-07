from __future__ import annotations

import pytest
from sqlalchemy.engine import make_url

from app.services.document_service import get_object_storage
from app.storage.database import get_database_url
from app.storage.object_storage import LocalObjectStorage
from app.storage.production_preflight import validate_production_configuration


def _clear_cloud_environment(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    for name in (
        "R2_ACCOUNT_ID",
        "R2_ENDPOINT_URL",
        "R2_BUCKET_NAME",
        "R2_ACCESS_KEY_ID",
        "R2_SECRET_ACCESS_KEY",
    ):
        monkeypatch.delenv(name, raising=False)


def test_demo_without_cloud_credentials_selects_sqlite_and_local_storage(monkeypatch):
    monkeypatch.setenv("APP_ENV", "demo")
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    _clear_cloud_environment(monkeypatch)

    validate_production_configuration()

    assert make_url(get_database_url()).get_backend_name() == "sqlite"
    assert isinstance(get_object_storage(), LocalObjectStorage)


def test_demo_rejects_any_database_url_to_prevent_postgres_selection(monkeypatch):
    monkeypatch.setenv("APP_ENV", "demo")
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@example.invalid/demo")
    monkeypatch.setenv("STORAGE_BACKEND", "local")

    with pytest.raises(RuntimeError, match="DATABASE_URL must be unset"):
        validate_production_configuration()


def test_demo_rejects_r2_storage_selector(monkeypatch):
    monkeypatch.setenv("APP_ENV", "demo")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("STORAGE_BACKEND", "r2")

    with pytest.raises(RuntimeError, match="STORAGE_BACKEND must be local"):
        validate_production_configuration()


def test_demo_defaults_to_local_storage_when_selector_is_omitted(monkeypatch):
    monkeypatch.setenv("APP_ENV", "demo")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("STORAGE_BACKEND", raising=False)
    _clear_cloud_environment(monkeypatch)

    validate_production_configuration()

    assert make_url(get_database_url()).get_backend_name() == "sqlite"
    assert isinstance(get_object_storage(), LocalObjectStorage)
