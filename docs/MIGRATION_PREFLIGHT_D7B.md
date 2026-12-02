# D7b: read-only production migration preflight

This preflight command inventories a source database and the local original-upload directory before any production migration. It is read-only: it does not export/import rows, upload files, alter schema, change manifests, or contact R2.

## Checks

- Database connectivity (SELECT 1).
- SQLite PRAGMA integrity_check when the source is SQLite.
- Row counts for the same application tables used by the D3 migration bundle.
- Required document/document-chunk table availability.
- Document counts grouped by processing and embedding status.
- Chunk counts, orphan chunks, chunks without embeddings, and documents without chunks. Orphan chunks block migration readiness.
- Original upload file existence, path containment, metadata size and streaming SHA-256.
- Duplicate resolved object keys.

Missing original files, size mismatches, unreadable files, missing required tables, and incomplete database checks are blockers. Documents without chunks and chunks without embeddings are warnings: they may be legitimate for keyword-only or pending-index states, but should be reviewed before cutover.

## Run

From the backend/ directory, against a local SQLite snapshot:

```bash
python -m app.storage.migration_preflight \\
  --database-path ./data/knowledge.db \\
  --source-dir ./data/uploads \\
  --json-report ./migration-preflight.json \\
  --markdown-report ./migration-preflight.md
```

For a PostgreSQL source, configure DATABASE_URL in a protected shell and omit --database-path:

```bash
export DATABASE_URL='postgresql+psycopg://...'
python -m app.storage.migration_preflight \\
  --source-dir ./data/uploads
```

Failed per-table inventory queries are isolated with savepoints so PostgreSQL transactions remain usable and later checks can continue. The command exits with status 2 when inventory is incomplete or blockers exist. Reports contain per-document IDs, object keys, sizes and SHA-256 values; store them in an access-controlled location and do not commit real production reports to Git.

## Interpretation

- complete=true means all requested inventory operations completed; it does not imply the source is migration-ready.
- ready_for_migration=true means the inventory completed with no blocking conditions. Warnings may remain and require operator review.
- A SHA-256 is calculated for each readable source file, but this phase does not compare it with a remote object; D5b/D5c handle destination migration and reconciliation.
- The table inventory is based on D3's TABLE_ORDER, so it can be compared with the D3 export/import bundle.

## Safety boundary

- The command only reads the configured database and source directory.
- It does not run SQLite export, PostgreSQL import, R2 upload/list/get, backup, deployment, or environment mutation.
- Use a consistent point-in-time database/files snapshot. Pause application writes before creating the snapshot; this tool does not provide a transactional snapshot across the database and filesystem.
- This PR uses local SQLite and temporary test fixtures in CI. It does not access Render, Neon, Cloudflare R2 or production data.
