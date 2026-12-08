from fastapi.testclient import TestClient

from app import main
from app.services import admin_auth_service, observability_service


def test_admin_session_cookie_supports_cross_site_frontend(tmp_path, monkeypatch):
    db_path = tmp_path / "knowledge.db"
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ADMIN_PASSWORD", "test-admin-password-strong")
    monkeypatch.setenv("ADMIN_COOKIE_SECURE", "true")
    monkeypatch.setenv("CORS_ORIGINS", "https://enterprise-knowledge-agent-web.onrender.com")
    monkeypatch.setattr(admin_auth_service, "_db_path", lambda: db_path)
    monkeypatch.setattr(observability_service, "_db_path", lambda: db_path)
    observability_service.initialize_traces()
    admin_auth_service.initialize_admin_auth()

    with TestClient(main.app, base_url="https://testserver") as client:
        login = client.post(
            "/admin/auth/login",
            json={"password": "test-admin-password-strong"},
        )
        assert login.status_code == 200
        cookie = login.headers["set-cookie"].lower()
        assert "admin_session=" in cookie
        assert "samesite=none" in cookie
        assert "secure" in cookie
        assert "httponly" in cookie

        csrf = login.json()["csrf_token"]
        logout = client.post(
            "/admin/auth/logout",
            headers={"X-Admin-CSRF": csrf},
        )
        assert logout.status_code == 200
        deleted_cookie = logout.headers["set-cookie"].lower()
        assert "admin_session=" in deleted_cookie
        assert "samesite=none" in deleted_cookie
        assert "secure" in deleted_cookie
        assert "httponly" in deleted_cookie
