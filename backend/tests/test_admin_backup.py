import asyncio
import base64
import io
import json
import zipfile

import pytest

from app.services import admin_backup_service, document_service
from app.storage.demo_backup import restore_demo_backup
from app.storage.demo_backup_gate import DemoBackupGate
from app.storage.object_storage import LocalObjectStorage


def configure_demo(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("APP_ENV", "demo")
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY", base64.b64encode(b"k" * 32).decode())
    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY_ID", "test-key-v1")
    monkeypatch.setattr(document_service, "DATA_DIR", tmp_path)
    monkeypatch.setattr(document_service, "DB_PATH", tmp_path / "knowledge.db")
    monkeypatch.setattr(document_service, "UPLOAD_DIR", tmp_path / "uploads")
    document_service.initialize_storage()
    storage = LocalObjectStorage(document_service.UPLOAD_DIR)
    storage.put("session-a/documents/example.txt", b"encrypted backup fixture")


def test_admin_backup_creates_encrypted_download_package(tmp_path, monkeypatch):
    configure_demo(tmp_path, monkeypatch)

    result = admin_backup_service.create_admin_backup()
    assert result["status"] == "ready"
    assert result["objects_count"] == 1
    assert result["archive_size"] > 0

    claimed = admin_backup_service.claim_admin_backup_download(result["download_token"])
    assert claimed is not None
    archive_path, directory = claimed
    with zipfile.ZipFile(archive_path) as archive:
        assert set(archive.namelist()) == {
            "manifest.json",
            "database/knowledge.db.enc",
            "objects/objects.tar.enc",
        }
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["status"] == "completed"
        assert archive.read("database/knowledge.db.enc").startswith(b"EKA-BACKUP\x01")
        assert archive.read("objects/objects.tar.enc").startswith(b"EKA-BACKUP\x01")

        extracted = tmp_path / "extracted"
        for name in archive.namelist():
            destination = extracted / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(archive.read(name))

    restored = restore_demo_backup(extracted, tmp_path / "restored", encryption_key=b"k" * 32)
    assert restored["status"] == "completed"
    restored_object = tmp_path / "restored" / "uploads" / "session-a" / "documents" / "example.txt"
    assert restored_object.read_bytes() == b"encrypted backup fixture"

    assert admin_backup_service.claim_admin_backup_download(result["download_token"]) is None
    admin_backup_service.cleanup_admin_backup_download(directory)
    assert not directory.exists()


def test_admin_backup_requires_demo_local_storage_and_encryption_key(tmp_path, monkeypatch):
    configure_demo(tmp_path, monkeypatch)
    monkeypatch.delenv("BACKUP_ENCRYPTION_KEY")
    with pytest.raises(admin_backup_service.AdminBackupError, match="encryption key"):
        admin_backup_service.create_admin_backup()

    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY", base64.b64encode(b"k" * 32).decode())
    monkeypatch.setenv("STORAGE_BACKEND", "r2")
    with pytest.raises(admin_backup_service.AdminBackupError, match="STORAGE_BACKEND=local"):
        admin_backup_service.create_admin_backup()


def test_download_token_rejects_invalid_and_unknown_values(tmp_path, monkeypatch):
    configure_demo(tmp_path, monkeypatch)
    assert admin_backup_service.claim_admin_backup_download("../unsafe") is None
    assert admin_backup_service.claim_admin_backup_download("A" * 43) is None


def test_shared_requests_are_drained_before_exclusive_backup(tmp_path):
    gate = DemoBackupGate(None, tmp_path, acquire_timeout=1)
    shared = gate.try_shared_lock()
    assert shared is not None

    import fcntl
    import os

    async def run():
        pending = asyncio.create_task(gate.acquire_backup_lock())
        for _ in range(50):
            if gate.marker_path.exists():
                break
            await asyncio.sleep(0.01)
        assert gate.marker_path.exists()
        assert gate.try_shared_lock() is None
        fcntl.flock(shared, fcntl.LOCK_UN)
        os.close(shared)
        lease = await pending
        assert lease is not None
        assert gate.try_shared_lock() is None
        gate.release_backup_lock(lease)
        after = gate.try_shared_lock()
        assert after is not None
        fcntl.flock(after, fcntl.LOCK_UN)
        os.close(after)

    asyncio.run(run())


def test_backup_lock_timeout_clears_maintenance_marker(tmp_path):
    gate = DemoBackupGate(None, tmp_path, acquire_timeout=0.05)
    shared = gate.try_shared_lock()
    assert shared is not None

    async def run():
        with pytest.raises(TimeoutError):
            await gate.acquire_backup_lock()

    asyncio.run(run())
    assert not gate.marker_path.exists()

    import fcntl
    import os
    fcntl.flock(shared, fcntl.LOCK_UN)
    os.close(shared)
    after = gate.try_shared_lock()
    assert after is not None
    fcntl.flock(after, fcntl.LOCK_UN)
    os.close(after)


def test_admin_backup_http_flow_requires_admin_csrf_and_uses_one_time_download(
    tmp_path, monkeypatch
):
    from fastapi.testclient import TestClient
    from app import main
    from app.services import admin_auth_service

    configure_demo(tmp_path, monkeypatch)
    monkeypatch.setenv("ADMIN_PASSWORD", "test-admin-password-strong")
    monkeypatch.setenv("ADMIN_COOKIE_SECURE", "false")
    monkeypatch.setenv("CORS_ORIGINS", "http://testserver")
    monkeypatch.setattr(admin_auth_service, "_db_path", lambda: tmp_path / "knowledge.db")

    with TestClient(main.app) as client:
        assert client.post("/admin/backups").status_code == 401
        login = client.post(
            "/admin/auth/login",
            json={"password": "test-admin-password-strong"},
        )
        assert login.status_code == 200
        csrf = login.json()["csrf_token"]
        assert client.post(
            "/admin/backups",
            headers={"X-Admin-CSRF": "incorrect"},
        ).status_code == 401

        created = client.post(
            "/admin/backups",
            headers={"X-Admin-CSRF": csrf},
        )
        assert created.status_code == 200
        payload = created.json()
        assert payload["status"] == "ready"
        assert "download_token" not in payload
        set_cookie = created.headers.get("set-cookie", "").lower()
        assert "admin_backup_download=" in set_cookie
        assert "httponly" in set_cookie
        assert "samesite=strict" in set_cookie
        assert "path=/admin/backups/download" in set_cookie

        downloaded = client.get(
            "/admin/backups/download", headers={"Referer": "http://testserver/admin"}
        )
        assert downloaded.status_code == 200
        assert downloaded.headers["content-type"].startswith("application/zip")
        assert "admin_backup_download=" in downloaded.headers.get("set-cookie", "")
        with zipfile.ZipFile(io.BytesIO(downloaded.content)) as archive:
            assert "database/knowledge.db.enc" in archive.namelist()
        assert client.get(
            "/admin/backups/download", headers={"Referer": "http://testserver/admin"}
        ).status_code == 404


def test_demo_gate_returns_retryable_503_during_backup(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_ENV", "demo")
    gate = DemoBackupGate(None, tmp_path)
    lease = asyncio.run(gate.acquire_backup_lock())
    assert lease is not None

    sent = []

    async def downstream(scope, receive, send):
        raise AssertionError("The downstream app must not run during backup maintenance.")

    middleware = DemoBackupGate(downstream, tmp_path)

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "method": "GET",
        "path": "/health",
        "headers": [],
        "query_string": b"",
        "server": ("testserver", 80),
        "client": ("127.0.0.1", 12345),
        "scheme": "http",
        "http_version": "1.1",
    }
    try:
        asyncio.run(middleware(scope, receive, send))
    finally:
        gate.release_backup_lock(lease)

    start = next(item for item in sent if item["type"] == "http.response.start")
    assert start["status"] == 503
    assert (b"retry-after", b"3") in start["headers"]
