from __future__ import annotations

import pytest

from app.services import document_service
from app.storage.object_storage import LocalObjectStorage, R2ObjectStorage


def test_local_storage_remains_default(tmp_path, monkeypatch):
    monkeypatch.setattr(document_service, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.delenv("STORAGE_BACKEND", raising=False)
    assert isinstance(document_service.get_object_storage(), LocalObjectStorage)


def test_r2_storage_is_selected_only_when_explicitly_configured(monkeypatch):
    monkeypatch.setenv("STORAGE_BACKEND", "r2")
    monkeypatch.setenv("R2_ACCOUNT_ID", "account-id")
    monkeypatch.setenv("R2_BUCKET_NAME", "private-bucket")
    monkeypatch.setenv("R2_ACCESS_KEY_ID", "access-key")
    monkeypatch.setenv("R2_SECRET_ACCESS_KEY", "secret-key")

    storage = document_service.get_object_storage()

    assert isinstance(storage, R2ObjectStorage)
    assert storage.bucket_name == "private-bucket"
    assert storage.client.meta.endpoint_url == "https://account-id.r2.cloudflarestorage.com"


def test_unknown_storage_backend_fails_closed(monkeypatch):
    monkeypatch.setenv("STORAGE_BACKEND", "remote-but-unknown")
    with pytest.raises(RuntimeError, match="Unsupported STORAGE_BACKEND"):
        document_service.get_object_storage()


def test_r2_selection_rejects_missing_credentials(monkeypatch):
    monkeypatch.setenv("STORAGE_BACKEND", "r2")
    monkeypatch.delenv("R2_ACCOUNT_ID", raising=False)
    monkeypatch.delenv("R2_ENDPOINT_URL", raising=False)
    monkeypatch.delenv("R2_BUCKET_NAME", raising=False)
    monkeypatch.delenv("R2_ACCESS_KEY_ID", raising=False)
    monkeypatch.delenv("R2_SECRET_ACCESS_KEY", raising=False)
    with pytest.raises(ValueError, match="configuration is incomplete"):
        document_service.get_object_storage()
