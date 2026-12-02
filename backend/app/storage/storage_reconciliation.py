from __future__ import annotations

import argparse
import hashlib
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.storage.database import connect_database_compat, connect_sqlite
from app.storage.migration_manifest import MigrationManifest
from app.storage.object_storage import ObjectStorage, R2ObjectStorage
from app.storage.r2_file_migration import _document_key

logger = logging.getLogger(__name__)


def _sha256(content: bytes) -> str:
    digest = hashlib.sha256()
    view = memoryview(content)
    for offset in range(0, len(view), 1024 * 1024):
        digest.update(view[offset:offset + 1024 * 1024])
    return digest.hexdigest()


def _safe_error(error: Exception) -> str:
    if isinstance(error, FileNotFoundError):
        return "Object disappeared during verification."
    return f"Object verification failed ({type(error).__name__})."


def reconcile_storage(
    connection,
    storage: ObjectStorage,
    manifest: MigrationManifest | None = None,
    *,
    prefix: str = "",
) -> dict[str, Any]:
    """Compare document metadata, object keys/content and optional migration manifest.

    This operation is read-only: it never writes database rows, objects or manifest data.
    """
    rows = connection.execute(
        "SELECT id, filename, size FROM documents ORDER BY id"
    ).fetchall()
    documents = {
        str(row["id"]): {
            "document_id": str(row["id"]),
            "filename": str(row["filename"] or ""),
            "size": int(row["size"]) if row["size"] is not None else None,
            "object_key": _document_key(str(row["id"]), str(row["filename"] or "")),
        }
        for row in rows
    }

    if prefix:
        documents = {
            document_id: document
            for document_id, document in documents.items()
            if document["object_key"].startswith(prefix)
        }

    report: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "complete": True,
        "database_document_count": len(documents),
        "listed_object_count": 0,
        "matched_count": 0,
        "issue_count": 0,
        "items": [],
        "errors": [],
        "summary": {},
    }

    listing_succeeded = True
    try:
        object_keys = storage.list(prefix)
    except Exception as error:
        listing_succeeded = False
        report["complete"] = False
        report["errors"].append({"stage": "list_objects", "message": _safe_error(error)})
        object_keys = []

    report["listed_object_count"] = len(object_keys)
    keys = set(object_keys)
    expected_keys = {item["object_key"] for item in documents.values()}
    manifest_items = manifest.payload.get("objects", {}).get("items", {}) if manifest else {}

    for document_id, document in documents.items():
        key = document["object_key"]
        issues: list[str] = []
        item: dict[str, Any] = {
            "document_id": document_id,
            "object_key": key,
            "status": "matched",
            "issues": issues,
            "expected_size": document["size"],
            "actual_size": None,
            "expected_sha256": None,
            "actual_sha256": None,
        }
        if key not in keys:
            issues.append("missing_object")
        else:
            try:
                content = storage.get(key)
                item["actual_size"] = len(content)
                item["actual_sha256"] = _sha256(content)
                if document["size"] is not None and len(content) != document["size"]:
                    issues.append("size_mismatch")
            except Exception as error:
                report["complete"] = False
                issues.append("verification_error")
                item["error"] = _safe_error(error)

        manifest_item = manifest_items.get(document_id) if manifest else None
        if manifest is not None and manifest_item is None:
            issues.append("manifest_missing")
        elif manifest_item is not None:
            if manifest_item.get("status") != "verified":
                issues.append("manifest_unverified")
            expected_digest = manifest_item.get("sha256")
            item["expected_sha256"] = expected_digest
            actual_digest = item.get("actual_sha256")
            if expected_digest and actual_digest and expected_digest.lower() != actual_digest:
                issues.append("checksum_mismatch")

        if issues:
            item["status"] = issues[0] if len(issues) == 1 else "multiple_issues"
            report["issue_count"] += 1
        else:
            report["matched_count"] += 1
        report["items"].append(item)

    # Only infer orphan objects when the complete listing succeeded.
    if listing_succeeded:
        for key in sorted(keys - expected_keys):
            report["items"].append({
                "document_id": None,
                "object_key": key,
                "status": "orphan_object",
                "issues": ["orphan_object"],
                "expected_size": None,
                "actual_size": None,
                "expected_sha256": None,
                "actual_sha256": None,
            })
            report["issue_count"] += 1

    counts: dict[str, int] = {}
    for item in report["items"]:
        counts[item["status"]] = counts.get(item["status"], 0) + 1
    report["summary"] = dict(sorted(counts.items()))
    return report


def render_markdown_report(report: dict[str, Any]) -> str:
    lines = [
        "# Storage reconciliation report",
        "",
        f"- Generated at: {report.get('generated_at', 'unknown')}",
        f"- Complete: {report.get('complete', False)}",
        f"- Database documents: {report.get('database_document_count', 0)}",
        f"- Listed objects: {report.get('listed_object_count', 0)}",
        f"- Matched documents: {report.get('matched_count', 0)}",
        f"- Issues: {report.get('issue_count', 0)}",
        "",
        "## Summary",
        "",
        "| Status | Count |",
        "|---|---:|",
    ]
    for status, count in report.get("summary", {}).items():
        lines.append(f"| {status} | {count} |")
    lines.extend(["", "## Details", ""])
    if not report.get("items"):
        lines.append("No items were returned.")
    for item in report.get("items", []):
        lines.append(f"- **{item['status']}** — `{item.get('object_key', '')}`")
        if item.get("document_id") is not None:
            lines.append(f"  - Document ID: `{item['document_id']}`")
        if item.get("issues"):
            lines.append(f"  - Issues: {', '.join(item['issues'])}")
        if item.get("error"):
            lines.append(f"  - Error: {item['error']}")
    if report.get("errors"):
        lines.extend(["", "## Execution errors", ""])
        for error in report["errors"]:
            lines.append(f"- {error['stage']}: {error['message']}")
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Read-only reconciliation of document rows, object storage and migration manifest."
    )
    parser.add_argument("--manifest", help="Optional D5 migration manifest JSON path.")
    parser.add_argument("--database-path", help="SQLite database path; ignored for PostgreSQL.")
    parser.add_argument("--prefix", default="", help="Object key prefix to inspect.")
    parser.add_argument("--json-report", default="storage-reconciliation.json")
    parser.add_argument("--markdown-report", default="storage-reconciliation.md")
    args = parser.parse_args()

    manifest = MigrationManifest.load(args.manifest) if args.manifest else None
    storage = R2ObjectStorage.from_environment()
    if args.database_path:
        connection = connect_sqlite(args.database_path)
        try:
            report = reconcile_storage(connection, storage, manifest, prefix=args.prefix)
        finally:
            connection.close()
    else:
        with connect_database_compat() as connection:
            report = reconcile_storage(connection, storage, manifest, prefix=args.prefix)

    Path(args.json_report).write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    Path(args.markdown_report).write_text(render_markdown_report(report), encoding="utf-8")
    print(json.dumps({
        "complete": report["complete"],
        "database_document_count": report["database_document_count"],
        "listed_object_count": report["listed_object_count"],
        "matched_count": report["matched_count"],
        "issue_count": report["issue_count"],
        "json_report": args.json_report,
        "markdown_report": args.markdown_report,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
