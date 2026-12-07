# A5a — Free Demo encrypted backup and isolated restore

## Scope

A5a adds a local CLI for backing up the free Demo profile:

- SQLite is snapshotted with SQLite's online Backup API.
- LocalObjectStorage files are copied into a versioned archive.
- The SQLite snapshot and object archive are encrypted independently with AES-256-GCM.
- A versioned `manifest.json` records component state, encrypted artifact sizes and SHA-256 digests.
- Restore verifies the manifest, ciphertext digest, AES-GCM authentication, SQLite `PRAGMA quick_check`, and every restored object size/hash.
- Restore publishes the database and `uploads/` into one new output directory. Existing output directories are never overwritten.

This is a manual local backup tool. It does not schedule backups, call LLM/Embedding providers, connect to Neon/R2, create cloud resources, or modify Render configuration.

## Runtime requirements

Run commands from the `backend/` directory. The CLI refuses to run unless:

- `APP_ENV=demo`
- `STORAGE_BACKEND=local` (or unset, which defaults to local)
- `DATABASE_URL` is unset, so the default SQLite database is used.

The default source paths match the application:

- Database: `DATA_DIR/knowledge.db` (default `backend/data/knowledge.db`)
- Uploaded objects: `DATA_DIR/uploads/`

If `DATA_DIR` is customized, use the same value for the app and backup CLI.

## Generate and protect the encryption key

Generate a random 256-bit key:

```bash
python -m app.storage.demo_backup keygen
```

The command prints a Base64 key. Store it in a password manager or another secure location, separately from the backup directory. Never commit it, put it in the backup, or send it in chat. Losing the key makes the encrypted backup unrecoverable.

Set the key in the shell environment as `BACKUP_ENCRYPTION_KEY`. Optionally set a non-secret identifier in `BACKUP_ENCRYPTION_KEY_ID`; the identifier is written to the manifest, not the key material itself.

## Create a backup

Stop the FastAPI application and any other process that can modify the database or upload files. The SQLite Backup API provides a consistent database snapshot, but the app must be stopped so the database and object-file snapshots represent the same point in time.

With `APP_ENV=demo`, `STORAGE_BACKEND=local`, `DATABASE_URL` unset, and `BACKUP_ENCRYPTION_KEY` set:

```bash
python -m app.storage.demo_backup backup \
  --output-dir ../eka-demo-backup-2026-12-07 \
  --confirm-app-stopped
```

The output directory contains:

- `manifest.json` — versioned metadata and ciphertext checksums; it contains no encryption key.
- `database/knowledge.db.enc` — encrypted SQLite snapshot.
- `objects/objects.tar.enc` — encrypted archive of local uploaded objects.

The output directory must not already exist. Copy the completed backup directory to storage outside the machine or Render instance that hosts the app. Render Free's ephemeral filesystem is not a safe backup destination.

## Verify and restore

Restore always targets a new, isolated directory. It never writes into the live `DATA_DIR` and refuses to overwrite an existing output directory.

```bash
python -m app.storage.demo_backup restore \
  --backup-dir ../eka-demo-backup-2026-12-07 \
  --output-dir ../eka-demo-restore-check
```

The restored directory contains `knowledge.db` and `uploads/`. The command succeeds only after the encrypted artifacts, manifest, SQLite database, and every object have passed integrity checks. A successful isolated restore is a verification result; it does not switch the running application to the restored data. Any later replacement of live data requires a separate maintenance and authorization plan.

## Safety and limitations

- Back up only while the app is stopped; the CLI requires the explicit `--confirm-app-stopped` acknowledgement.
- The tool rejects non-Demo configuration, a configured `DATABASE_URL`, and non-local object storage.
- It rejects existing backup/restore destinations, unsafe object keys, incomplete manifests, incorrect keys, modified ciphertext, and invalid SQLite snapshots.
- Object archive restore does not use `tar.extractall`; it validates member names and writes files through LocalObjectStorage's path checks.
- Backup files contain all application data in the SQLite database and uploaded source files. Treat them as sensitive even though artifact payloads are encrypted.
- Keep the encryption key separate from the backup. The plaintext manifest still exposes backup metadata and timestamps.
- This is manual backup/restore, not automatic backup, offsite replication, or a production disaster-recovery guarantee.
- A5b is planned separately for an authenticated admin download path. Until then, this PR provides the local CLI only.
