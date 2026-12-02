# PostgreSQL Backup Executor (D6b)

## Scope

D6b creates one encrypted PostgreSQL custom-format dump and writes it through a backup-destination interface. It is a database component of the D6 backup lifecycle; it does not copy R2 objects or finalize a complete database-plus-object backup run. D6c adds object backup and the final run orchestration.

Implementation: `backend/app/storage/postgres_backup.py`.

## Data flow

1. Read the PostgreSQL URL from the caller's environment/configuration.
2. Parse host, port, username and database name with SQLAlchemy's URL parser.
3. Write the decoded database password to a short-lived `PGPASSFILE` with mode `0600`. The password is not placed in process arguments, `PGPASSWORD`, logs, or the manifest.
4. Execute `pg_dump --format=custom` without a shell and stream stdout directly into AES-256-GCM encryption. No plaintext dump file is created.
5. Append the GCM authentication tag, calculate SHA-256 and byte size over the encrypted artifact, then publish it to the destination.
6. Record the artifact, checksum, encryption algorithm and external key reference in the D6 Backup Manifest. The database component is marked completed only after destination publication succeeds.

The encrypted artifact format is a versioned magic header, 12-byte nonce, ciphertext and 16-byte GCM tag. Decryption authenticates the complete artifact before publishing plaintext to the destination path.

## Configuration

Required environment variables:

- `DATABASE_URL`: PostgreSQL connection URL. The password must be URL-encoded where necessary.
- `BACKUP_ENCRYPTION_KEY`: Base64 encoding of exactly 32 random bytes.
- `BACKUP_ENCRYPTION_KEY_ID`: opaque identifier for the externally managed key (optional; defaults to the environment variable name).

Generate a key locally (do not paste it into chat or commit it):

```bash
python -c "import base64,secrets; print(base64.b64encode(secrets.token_bytes(32)).decode())"
```

Store the key in a secret manager or protected environment configuration. The key itself must be stored separately from backup artifacts and manifests. Losing the key makes encrypted backups unrecoverable.

Install PostgreSQL client tools so `pg_dump` is available. Run from `backend`:

```bash
python -m app.storage.postgres_backup \
  --manifest /secure/path/backup-manifest.json \
  --destination /secure/path/offsite-backup
```

The initial CLI destination is local and intended for development/CI. It is not a cross-provider offsite destination. D6c will introduce the remote backup storage adapter.

## Safety and failure behavior

- `pg_dump` is invoked with an argument array and `shell=False`.
- The database password is written only to a private temporary passfile, which is removed after execution.
- Plaintext database output is streamed directly into authenticated encryption.
- The encrypted temporary file is private and removed after publication or failure.
- The local destination publishes with an atomic no-overwrite operation. Reusing an artifact key never replaces an existing backup.
- A failed dump or destination write marks the database component failed and stores a safe error code only. Provider stderr and exception messages are not written to the manifest.
- This stage does not run retention cleanup, connect to Neon, access R2, restore a production database, or modify application runtime configuration.
- Do not run this against a production database until D7 cutover approval and a separate operational runbook are in place.

## Validation

Unit tests cover URL parsing, password-file permissions/escaping, no password in process arguments, streaming encryption/decryption, ciphertext SHA-256, tamper detection, no-overwrite behavior and manifest failure recording.

The PostgreSQL CI job installs `postgresql-client`, uses its PostgreSQL 16 service database, executes a real `pg_dump`, decrypts the artifact and checks the custom archive with `pg_restore --list`.

Run locally:

```bash
cd backend
pytest -q tests/test_postgres_backup.py
```

The real database integration test is skipped unless `DATABASE_URL` points to a PostgreSQL test database and `pg_dump`/`pg_restore` are installed.
