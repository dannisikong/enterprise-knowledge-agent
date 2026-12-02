# Isolated Restore Drill (D6d)

## Scope

D6d restores the two encrypted components produced by D6b and D6c into explicitly isolated targets, then emits a machine-readable report. It does not provision databases/buckets, alter source data, run against production, or deploy the application.

Implementation: `backend/app/storage/restore_drill.py`.

## Restore flow

### PostgreSQL

1. Select the single encrypted database artifact recorded in the D6 Backup Manifest.
2. Download it from the configured backup destination and verify the ciphertext byte size and SHA-256 against the manifest.
3. Authenticate and decrypt the AES-256-GCM artifact into a private temporary directory (mode 0600). The decryption helper publishes plaintext only after GCM authentication succeeds.
4. Validate the restore target:
   - PostgreSQL only.
   - Database name must start with `eka_restore_`.
   - Host must be loopback (`localhost`, `127.0.0.1`, `::1`) unless explicitly listed in `RESTORE_ALLOWED_HOSTS` for a controlled test environment.
   - Target database must have no public application tables.
5. Run `pg_restore` with `--exit-on-error`, `--single-transaction`, `--no-owner`, and `--no-acl`. Credentials are passed through a temporary mode-0600 PGPASSFILE, never command arguments or logs.
6. Inspect the restored public schema and require at least one table before reporting success.

The tool does not create or drop databases. The operator/test harness must create a new, empty database with the required prefix before invoking restore. A failed restore can leave that isolated database incomplete; discard that test database and create another before retrying. Never point this tool at a production database.

### R2 objects

1. Select the object snapshot index recorded in the Backup Manifest.
2. Verify the encrypted index size and SHA-256, then authenticate/decrypt it.
3. Require an empty destination prefix in the supplied object store.
4. Validate every source key and backup artifact key; backup data must be under `objects/data/`.
5. Download and authenticate each encrypted object, then verify plaintext size and SHA-256 against the snapshot.
6. Write the object under `<destination_prefix>/<original_source_key>`. A per-object failure is recorded and processing continues; the component is `partial` unless every object verifies.

The index is a complete inventory for the source prefix at backup time. Objects deleted from the source before that snapshot are not resurrected from older historical artifacts. The restore destination is separate from the source and must be an empty isolated prefix.

## Report and RPO/RTO

`run_restore_drill` returns a JSON report containing:
- backup ID and overall status (`completed`, `partial`, or `failed`);
- database table names/count and object total/restored/failed counts;
- safe failure categories (no provider credentials, passwords, or raw exception messages);
- drill start/end timestamps and measured duration;
- backup age at restore start, a practical observed RPO indicator for that drill.

The measured duration is the observed restore execution time for the two components. It is not a guarantee of the 4-hour RTO target. Backup age is an observed snapshot-age indicator, not proof that every source write was captured. RPO 24h / RTO 4h remain objectives until repeated scheduled drills and operational measurements validate them.

## Local usage

Run from `backend` with an existing local backup directory and a newly created empty PostgreSQL test database:

```bash
RESTORE_DATABASE_URL='postgresql+psycopg://...@localhost:5432/eka_restore_drill' \
BACKUP_ENCRYPTION_KEY='(base64 32-byte key)' \
python -m app.storage.restore_drill \
  --manifest /secure/path/backup-manifest.json \
  --backup-directory /secure/path/offsite-backup \
  --objects-directory /secure/path/restore-objects \
  --objects-prefix restore-drill/run-001 \
  --report /secure/path/restore-report.json
```

The CLI uses local backup and object storage adapters for development/CI. The Python API accepts the existing `BackupArtifactStorage` and `ObjectStorage` protocols, so a separately authorized operational wrapper can supply provider adapters later. This PR does not configure or connect real R2/B2/Neon resources.

Required tools: `pg_restore` and the backend Python dependencies. The restore key must be the same externally managed 32-byte key used for the backup; never store it in the repository, manifest, or backup destination.

## Failure and safety behavior

- Wrong encryption key, malformed artifact, ciphertext checksum mismatch, or GCM authentication failure stops the affected component before publishing unverified plaintext.
- A non-empty object destination prefix or non-empty PostgreSQL target is rejected.
- Object keys are validated against absolute paths, traversal segments, backslashes, NUL bytes, and oversized keys.
- Individual object failures do not stop remaining object restores, but any failure prevents a `completed` result.
- PostgreSQL restore is transactional. A failed command is reported as failed and its isolated target must be discarded.
- The orchestration report is `completed` only when both PostgreSQL and object components completed.
- No production host is accepted by default. `RESTORE_ALLOWED_HOSTS` is an explicit exception for controlled non-production test infrastructure and must never contain production database hosts.
- No source database or source object is modified or deleted. No automatic cleanup or retention deletion is performed.

## Validation

Automated tests cover:
- isolated target naming/host checks and password-free process arguments;
- refusal to restore into a non-empty database or object prefix;
- object snapshot restoration, nested keys, checksum verification, wrong key, corrupted index, and path traversal;
- real PostgreSQL 16 `pg_dump` → AES-GCM artifact → checksum verification → `pg_restore` into a newly created isolated database, followed by row-level assertions.

CI uses its ephemeral PostgreSQL 16 service and local filesystem adapters. It does not connect to production or cloud storage.

Run locally:

```bash
cd backend
pytest -q tests/test_restore_drill.py
pytest -q tests/test_postgres_integration.py tests/test_postgres_backup.py tests/test_restore_drill.py
```

D6d completes the restore implementation and automated drill. It does not itself execute a production restore, prove operational RPO/RTO, or complete the later production cutover/acceptance stage.
