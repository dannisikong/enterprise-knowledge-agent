from __future__ import annotations

import ipaddress
import os
from pathlib import Path
from urllib.parse import urlsplit
from typing import Literal

from fastapi import APIRouter, Cookie, Header, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from app.services.admin_auth_service import (
    authenticate_admin, validate_admin_session, revoke_admin_session,
    record_admin_access, rotate_admin_csrf_token, validate_admin_cookie_session,
    validate_admin_session_readonly,
)
from app.services.admin_observability_service import (
    admin_dashboard, admin_list_traces, admin_get_trace, admin_audit_logs,
)
from app.services import document_service, admin_evaluation_service
from app.services.admin_backup_service import (
    AdminBackupError, claim_admin_backup_download, cleanup_admin_backup_download,
    create_admin_backup,
)
from app.storage.demo_backup_gate import DemoBackupGate

router = APIRouter(prefix="/admin", tags=["admin-observability"])


class AdminLoginRequest(BaseModel):
    password: str = Field(min_length=1, max_length=256)


def _client_ip(request: Request) -> str:
    if request.client is None:
        return "unknown"
    try:
        return ipaddress.ip_address(request.client.host).compressed
    except ValueError:
        return "unknown"


def _allowed_origins() -> set[str]:
    return {
        origin.strip().rstrip("/")
        for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
        if origin.strip()
    }


def _require_same_origin(request: Request) -> None:
    origin = request.headers.get("origin", "").rstrip("/")
    if not origin or origin not in _allowed_origins():
        raise HTTPException(status_code=403, detail="A trusted request origin is required.")


def _require_download_origin(request: Request) -> None:
    allowed = _allowed_origins()
    origin = request.headers.get("origin", "").rstrip("/")
    if origin and origin in allowed:
        return
    referer = request.headers.get("referer", "")
    if referer:
        try:
            parsed = urlsplit(referer)
            referer_origin = f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
        except ValueError:
            referer_origin = ""
        if referer_origin and referer_origin in allowed:
            return
    if request.headers.get("sec-fetch-site", "").lower() in {"same-origin", "same-site"}:
        return
    raise HTTPException(status_code=403, detail="A trusted same-site download navigation is required.")


def _require_admin(request: Request, token: str | None, csrf: str | None) -> None:
    if not validate_admin_session(token, csrf):
        record_admin_access("access_denied", _client_ip(request))
        raise HTTPException(status_code=401, detail="Admin authentication required.")


@router.post("/auth/login")
async def admin_login(payload: AdminLoginRequest, request: Request, response: Response) -> dict:
    result = authenticate_admin(payload.password, _client_ip(request))
    if result is None:
        raise HTTPException(status_code=401, detail="Invalid admin credentials or login temporarily limited.")
    response.set_cookie(
        key="admin_session",
        value=result["token"],
        httponly=True,
        secure=os.getenv("ADMIN_COOKIE_SECURE", "true").lower() in {"1", "true", "yes", "on"},
        samesite="none",
        path="/",
        max_age=8 * 60 * 60,
    )
    return {"authenticated": True, "csrf_token": result["csrf_token"], "expires_at": result["expires_at"]}


@router.post("/auth/csrf")
async def admin_csrf(request: Request, admin_session: str | None = Cookie(default=None)) -> dict:
    # This endpoint intentionally rotates the token after a strict Origin check.
    # The HttpOnly session cookie is never exposed to JavaScript.
    _require_same_origin(request)
    csrf = rotate_admin_csrf_token(admin_session)
    if csrf is None:
        raise HTTPException(status_code=401, detail="Admin authentication required.")
    return {"csrf_token": csrf}


@router.get("/auth/me")
async def admin_me(request: Request, admin_session: str | None = Cookie(default=None),
                   x_admin_csrf: str | None = Header(default=None)) -> dict:
    _require_admin(request, admin_session, x_admin_csrf)
    return {"authenticated": True}


@router.post("/auth/logout")
async def admin_logout(request: Request, response: Response,
                       admin_session: str | None = Cookie(default=None),
                       x_admin_csrf: str | None = Header(default=None)) -> dict:
    _require_admin(request, admin_session, x_admin_csrf)
    revoke_admin_session(admin_session, _client_ip(request))
    response.delete_cookie("admin_session", path="/", httponly=True,
                           secure=os.getenv("ADMIN_COOKIE_SECURE", "true").lower() in {"1", "true", "yes", "on"},
                           samesite="none")
    return {"logged_out": True}


@router.get("/observability/dashboard")
async def dashboard(request: Request, days: int = Query(default=7, ge=1, le=90),
                    admin_session: str | None = Cookie(default=None),
                    x_admin_csrf: str | None = Header(default=None)) -> dict:
    _require_admin(request, admin_session, x_admin_csrf)
    record_admin_access("dashboard_viewed", _client_ip(request))
    return admin_dashboard(days)


@router.get("/observability/traces")
async def traces(request: Request, limit: int = Query(default=50, ge=1, le=100),
                 offset: int = Query(default=0, ge=0),
                 status: Literal["success", "no_answer", "error", "cancelled"] | None = None,
                 query: str | None = Query(default=None, max_length=100),
                 start_date: str | None = Query(default=None, max_length=30),
                 end_date: str | None = Query(default=None, max_length=30),
                 admin_session: str | None = Cookie(default=None),
                 x_admin_csrf: str | None = Header(default=None)) -> dict:
    _require_admin(request, admin_session, x_admin_csrf)
    record_admin_access("trace_list_viewed", _client_ip(request))
    return admin_list_traces(limit=limit, offset=offset, status=status, query=query,
                             start_date=start_date, end_date=end_date)


@router.get("/observability/traces/{trace_id}")
async def trace_detail(request: Request, trace_id: str,
                       admin_session: str | None = Cookie(default=None),
                       x_admin_csrf: str | None = Header(default=None)) -> dict:
    _require_admin(request, admin_session, x_admin_csrf)
    record_admin_access("trace_detail_viewed", _client_ip(request))
    trace = admin_get_trace(trace_id)
    if trace is None:
        raise HTTPException(status_code=404, detail="Trace not found.")
    return trace


@router.get("/observability/audit-logs")
async def audit_logs(request: Request, limit: int = Query(default=50, ge=1, le=100),
                     admin_session: str | None = Cookie(default=None),
                     x_admin_csrf: str | None = Header(default=None)) -> list[dict]:
    _require_admin(request, admin_session, x_admin_csrf)
    record_admin_access("audit_logs_viewed", _client_ip(request))
    return admin_audit_logs(limit)


class AdminEvaluationRunRequest(BaseModel):
    category: str | None = Field(default=None, max_length=64)
    question_ids: list[str] = Field(default_factory=list, max_length=100)
    k: int = Field(default=5, ge=1, le=10)


@router.get("/evaluation/dataset")
async def evaluation_dataset(
    request: Request,
    admin_session: str | None = Cookie(default=None),
    x_admin_csrf: str | None = Header(default=None),
) -> dict:
    _require_admin(request, admin_session, x_admin_csrf)
    record_admin_access("evaluation_dataset_viewed", _client_ip(request))
    return admin_evaluation_service.get_dataset()


@router.get("/evaluation/reports")
async def evaluation_reports(
    request: Request,
    limit: int = Query(default=20, ge=1, le=30),
    admin_session: str | None = Cookie(default=None),
    x_admin_csrf: str | None = Header(default=None),
) -> list[dict]:
    _require_admin(request, admin_session, x_admin_csrf)
    return admin_evaluation_service.list_reports(limit)


@router.get("/evaluation/reports/{run_id}")
async def evaluation_report(
    request: Request,
    run_id: str,
    admin_session: str | None = Cookie(default=None),
    x_admin_csrf: str | None = Header(default=None),
) -> dict:
    _require_admin(request, admin_session, x_admin_csrf)
    report = admin_evaluation_service.get_report(run_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Evaluation report not found.")
    return report


@router.post("/evaluation/runs")
async def create_evaluation_run(
    payload: AdminEvaluationRunRequest,
    request: Request,
    admin_session: str | None = Cookie(default=None),
    x_admin_csrf: str | None = Header(default=None),
) -> dict:
    _require_admin(request, admin_session, x_admin_csrf)
    record_admin_access("keyword_evaluation_started", _client_ip(request))
    try:
        return await run_in_threadpool(
            admin_evaluation_service.run_keyword_evaluation,
            category=payload.category,
            question_ids=payload.question_ids,
            k=payload.k,
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/backups")
async def create_backup(
    request: Request,
    response: Response,
    admin_session: str | None = Cookie(default=None),
    x_admin_csrf: str | None = Header(default=None),
) -> dict:
    # This route bypasses the shared request gate, so reject invalid credentials
    # without writing an audit row before the exclusive snapshot lock is acquired.
    if not validate_admin_session_readonly(admin_session, x_admin_csrf):
        raise HTTPException(status_code=401, detail="Admin authentication required.")
    gate = DemoBackupGate(None, document_service.DATA_DIR)
    try:
        lease = await gate.acquire_backup_lock()
    except TimeoutError:
        raise HTTPException(
            status_code=409,
            detail="The service is busy. No backup was created; please retry shortly.",
        ) from None
    except OSError:
        raise HTTPException(
            status_code=503,
            detail="The Demo backup coordination mechanism is unavailable.",
        ) from None
    if lease is None:
        raise HTTPException(
            status_code=409,
            detail="Another backup is being prepared. Please wait and retry.",
        )

    try:
        # This audit write is intentionally inside the exclusive gate and before
        # the snapshot, so it cannot race with the SQLite/object consistency point.
        record_admin_access("backup_requested", _client_ip(request))
        result = await run_in_threadpool(create_admin_backup)
        download_token = result.pop("download_token")
        response.headers["Cache-Control"] = "no-store"
        response.set_cookie(
            key="admin_backup_download",
            value=download_token,
            httponly=True,
            secure=os.getenv("ADMIN_COOKIE_SECURE", "true").lower() in {"1", "true", "yes", "on"},
            samesite="strict",
            path="/admin/backups/download",
            max_age=600,
        )
        return result
    except AdminBackupError as error:
        raise HTTPException(status_code=503, detail=str(error)) from None
    except Exception:
        raise HTTPException(
            status_code=500,
            detail="The encrypted backup could not be prepared. No download is available.",
        ) from None
    finally:
        gate.release_backup_lock(lease)


async def _stream_backup_archive(archive_path: Path, directory: Path):
    try:
        with archive_path.open("rb") as stream:
            while True:
                chunk = await run_in_threadpool(stream.read, 1024 * 1024)
                if not chunk:
                    break
                yield chunk
    finally:
        await run_in_threadpool(cleanup_admin_backup_download, directory)


@router.get("/backups/download")
async def download_backup(
    request: Request,
    admin_session: str | None = Cookie(default=None),
    admin_backup_download: str | None = Cookie(default=None),
) -> Response:
    # This GET is intentionally cookie-authenticated but does not require a
    # CSRF header: it is read-only, and the high-entropy token is one-time.
    _require_download_origin(request)
    if not validate_admin_cookie_session(admin_session):
        response = JSONResponse({"detail": "Admin authentication required."}, status_code=401)
        response.delete_cookie("admin_backup_download", path="/admin/backups/download")
        return response
    claimed = claim_admin_backup_download(admin_backup_download)
    if claimed is None:
        response = JSONResponse(
            {"detail": "This backup download has expired or has already been used. Generate a new backup."},
            status_code=404,
        )
        response.delete_cookie("admin_backup_download", path="/admin/backups/download")
        return response
    archive_path, directory = claimed
    try:
        size = archive_path.stat().st_size
    except OSError:
        cleanup_admin_backup_download(directory)
        response = JSONResponse({"detail": "The backup archive is no longer available."}, status_code=500)
        response.delete_cookie("admin_backup_download", path="/admin/backups/download")
        return response
    response = StreamingResponse(
        _stream_backup_archive(archive_path, directory),
        media_type="application/zip",
        background=BackgroundTask(cleanup_admin_backup_download, directory),
        headers={
            "Content-Disposition": 'attachment; filename="enterprise-knowledge-agent-demo-backup.zip"',
            "Content-Length": str(size),
            "Cache-Control": "no-store, private",
            "Pragma": "no-cache",
            "X-Content-Type-Options": "nosniff",
        },
    )
    response.delete_cookie("admin_backup_download", path="/admin/backups/download")
    return response
