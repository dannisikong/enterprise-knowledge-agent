from __future__ import annotations

import argparse
import base64
import hashlib
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from sqlalchemy import Engine, MetaData, Table, create_engine, func, inspect, select
from sqlalchemy.engine import make_url
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

TABLE_ORDER = (
    "sessions",
    "documents",
    "document_chunks",
    "conversations",
    "messages",
    "conversation_memory",
    "request_traces",
    "trace_feedback",
    "admin_sessions",
    "admin_audit_logs",
)
BUNDLE_FORMAT_VERSION = 1


def _json_value(value: Any) -> Any:
    if isinstance(value, bytes):
        return {"__bytes_base64__": base64.b64encode(value).decode("ascii")}
    return value


def _from_json_value(value: Any) -> Any:
    if isinstance(value, dict) and set(value) == {"__bytes_base64__"}:
        return base64.b64decode(value["__bytes_base64__"])
    return value


def _canonical_row(row: dict[str, Any], columns: Iterable[str]) -> bytes:
    payload = {name: _json_value(row.get(name)) for name in columns}
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _rows_digest(rows: Iterable[dict[str, Any]], columns: list[str]) -> str:
    # Order-independent streaming digest: bounded memory even for large corpora.
    total = 0
    xor = 0
    count = 0
    for row in rows:
        value = int.from_bytes(hashlib.sha256(_canonical_row(row, columns)).digest(), "big")
        total = (total + value) % (1 << 256)
        xor ^= value
        count += 1
    payload = f"{count}:{total:064x}:{xor:064x}".encode("ascii")
    return hashlib.sha256(payload).hexdigest()


def export_sqlite_database(source: str | Path, output_dir: str | Path) -> dict[str, Any]:
    source_path = Path(source).expanduser().resolve()
    output = Path(output_dir).expanduser().resolve()
    if not source_path.is_file():
        raise FileNotFoundError(f"SQLite source database does not exist: {source_path}")
    output.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(f"file:{source_path.as_posix()}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise RuntimeError(f"SQLite integrity check failed: {integrity}")
        available = {
            row["name"]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        table_manifest: dict[str, Any] = {}
        for table_name in TABLE_ORDER:
            if table_name not in available:
                table_manifest[table_name] = {"row_count": 0, "file": None, "sha256": None, "columns": []}
                continue
            columns = [row["name"] for row in connection.execute(f'PRAGMA table_info("{table_name}")')]
            rows = connection.execute(f'SELECT * FROM "{table_name}" ORDER BY rowid')
            filename = f"{table_name}.jsonl"
            target = output / filename
            count = 0
            digest = hashlib.sha256()
            with target.open("w", encoding="utf-8", newline="\n") as stream:
                for raw in rows:
                    record = {key: _json_value(raw[key]) for key in raw.keys()}
                    line = json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
                    stream.write(line)
                    digest.update(line.encode("utf-8"))
                    count += 1
            table_manifest[table_name] = {
                "row_count": count,
                "file": filename,
                "sha256": digest.hexdigest(),
                "columns": columns,
                "content_digest": _rows_digest(
                    ({key: _from_json_value(value) for key, value in item.items()} for item in _read_jsonl(target)),
                    columns,
                ),
            }
        manifest = {
            "format_version": BUNDLE_FORMAT_VERSION,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "source_engine": "sqlite",
            "tables": table_manifest,
        }
        manifest_path = output / "manifest.json"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return manifest
    finally:
        connection.close()


def _read_jsonl(path: Path):
    with path.open("r", encoding="utf-8") as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def _load_and_verify_bundle(bundle_dir: Path) -> dict[str, Any]:
    manifest_path = bundle_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError("Migration bundle is missing manifest.json.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("format_version") != BUNDLE_FORMAT_VERSION:
        raise ValueError("Unsupported migration bundle format version.")
    if manifest.get("source_engine") != "sqlite":
        raise ValueError("Only SQLite export bundles are supported.")
    for table_name in TABLE_ORDER:
        item = manifest.get("tables", {}).get(table_name)
        if not item:
            raise ValueError(f"Migration manifest is missing table metadata: {table_name}")
        filename = item.get("file")
        if not filename:
            if item.get("row_count", 0) != 0:
                raise ValueError(f"Migration manifest has rows but no file for {table_name}.")
            continue
        path = (bundle_dir / filename).resolve()
        if path.parent != bundle_dir.resolve():
            raise ValueError("Migration bundle contains an invalid file path.")
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if digest != item.get("sha256"):
            raise ValueError(f"Checksum mismatch for {table_name}.jsonl.")
        rows = _read_jsonl(path)
        count = 0
        for _ in rows:
            count += 1
        if count != item.get("row_count"):
            raise ValueError(f"Row count mismatch in export bundle for {table_name}.")
        expected_content_digest = item.get("content_digest")
        if expected_content_digest:
            actual_content_digest = _rows_digest(
                ({key: _from_json_value(value) for key, value in row.items()} for row in _read_jsonl(path)),
                list(item.get("columns") or []),
            )
            if actual_content_digest != expected_content_digest:
                raise ValueError(f"Content digest mismatch for {table_name}.jsonl.")
    return manifest


def _table_for(engine: Engine, table_name: str) -> Table:
    inspector = inspect(engine)
    if not inspector.has_table(table_name):
        raise RuntimeError(
            f"Target table '{table_name}' does not exist. Run 'alembic upgrade head' first."
        )
    reflected = MetaData()
    return Table(table_name, reflected, autoload_with=engine)


def _existing_rows(connection, table: Table, columns: list[str]):
    primary_keys = [column.name for column in table.primary_key.columns]
    statement = select(*(table.c[name] for name in columns))
    if primary_keys:
        statement = statement.order_by(*(table.c[name] for name in primary_keys if name in columns))
    for row in connection.execute(statement).mappings():
        yield dict(row)


def _normalize_target_url(target_url: str) -> str:
    parsed = make_url(target_url.strip())
    if parsed.drivername == "postgres":
        return target_url.replace("postgres://", "postgresql+psycopg://", 1)
    if parsed.drivername == "postgresql":
        return target_url.replace("postgresql://", "postgresql+psycopg://", 1)
    return target_url


def import_bundle(bundle_dir: str | Path, target_url: str, *, batch_size: int = 500) -> dict[str, Any]:
    bundle = Path(bundle_dir).expanduser().resolve()
    manifest = _load_and_verify_bundle(bundle)
    if not target_url.strip():
        raise ValueError("An explicit target database URL is required.")
    engine = create_engine(_normalize_target_url(target_url), pool_pre_ping=True)
    report: dict[str, Any] = {"target_dialect": engine.dialect.name, "tables": {}}
    try:
        target_tables = {name: _table_for(engine, name) for name in TABLE_ORDER}
        with engine.begin() as connection:
            for table_name in TABLE_ORDER:
                source_info = manifest["tables"][table_name]
                source_count = int(source_info["row_count"])
                source_columns = list(source_info.get("columns") or [])
                table = target_tables[table_name]
                target_columns = [column.name for column in table.columns]
                common_columns = [name for name in source_columns if name in target_columns]
                if engine.dialect.name == "postgresql" and table_name == "messages":
                    # SQLite's implicit rowid is not a portable identity value.
                    # Let PostgreSQL generate its sequence_id in original export order.
                    common_columns = [name for name in common_columns if name != "sequence_id"]
                if not common_columns:
                    if source_count:
                        raise RuntimeError(f"No compatible columns found for {table_name}.")
                    target_count = connection.execute(
                        select(func.count()).select_from(table)
                    ).scalar_one()
                    if target_count:
                        raise RuntimeError(f"Target table {table_name} is not empty but the source bundle has no such table.")
                    report["tables"][table_name] = {
                        "source_rows": 0,
                        "target_rows": 0,
                        "verified": True,
                    }
                    continue

                path = bundle / source_info["file"] if source_info.get("file") else None
                if path is not None:
                    dialect = connection.dialect.name
                    insert_factory = pg_insert if dialect == "postgresql" else sqlite_insert if dialect == "sqlite" else None
                    if insert_factory is None:
                        raise ValueError(f"Unsupported target database dialect: {dialect}")
                    statement = insert_factory(table).on_conflict_do_nothing()
                    batch: list[dict[str, Any]] = []
                    for raw in _read_jsonl(path):
                        row = {key: _from_json_value(value) for key, value in raw.items() if key in common_columns}
                        batch.append(row)
                        if len(batch) >= batch_size:
                            connection.execute(statement, batch)
                            batch.clear()
                    if batch:
                        connection.execute(statement, batch)

                target_count = connection.execute(
                    select(func.count()).select_from(table)
                ).scalar_one()
                if target_count != source_count:
                    raise RuntimeError(
                        f"Target row count mismatch for {table_name}: expected {source_count}, found {target_count}. "
                        "The transaction has been rolled back."
                    )
                source_path = bundle / source_info["file"] if source_info.get("file") else None
                source_rows = (
                    ({key: _from_json_value(value) for key, value in raw.items()} for raw in _read_jsonl(source_path))
                    if source_path else iter(())
                )
                expected_digest = _rows_digest(source_rows, common_columns)
                actual_digest = _rows_digest(_existing_rows(connection, table, common_columns), common_columns)
                if expected_digest != actual_digest:
                    raise RuntimeError(
                        f"Target content verification failed for {table_name}. "
                        "The transaction has been rolled back."
                    )
                report["tables"][table_name] = {
                    "source_rows": source_count,
                    "target_rows": target_count,
                    "verified": True,
                }

            if connection.dialect.name == "postgresql":
                for table_name, column_name in (("admin_audit_logs", "id"), ("messages", "sequence_id")):
                    connection.execute(
                        sa_text(
                            f"SELECT setval(pg_get_serial_sequence('{table_name}', '{column_name}'), "
                            f"COALESCE((SELECT MAX({column_name}) FROM {table_name}), 1), "
                            f"(SELECT MAX({column_name}) IS NOT NULL FROM {table_name}))"
                        )
                    )
        report["verified"] = True
        return report
    finally:
        engine.dispose()


def sa_text(statement: str):
    from sqlalchemy import text
    return text(statement)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export SQLite data and import it into a migrated target database.")
    commands = parser.add_subparsers(dest="command", required=True)
    export_parser = commands.add_parser("export", help="Create a checksummed SQLite migration bundle.")
    export_parser.add_argument("--source", required=True, help="Path to the source SQLite database.")
    export_parser.add_argument("--output", required=True, help="Directory for the migration bundle.")
    import_parser = commands.add_parser("import", help="Import and verify a migration bundle.")
    import_parser.add_argument("--bundle", required=True, help="Directory containing manifest.json.")
    import_parser.add_argument("--target-url", required=True, help="Explicit SQLAlchemy database URL.")
    import_parser.add_argument("--batch-size", type=int, default=500)
    args = parser.parse_args(argv)
    try:
        if args.command == "export":
            result = export_sqlite_database(args.source, args.output)
        else:
            result = import_bundle(args.bundle, args.target_url, batch_size=max(1, min(args.batch_size, 5000)))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except Exception as error:
        print(f"Migration failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
