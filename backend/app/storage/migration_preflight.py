from __future__ import annotations

import argparse
import hashlib
import json
import logging
import sqlite3
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import inspect
from typing import Any

from app.storage.database import (
    connect_database_compat,
    connect_sqlite,
    default_database_path,
    get_table_columns,
    is_postgresql_configured,
)
from app.storage.r2_file_migration import _document_key, _safe_source_path
from app.storage.sqlite_migration import TABLE_ORDER

logger = logging.getLogger(__name__)


def _sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def _run_readonly_query(connection, sql: str):
    """Run an inventory query without poisoning the caller's transaction on failure."""
    if getattr(connection, "dialect_name", None) == "postgresql":
        with connection._connection.begin_nested():
            return connection.execute(sql).fetchone()

    connection.execute("SAVEPOINT migration_preflight_read")
    try:
        row = connection.execute(sql).fetchone()
        connection.execute("RELEASE SAVEPOINT migration_preflight_read")
        return row
    except Exception:
        connection.execute("ROLLBACK TO SAVEPOINT migration_preflight_read")
        connection.execute("RELEASE SAVEPOINT migration_preflight_read")
        raise


def _table_inventory(connection) -> tuple[dict[str, int], list[dict[str, str]]]:
    counts: dict[str, int] = {}
    missing: list[dict[str, str]] = []
    if getattr(connection, "dialect_name", None) == "postgresql":
        inspector = inspect(connection._connection)
        existing_tables = {table for table in TABLE_ORDER if inspector.has_table(table)}
    else:
        existing_tables = {
            str(row["name"])
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
        }

    for table in TABLE_ORDER:
        if table not in existing_tables:
            counts[table] = 0
            missing.append({"table": table, "issue": "table_missing"})
            continue
        try:
            row = _run_readonly_query(connection, f'SELECT COUNT(*) AS row_count FROM "{table}"')
            counts[table] = int(row["row_count"])
        except Exception:
            counts[table] = 0
            missing.append({"table": table, "issue": "table_unreadable"})
    return counts, missing


def inspect_migration_source(
    connection,
    source_dir: str | Path,
    *,
    sqlite_database_path: str | Path | None = None,
) -> dict[str, Any]:
    """Read-only inventory of relational data and local document source files."""
    generated_at = datetime.now(timezone.utc).isoformat()
    blockers: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    report: dict[str, Any] = {
        "format_version": 1,
        "generated_at": generated_at,
        "source_engine": "postgresql" if is_postgresql_configured() and sqlite_database_path is None else "sqlite",
        "complete": True,
        "ready_for_migration": False,
        "database": {"table_counts": {}, "missing_or_unreadable_tables": [], "integrity_check": "not_run"},
        "documents": {
            "total": 0,
            "status_counts": {},
            "embedding_status_counts": {},
            "chunk_count": 0,
            "orphan_chunk_count": 0,
            "chunks_without_embeddings": 0,
            "documents_without_chunks": 0,
            "files_verified": 0,
            "files_missing": 0,
            "files_size_mismatch": 0,
            "files_unreadable": 0,
            "duplicate_object_keys": [],
            "items": [],
        },
        "blockers": blockers,
        "warnings": warnings,
    }

    try:
        connection.execute("SELECT 1").fetchone()
    except Exception as error:
        report["complete"] = False
        blockers.append({"code": "database_unavailable", "message": f"Database connectivity check failed ({type(error).__name__})."})
        return report

    if sqlite_database_path is not None or report["source_engine"] == "sqlite":
        db_path = Path(sqlite_database_path).expanduser().resolve() if sqlite_database_path else default_database_path().resolve()
        try:
            check = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
            try:
                integrity = check.execute("PRAGMA integrity_check").fetchone()[0]
            finally:
                check.close()
            report["database"]["integrity_check"] = integrity
            if integrity != "ok":
                blockers.append({"code": "sqlite_integrity_failed", "message": "SQLite integrity_check did not return ok."})
        except Exception as error:
            report["complete"] = False
            blockers.append({"code": "sqlite_integrity_unavailable", "message": f"SQLite integrity check failed ({type(error).__name__})."})

    table_counts, missing_tables = _table_inventory(connection)
    report["database"]["table_counts"] = table_counts
    report["database"]["missing_or_unreadable_tables"] = missing_tables
    if any(
        item["issue"] == "table_unreadable"
        or item["table"] in {"documents", "document_chunks"}
        for item in missing_tables
    ):
        # Required tables must be present; unreadable tables make any inventory incomplete.
        # Missing optional tables remain review warnings for older/partial schemas.
        report["complete"] = False
    for item in missing_tables:
        if item["table"] in {"documents", "document_chunks"}:
            blockers.append({"code": "required_table_unavailable", "message": f"Required table {item['table']} is missing or unreadable."})
        else:
            warnings.append({"code": "optional_table_unavailable", "message": f"Table {item['table']} is missing or unreadable."})

    if any(item["table"] == "documents" for item in missing_tables):
        report["complete"] = False
        return report

    document_columns = get_table_columns(connection, "documents")
    selected = ["id", "filename", "size"]
    for optional in ("status", "embedding_status"):
        if optional in document_columns:
            selected.append(optional)
    rows = connection.execute(f'SELECT {", ".join(selected)} FROM documents ORDER BY id').fetchall()

    chunk_stats: dict[str, tuple[int, int]] = {}
    if not any(item["table"] == "document_chunks" for item in missing_tables):
        chunk_rows = connection.execute(
            "SELECT document_id, COUNT(*) AS chunk_count, "
            "SUM(CASE WHEN embedding IS NOT NULL AND embedding != '' THEN 1 ELSE 0 END) AS embedded_count "
            "FROM document_chunks GROUP BY document_id"
        ).fetchall()
        chunk_stats = {
            str(row["document_id"]): (int(row["chunk_count"]), int(row["embedded_count"] or 0))
            for row in chunk_rows
        }
        try:
            orphan_row = _run_readonly_query(
                connection,
                "SELECT COUNT(*) AS orphan_count FROM document_chunks c "
                "LEFT JOIN documents d ON d.id = c.document_id WHERE d.id IS NULL",
            )
            orphan_count = int(orphan_row["orphan_count"])
            report["documents"]["orphan_chunk_count"] = orphan_count
            if orphan_count:
                blockers.append({
                    "code": "orphan_chunks_detected",
                    "message": f"{orphan_count} chunk records reference documents that do not exist.",
                })
        except Exception as error:
            report["complete"] = False
            blockers.append({
                "code": "orphan_chunk_check_failed",
                "message": f"Orphan chunk check could not be completed ({type(error).__name__}).",
            })

    source_root = Path(source_dir).expanduser().resolve()
    if not source_root.is_dir():
        blockers.append({"code": "source_directory_missing", "message": "Configured local upload directory does not exist."})

    status_counts: Counter[str] = Counter()
    embedding_counts: Counter[str] = Counter()
    key_counts: Counter[str] = Counter()
    docs_report = report["documents"]
    docs_report["total"] = len(rows)
    for row in rows:
        document_id = str(row["id"])
        filename = str(row["filename"] or "")
        object_key = _document_key(document_id, filename)
        key_counts[object_key] += 1
        status_counts[str(row["status"]) if "status" in row.keys() else "unknown"] += 1
        embedding_status = str(row["embedding_status"]) if "embedding_status" in row.keys() and row["embedding_status"] else "unknown"
        embedding_counts[embedding_status] += 1
        chunk_count, embedded_count = chunk_stats.get(document_id, (0, 0))
        docs_report["chunk_count"] += chunk_count
        docs_report["chunks_without_embeddings"] += chunk_count - embedded_count
        if chunk_count == 0:
            docs_report["documents_without_chunks"] += 1

        item: dict[str, Any] = {
            "document_id": document_id,
            "filename": filename,
            "object_key": object_key,
            "metadata_size": int(row["size"]) if row["size"] is not None else None,
            "chunk_count": chunk_count,
            "embedded_chunk_count": embedded_count,
            "file_status": "not_checked",
            "source_size": None,
            "source_sha256": None,
        }
        if source_root.is_dir():
            try:
                path = _safe_source_path(source_root, object_key)
                if not path.is_file():
                    item["file_status"] = "missing"
                    docs_report["files_missing"] += 1
                    blockers.append({"code": "source_file_missing", "message": f"Source file missing for document {document_id}."})
                else:
                    item["source_size"] = path.stat().st_size
                    if item["metadata_size"] is not None and item["source_size"] != item["metadata_size"]:
                        item["file_status"] = "size_mismatch"
                        docs_report["files_size_mismatch"] += 1
                        blockers.append({"code": "source_file_size_mismatch", "message": f"Source file size differs from metadata for document {document_id}."})
                    else:
                        item["source_sha256"] = _sha256_file(path)
                        item["file_status"] = "verified"
                        docs_report["files_verified"] += 1
            except Exception as error:
                item["file_status"] = "unreadable"
                docs_report["files_unreadable"] += 1
                blockers.append({"code": "source_file_unreadable", "message": f"Source file could not be inspected for document {document_id} ({type(error).__name__})."})
        docs_report["items"].append(item)

    docs_report["status_counts"] = dict(sorted(status_counts.items()))
    docs_report["embedding_status_counts"] = dict(sorted(embedding_counts.items()))
    docs_report["duplicate_object_keys"] = sorted(key for key, count in key_counts.items() if count > 1)
    if docs_report["duplicate_object_keys"]:
        blockers.append({"code": "duplicate_object_keys", "message": "Multiple document records resolve to the same object key."})
    if docs_report["documents_without_chunks"]:
        warnings.append({"code": "documents_without_chunks", "message": "Some documents have no chunks; review their parsing/indexing state before cutover."})
    if docs_report["chunks_without_embeddings"]:
        warnings.append({"code": "chunks_without_embeddings", "message": "Some chunks have no embedding; keyword retrieval may still work, but vector retrieval coverage is incomplete."})
    if not report["complete"]:
        blockers.append({"code": "inventory_incomplete", "message": "One or more inventory checks could not be completed."})
    report["ready_for_migration"] = report["complete"] and not blockers
    return report


def render_markdown_report(report: dict[str, Any]) -> str:
    docs = report.get("documents", {})
    lines = [
        "# Production migration preflight report",
        "",
        f"- Generated at: {report.get('generated_at', 'unknown')}",
        f"- Source engine: {report.get('source_engine', 'unknown')}",
        f"- Inventory complete: {report.get('complete', False)}",
        f"- Ready for migration: {report.get('ready_for_migration', False)}",
        "",
        "## Database table counts",
        "",
        "| Table | Rows |",
        "|---|---:|",
    ]
    for table, count in report.get("database", {}).get("table_counts", {}).items():
        lines.append(f"| {table} | {count} |")
    lines.extend([
        "",
        "## Document and file inventory",
        "",
        f"- Documents: {docs.get('total', 0)}",
        f"- Chunks: {docs.get('chunk_count', 0)}",
        f"- Orphan chunks: {docs.get('orphan_chunk_count', 0)}",
        f"- Files verified: {docs.get('files_verified', 0)}",
        f"- Files missing: {docs.get('files_missing', 0)}",
        f"- Files with size mismatch: {docs.get('files_size_mismatch', 0)}",
        f"- Files unreadable: {docs.get('files_unreadable', 0)}",
        f"- Chunks without embeddings: {docs.get('chunks_without_embeddings', 0)}",
        "",
        "## Blockers",
        "",
    ])
    lines.extend(f"- **{item['code']}**: {item['message']}" for item in report.get("blockers", []))
    if not report.get("blockers"):
        lines.append("None.")
    lines.extend(["", "## Warnings", ""])
    lines.extend(f"- **{item['code']}**: {item['message']}" for item in report.get("warnings", []))
    if not report.get("warnings"):
        lines.append("None.")
    lines.extend(["", "## Per-document file checks", "", "| Document ID | Object key | File status | Size | SHA-256 |", "|---|---|---|---:|---|"])
    for item in docs.get("items", []):
        lines.append(
            f"| {item['document_id']} | {item['object_key']} | {item['file_status']} | "
            f"{item['source_size'] if item['source_size'] is not None else ''} | {item['source_sha256'] or ''} |"
        )
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Read-only preflight inventory before storage migration.")
    parser.add_argument("--source-dir", required=True, help="Local directory containing original uploaded files.")
    parser.add_argument("--database-path", help="SQLite database path; omitted when using DATABASE_URL.")
    parser.add_argument("--json-report", default="migration-preflight.json")
    parser.add_argument("--markdown-report", default="migration-preflight.md")
    args = parser.parse_args()

    if args.database_path:
        connection = connect_sqlite(args.database_path)
        try:
            report = inspect_migration_source(connection, args.source_dir, sqlite_database_path=args.database_path)
        finally:
            connection.close()
    else:
        with connect_database_compat() as connection:
            report = inspect_migration_source(connection, args.source_dir)

    Path(args.json_report).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    Path(args.markdown_report).write_text(render_markdown_report(report), encoding="utf-8")
    print(json.dumps({
        "complete": report["complete"],
        "ready_for_migration": report["ready_for_migration"],
        "table_count": len(report["database"]["table_counts"]),
        "document_count": report["documents"]["total"],
        "files_verified": report["documents"]["files_verified"],
        "blocker_count": len(report["blockers"]),
        "warning_count": len(report["warnings"]),
        "json_report": args.json_report,
        "markdown_report": args.markdown_report,
    }, ensure_ascii=False, indent=2))
    if not report["complete"] or report["blockers"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
