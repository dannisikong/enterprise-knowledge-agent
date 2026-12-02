from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def build_drill_report(
    checks: list[dict[str, Any]],
    *,
    run_id: str = "local",
    commit_sha: str = "unknown",
    environment: str = "ci",
    started_at: str | None = None,
) -> dict[str, Any]:
    """Build a safe, machine-readable cutover drill summary from completed checks."""
    normalized = []
    for check in checks:
        status = str(check.get("status", "skipped")).lower()
        if status not in {"passed", "failed", "skipped"}:
            raise ValueError("Check status must be passed, failed, or skipped.")
        normalized.append({
            "name": str(check.get("name", "unnamed"))[:120],
            "status": status,
            "details": str(check.get("details", ""))[:500],
        })

    counts = {status: sum(item["status"] == status for item in normalized)
              for status in ("passed", "failed", "skipped")}
    blockers = [item["name"] for item in normalized if item["status"] == "failed"]
    overall = "failed" if blockers else ("passed" if normalized and counts["skipped"] == 0 else "incomplete")
    return {
        "format_version": 1,
        "run_id": str(run_id),
        "commit_sha": str(commit_sha),
        "environment": str(environment),
        "started_at": started_at or datetime.now(timezone.utc).isoformat(),
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "checks": normalized,
        **counts,
        "blockers": blockers,
        "overall_status": overall,
    }


def render_drill_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Storage cutover drill report",
        "",
        f"- Run ID: {report['run_id']}",
        f"- Commit: {report['commit_sha']}",
        f"- Environment: {report['environment']}",
        f"- Started: {report['started_at']}",
        f"- Completed: {report['completed_at']}",
        f"- Overall: **{report['overall_status']}**",
        f"- Passed / failed / skipped: {report['passed']} / {report['failed']} / {report['skipped']}",
        "",
        "## Checks",
        "",
        "| Check | Status | Details |",
        "|---|---|---|",
    ]
    for item in report["checks"]:
        details = item["details"].replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {item['name']} | {item['status']} | {details} |")
    lines.extend(["", "## Blockers", ""])
    lines.extend(f"- {name}" for name in report["blockers"])
    if not report["blockers"]:
        lines.append("- None")
    lines.extend([
        "",
        "> A CI drill validates code paths with test databases and fake object-storage clients. "
        "It is not evidence that production Neon/R2 resources, production data migration, "
        "or a live cutover have been verified.",
        "",
    ])
    return "\n".join(lines)


def write_drill_report(report: dict[str, Any], json_path: str | Path, markdown_path: str | Path) -> None:
    json_target = Path(json_path)
    markdown_target = Path(markdown_path)
    json_target.parent.mkdir(parents=True, exist_ok=True)
    markdown_target.parent.mkdir(parents=True, exist_ok=True)
    json_target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown_target.write_text(render_drill_markdown(report), encoding="utf-8")
