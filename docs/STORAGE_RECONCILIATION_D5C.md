# D5c Storage Reconciliation

The reconciliation command compares document metadata in the configured database with object keys/content in the configured object storage. It is intentionally read-only.

## Safety

- The command never deletes or uploads objects and never changes database rows or the migration manifest.
- Orphan objects are reported for operator review; they are not automatically removed.
- Orphan detection is suppressed when object listing fails, because an incomplete listing cannot prove that an object is orphaned.
- Object contents are read to calculate SHA-256. The current upload limit bounds individual document sizes; run this as an operator task and account for R2 read/API costs.
- Provider exceptions are reduced to safe error categories. Do not put database URLs, R2 credentials or tokens in report files.
- A manifest is optional. When supplied, each database document is checked for a manifest entry and a `verified` status; its recorded SHA-256 is compared with the downloaded object.
- The R2 ETag is not treated as SHA-256.

## Run

From the backend directory, with the target database and R2 environment variables configured securely:

```bash
python -m app.storage.storage_reconciliation --manifest /secure/path/migration-manifest.json
```

For a local SQLite database:

```bash
python -m app.storage.storage_reconciliation \
  --database-path ./data/knowledge.db \
  --manifest /secure/path/migration-manifest.json
```

Optional arguments:

- `--prefix`: restrict the object listing to a configured key prefix.
- `--json-report`: JSON report destination (default `storage-reconciliation.json`).
- `--markdown-report`: Markdown report destination (default `storage-reconciliation.md`).

The command prints a compact summary and writes detailed JSON and Markdown reports. A report with `complete=false` is inconclusive and must not be treated as a clean reconciliation.

## Statuses

- `matched`: database object exists, size matches (when metadata is available), and optional manifest checksum/status checks pass.
- `missing_object`: database document has no corresponding object.
- `orphan_object`: object key has no database document. Requires manual review.
- `size_mismatch`: object size differs from database metadata.
- `checksum_mismatch`: manifest SHA-256 differs from downloaded object content.
- `manifest_missing`: supplied manifest has no entry for the database document.
- `manifest_unverified`: supplied manifest entry is not marked `verified`.
- `verification_error`: object could not be read or verified.
- `multiple_issues`: more than one issue applies; inspect the `issues` array.

## Limitations

The manifest is a local operator-managed file, not a database table. It is not possible to prove that it is the only or latest manifest unless the operator supplies the correct file. The report is a point-in-time observation; pause writes/deletes during a production cutover reconciliation. This tool does not perform repair or cleanup.
