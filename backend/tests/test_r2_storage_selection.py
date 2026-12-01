from __future__ import annotations

import asyncio
import io

import pytest
from fastapi import HTTPException, UploadFile

from app.services import document_service
from app.storage.object_storage import LocalObjectStorage, ObjectStorageError, R2ObjectStorage
from app import main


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



def test_r2_backed_document_operations_remain_session_isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(document_service, "DATA_DIR", tmp_path)
    monkeypatch.setattr(document_service, "UPLOAD_DIR", tmp_path / "local-uploads")
    monkeypatch.setattr(document_service, "DB_PATH", tmp_path / "knowledge.db")
    monkeypatch.setattr(document_service, "embeddings_configured", lambda: False)
    storage = LocalObjectStorage(tmp_path / "r2-test-bucket")
    monkeypatch.setattr(document_service, "get_object_storage", lambda: storage)
    document_service.initialize_storage()

    upload = UploadFile(filename="private.txt", file=io.BytesIO(b"session private document content"))
    result = asyncio.run(document_service.upload_document(upload, "session-a"))
    object_keys = storage.list(f"{result['id']}.")

    assert len(object_keys) == 1
    assert document_service.get_document_text(result["id"], "session-b") is None
    assert document_service.delete_document(result["id"], "session-b") is False
    assert storage.exists(object_keys[0]) is True

    assert document_service.delete_document(result["id"], "session-a") is True
    assert storage.exists(object_keys[0]) is False



def test_document_upload_returns_safe_503_when_object_storage_is_unavailable(monkeypatch):
    async def unavailable_upload(file, session_id):
        raise ObjectStorageError("provider secret and endpoint details")

    monkeypatch.setattr(main, "upload_document", unavailable_upload)
    monkeypatch.setattr(main, "audit_security_event", lambda *args, **kwargs: None)
    upload = UploadFile(filename="policy.txt", file=io.BytesIO(b"content"))

    with pytest.raises(HTTPException) as error:
        asyncio.run(main.create_document(upload, {"id": "session-a"}))

    assert error.value.status_code == 503
    assert error.value.detail == "Document storage is temporarily unavailable. Please retry."
    assert "secret" not in error.value.detail


def test_zip_member_storage_failure_message_is_safe():
    message = document_service._safe_zip_member_error(
        ObjectStorageError("provider secret and internal endpoint")
    )
    assert message == "Object storage is temporarily unavailable. Please retry."
    assert "secret" not in message
