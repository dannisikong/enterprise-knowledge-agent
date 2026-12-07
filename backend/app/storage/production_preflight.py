from __future__ import annotations

import os
from typing import Callable

from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.storage.database import create_database_engine, get_database_url
from app.storage.object_storage import LocalObjectStorage, ObjectStorage, R2ObjectStorage


PRODUCTION_ENVIRONMENTS = {"production", "prod"}
DEMO_ENVIRONMENT = "demo"


def _app_environment() -> str:
    return os.getenv("APP_ENV", "development").strip().lower()


def is_production_environment() -> bool:
    return _app_environment() in PRODUCTION_ENVIRONMENTS


def is_demo_environment() -> bool:
    return _app_environment() == DEMO_ENVIRONMENT


def validate_demo_configuration() -> None:
    """Keep the free demo on SQLite and local files, even if cloud env vars linger."""
    errors: list[str] = []
    if os.getenv("DATABASE_URL", "").strip():
        errors.append("DATABASE_URL must be unset in demo; the demo uses SQLite.")
    storage_backend = os.getenv("STORAGE_BACKEND", "local").strip().lower()
    if storage_backend != "local":
        errors.append("STORAGE_BACKEND must be local in demo; the demo uses local filesystem storage.")
    if errors:
        raise RuntimeError("Demo configuration is invalid: " + " ".join(errors))


def validate_production_configuration() -> None:
    """Validate the selected runtime profile without provisioning or mutating resources.

    Demo mode is explicitly pinned to SQLite/local storage. Production continues
    to fail closed unless PostgreSQL with TLS and R2 are fully configured.
    Development and test environments retain their existing defaults.
    """
    if is_demo_environment():
        validate_demo_configuration()
        return
    if not is_production_environment():
        return

    errors: list[str] = []
    configured_database_url = os.getenv("DATABASE_URL", "").strip()
    if not configured_database_url:
        errors.append("DATABASE_URL is required in production and must point to PostgreSQL.")
    else:
        try:
            parsed = make_url(get_database_url())
            if parsed.get_backend_name() not in {"postgres", "postgresql"}:
                errors.append("DATABASE_URL must point to PostgreSQL in production.")
            sslmode = str(parsed.query.get("sslmode", "")).lower()
            if sslmode not in {"require", "verify-ca", "verify-full"}:
                errors.append("DATABASE_URL must require TLS using sslmode=require or stricter.")
        except Exception:
            errors.append("DATABASE_URL is invalid.")

    storage_backend = os.getenv("STORAGE_BACKEND", "local").strip().lower()
    if storage_backend != "r2":
        errors.append("STORAGE_BACKEND must be r2 in production.")

    required_r2_values = {
        "R2_BUCKET_NAME": os.getenv("R2_BUCKET_NAME", "").strip(),
        "R2_ACCESS_KEY_ID": os.getenv("R2_ACCESS_KEY_ID", "").strip(),
        "R2_SECRET_ACCESS_KEY": os.getenv("R2_SECRET_ACCESS_KEY", "").strip(),
    }
    for name, value in required_r2_values.items():
        if not value:
            errors.append(f"{name} is required when production object storage is R2.")

    endpoint = os.getenv("R2_ENDPOINT_URL", "").strip()
    account_id = os.getenv("R2_ACCOUNT_ID", "").strip()
    if not endpoint and not account_id:
        errors.append("R2_ENDPOINT_URL or R2_ACCOUNT_ID is required in production.")
    if endpoint and not endpoint.lower().startswith("https://"):
        errors.append("R2_ENDPOINT_URL must use HTTPS.")

    if errors:
        raise RuntimeError("Production configuration is invalid: " + " ".join(errors))


def check_database_connection() -> bool:
    engine = create_database_engine()
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    finally:
        engine.dispose()


def check_object_storage(storage: ObjectStorage) -> bool:
    if isinstance(storage, R2ObjectStorage):
        storage.check_bucket_access()
        return True
    if isinstance(storage, LocalObjectStorage):
        root = storage.root
        target = root if root.exists() else root.parent
        return target.exists() and target.is_dir() and os.access(target, os.R_OK | os.W_OK)
    return False


def runtime_readiness(
    storage_factory: Callable[[], ObjectStorage],
) -> dict[str, object]:
    """Return safe component status without exposing provider errors or secrets."""
    checks = {"database": "failed", "object_storage": "failed"}
    try:
        if check_database_connection():
            checks["database"] = "ok"
    except Exception:
        pass
    try:
        if check_object_storage(storage_factory()):
            checks["object_storage"] = "ok"
    except Exception:
        pass
    ready = all(value == "ok" for value in checks.values())
    return {"ready": ready, "checks": checks}
