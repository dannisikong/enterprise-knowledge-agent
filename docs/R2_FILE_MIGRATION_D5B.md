# D5b: migrate local document files to Cloudflare R2

This command copies original uploaded files from the legacy local upload directory to the configured private R2 bucket. It never deletes or modifies source files and does not change database rows, embeddings, or retrieval behavior.

## Prerequisites

- Run from the `backend/` directory.
- Use a consistent source database and source upload directory. Stop application writes while taking/migrating a production snapshot.
- Configure the destination R2 credentials in the shell environment (`R2_ACCOUNT_ID` or `R2_ENDPOINT_URL`, `R2_BUCKET_NAME`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, optional `R2_PREFIX`). The tool does not create buckets or tokens.
- Keep the R2 bucket private. Never commit credentials or put them in the manifest.

## Run

For a local SQLite source database:

```bash
python -m app.storage.r2_file_migration \
  --database-path ./data/knowledge.db \
  --source-dir ./data/uploads \
  --manifest ./migration-data/manifest.json
```

For a PostgreSQL source database, set `DATABASE_URL` in the protected shell environment and omit `--database-path`:

```bash
export DATABASE_URL='postgresql+psycopg://...'
python -m app.storage.r2_file_migration \
  --source-dir ./data/uploads \
  --manifest ./migration-data/manifest.json
```

The manifest is created on the first run and reused on subsequent runs. A file is skipped only when its prior manifest record is verified and a fresh R2 read still matches both source size and SHA-256. Otherwise it is uploaded again and read back for verification. The tool processes one file at a time; this matches the application's current 10 MiB upload limit and the bytes-based ObjectStorage interface.

## Report and recovery

The JSON report includes total, verified, skipped, failed, and safe failure categories. The manifest records source/target keys, size, SHA-256, status, and timestamps. Missing source files are recorded as failed without inventing a checksum. Provider exception details are not copied into the manifest or report.

If execution is interrupted, rerun the same command with the same manifest and source snapshot. Previously verified objects are rechecked and skipped; incomplete or corrupt objects are uploaded and verified again. The source directory is never deleted. Do not remove source files until D5c reconciliation, backup/recovery validation, and a separately approved cutover are complete.

## Scope and safety

- Copies files only; it does not delete local originals.
- Does not create R2 resources, alter Render variables, or deploy.
- Does not update document metadata or object keys; keys remain `{document_id}{lowercase_extension}`, matching the application storage convention.
- Does not re-embed, re-parse, or change chat/retrieval behavior.
- Run against a consistent database/files snapshot; concurrent uploads/deletes are outside this migration command's scope.
- D5c performs the subsequent database/object inventory reconciliation.
