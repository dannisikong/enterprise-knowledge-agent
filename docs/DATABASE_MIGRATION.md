# Database schema migrations and SQLite data transfer

This guide describes the D3 database migration tooling. It does not authorize or perform a production cutover.

## Schema lifecycle

Run commands from the `backend/` directory.

- Local default: SQLite at `DATA_DIR/knowledge.db` (or the repository's default data path).
- PostgreSQL: set `DATABASE_URL` to a SQLAlchemy URL using the psycopg driver.
- Schema migrations are explicit operator actions; application startup does not automatically run Alembic.

```bash
python -m alembic current
python -m alembic upgrade head
python -m alembic history
```

The initial revision creates missing tables and indexes and adopts supported legacy SQLite/PostgreSQL schemas additively. It does not drop or rewrite existing business rows. The initial adoption revision is intentionally irreversible; rollback means restoring a verified database backup.

## SQLite export

Stop application writes before taking a migration export. Use a consistent copy of the SQLite database and keep the original file unchanged.

```bash
python -m app.storage.sqlite_migration export \
  --source ./data/knowledge.db \
  --output ./migration-bundle
```

The bundle contains one JSONL file per table plus `manifest.json`. The manifest records row counts and SHA-256 checksums. Export runs SQLite `integrity_check` before reading data.

## PostgreSQL import

Create the destination database separately, then set its URL and apply the schema revision before importing:

```bash
export DATABASE_URL='postgresql+psycopg://USER:PASSWORD@HOST/DBNAME'
python -m alembic upgrade head
python -m app.storage.sqlite_migration import \
  --bundle ./migration-bundle \
  --target-url "$DATABASE_URL"
```

Import is transactional. It uses conflict-safe inserts and then verifies per-table row counts and content digests. Re-running the same bundle against an already imported target is supported; an unexpected target row count or content mismatch aborts the transaction. PostgreSQL generates its own message sequence values rather than copying SQLite's implicit `rowid`.

Never paste a production connection string into chat or commit it to the repository. Prefer a secret manager or a protected shell environment.

## Current scope and limitations

- Included relational data: sessions, documents and chunks, conversations, messages and summaries, request traces and feedback, admin sessions, and admin audit logs.
- The SQLite database is not modified by export or import.
- Uploaded source files are not included in this database bundle. Their migration to Cloudflare R2 is a separate D4/D5 task and must be verified against object checksums.
- Embedding vectors are copied as their existing serialized values. This tooling does not re-embed documents or change the embedding model.
- Production migration, Neon resource creation, backup configuration, R2 migration, Render environment changes, and deployment require separate explicit approval.
