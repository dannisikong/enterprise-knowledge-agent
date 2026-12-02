from __future__ import annotations

import os
from pathlib import Path

from app.storage.cutover_drill_report import build_drill_report, write_drill_report


def _status(name: str) -> dict[str, str]:
    value = os.getenv(name, "skipped").strip().lower()
    if value not in {"passed", "failed", "skipped"}:
        value = "skipped"
    return {"status": value}


def main() -> None:
    report = build_drill_report(
        [
            {"name": "backend_test_suite", **_status("BACKEND_TESTS_OUTCOME"),
             "details": "Includes production configuration, /ready, and fake-R2 readiness tests."},
            {"name": "postgresql_16_integration_suite", **_status("POSTGRES_INTEGRATION_OUTCOME"),
             "details": "Runs against the ephemeral PostgreSQL 16 CI service."},
            {"name": "frontend_test_typecheck_build", **_status("FRONTEND_OUTCOME"),
             "details": "Frontend regression checks."},
        ],
        run_id=os.getenv("GITHUB_RUN_ID", "local"),
        commit_sha=os.getenv("GITHUB_SHA", "unknown"),
        environment="ci",
        started_at=os.getenv("GITHUB_RUN_STARTED_AT"),
    )
    output = Path(os.getenv("CUTOVER_DRILL_REPORT_DIR", "artifacts/cutover-drill"))
    write_drill_report(
        report,
        output / "storage-cutover-drill.json",
        output / "storage-cutover-drill.md",
    )
    print(f"Cutover drill report: {report['overall_status']}")
    if report["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
