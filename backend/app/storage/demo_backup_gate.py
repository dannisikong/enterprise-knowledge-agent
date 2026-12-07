from __future__ import annotations

import asyncio
import errno
import json
import os
import time
from pathlib import Path
from typing import Any

from starlette.responses import JSONResponse

try:
    import fcntl
except ImportError:  # pragma: no cover - exercised on Windows
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover - exercised on POSIX
    msvcrt = None


class DemoBackupGate:
    """Cross-process request gate backed by local file locks on the Demo data volume.

    Every ordinary HTTP request holds a shared lock for its full ASGI lifetime,
    including streaming responses. A backup first publishes a maintenance
    marker (so new requests fail fast), then waits for an exclusive lock. This
    drains in-flight requests before the SQLite and object snapshots begin.
    """

    def __init__(self, app, data_dir: str | Path | None = None, *, acquire_timeout: float = 30.0):
        self.app = app
        self._configured_data_dir = Path(data_dir) if data_dir is not None else None
        self.acquire_timeout = acquire_timeout

    @property
    def data_dir(self) -> Path:
        return self._configured_data_dir or Path(
            os.getenv("DATA_DIR", str(Path(__file__).resolve().parents[2] / "data"))
        )

    @property
    def lock_path(self) -> Path:
        return self.data_dir / ".demo-backup.lock"

    @property
    def marker_path(self) -> Path:
        return self.data_dir / ".demo-backup-maintenance.json"

    def _clear_dead_marker(self) -> bool:
        if not self.marker_path.exists():
            return True
        try:
            marker = json.loads(self.marker_path.read_text(encoding="utf-8"))
            if not isinstance(marker, dict):
                return False
            pid = marker.get("pid")
            if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
                return False
            try:
                os.kill(pid, 0)
                return False
            except ProcessLookupError:
                self.marker_path.unlink(missing_ok=True)
                return True
            except PermissionError:
                return False
        except (OSError, ValueError, TypeError):
            # An unreadable marker is a fail-closed condition.
            return False

    def _open_lock(self) -> int:
        if not self.data_dir.is_dir():
            raise OSError("Demo data directory is unavailable.")
        descriptor = os.open(self.lock_path, os.O_CREAT | os.O_RDWR, 0o600)
        if fcntl is None and msvcrt is not None and os.fstat(descriptor).st_size == 0:
            os.write(descriptor, b"0")
        if fcntl is None and msvcrt is None:
            os.close(descriptor)
            raise OSError("No supported cross-process file locking implementation is available.")
        return descriptor

    @staticmethod
    def _lock(descriptor: int, *, shared: bool = False) -> None:
        if fcntl is not None:
            operation = fcntl.LOCK_SH if shared else fcntl.LOCK_EX
            fcntl.flock(descriptor, operation | fcntl.LOCK_NB)
            return
        if msvcrt is None:
            raise OSError("No supported cross-process file locking implementation is available.")
        os.lseek(descriptor, 0, os.SEEK_SET)
        try:
            msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
        except OSError as error:
            if error.errno in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
                raise BlockingIOError from error
            raise

    @staticmethod
    def _unlock(descriptor: int) -> None:
        if fcntl is not None:
            fcntl.flock(descriptor, fcntl.LOCK_UN)
            return
        if msvcrt is not None:
            os.lseek(descriptor, 0, os.SEEK_SET)
            msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)

    def try_shared_lock(self) -> int | None:
        if not self._clear_dead_marker():
            return None
        descriptor = self._open_lock()
        try:
            self._lock(descriptor, shared=True)
        except BlockingIOError:
            os.close(descriptor)
            return None
        except Exception:
            os.close(descriptor)
            raise
        return descriptor

    async def acquire_backup_lock(self) -> tuple[int, Path] | None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        if not self._clear_dead_marker():
            return None
        try:
            marker_fd = os.open(
                self.marker_path,
                os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                0o600,
            )
        except FileExistsError:
            return None
        try:
            payload = json.dumps({"pid": os.getpid(), "created_at": time.time()}).encode()
            os.write(marker_fd, payload)
            os.fsync(marker_fd)
        finally:
            os.close(marker_fd)

        try:
            descriptor = self._open_lock()
        except Exception:
            self.marker_path.unlink(missing_ok=True)
            raise
        deadline = time.monotonic() + self.acquire_timeout
        try:
            while True:
                try:
                    self._lock(descriptor)
                    return descriptor, self.marker_path
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("Timed out waiting for in-flight requests to finish.")
                    await asyncio.sleep(0.05)
        except BaseException:
            os.close(descriptor)
            self.marker_path.unlink(missing_ok=True)
            raise

    @staticmethod
    def release_backup_lock(lease: tuple[int, Path]) -> None:
        descriptor, marker_path = lease
        try:
            DemoBackupGate._unlock(descriptor)
        finally:
            os.close(descriptor)
            marker_path.unlink(missing_ok=True)

    async def __call__(self, scope: dict[str, Any], receive, send) -> None:
        if os.getenv("APP_ENV", "").strip().lower() != "demo":
            await self.app(scope, receive, send)
            return
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        method = scope.get("method", "GET").upper()
        # The authenticated backup-creation endpoint obtains the exclusive
        # lock itself; all other requests participate in the shared gate.
        if path == "/admin/backups" and method == "POST":
            await self.app(scope, receive, send)
            return

        try:
            descriptor = self.try_shared_lock()
        except OSError:
            descriptor = None
        if descriptor is None:
            response = JSONResponse(
                {"detail": "The Demo service is temporarily unavailable while a backup is being prepared. Please retry shortly."},
                status_code=503,
                headers={"Retry-After": "3", "Cache-Control": "no-store"},
            )
            await response(scope, receive, send)
            return

        try:
            await self.app(scope, receive, send)
        finally:
            try:
                self._unlock(descriptor)
            finally:
                os.close(descriptor)

