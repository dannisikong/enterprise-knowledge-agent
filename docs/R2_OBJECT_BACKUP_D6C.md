# R2 Object Backup and Offsite Destination (D6c)

## Scope

D6c adds incremental backup of objects from the configured R2 object store to a separate backup destination. The destination can be a local filesystem for development/CI or an S3-compatible bucket such as Backblaze B2. This code does not create buckets, provision credentials, or contact production services during tests.

Implementation:
- `backend/app/storage/backup_storage.py`: local and S3-compatible backup destination adapters.
- `backend/app/storage/r2_object_backup.py`: incremental object backup, authenticated encryption, snapshot index, and CLI.

## Backup flow

1. List all source keys under the requested prefix. A listing failure aborts the run; the tool never interprets a failed listing as an empty bucket.
2. Load the newest valid encrypted snapshot index from the backup destination.
3. Read each source object and calculate its size and SHA-256.
4. If the previous index has the same size and SHA-256 and its backup artifact still exists, reuse that prior immutable artifact.
5. Otherwise encrypt the object using the D6b AES-256-GCM format, publish it under a unique backup-run key, download it again, authenticate/decrypt it, and compare plaintext size and SHA-256.
6. Continue after an individual object failure. If any object fails, mark the objects component failed and do not publish a new snapshot index. Successful artifacts remain available for a retry with the same Backup Manifest/backup ID.
7. When every current object is verified, write an encrypted, versioned full-inventory index. The new index references both newly copied and unchanged prior artifacts.
8. Keys present in the previous index but absent from the current complete source listing are reported as removed from source. Historical backup artifacts are not deleted by D6c.

The index is encrypted and contains the source key, plaintext size, SHA-256 and immutable backup artifact key. The index itself is stored as an encrypted artifact and recorded in the D6 Backup Manifest. Each new backup run writes a new index; previous indexes remain available for recovery/history.

## Encryption and integrity

- Uses the same AES-256-GCM artifact format and 32-byte Base64 environment key as D6b.
- Each artifact receives a fresh random nonce.
- The SHA-256 and byte size recorded in the Backup Manifest are calculated from the actual encrypted artifact read back from the destination.
- Verification decrypts/authenticates the downloaded artifact and compares the plaintext size and SHA-256 against the source object.
- The index is also encrypted and read back/decrypted before it is accepted.
- Encryption keys and provider credentials are never stored in the manifest or repository.

## Configuration

Source R2 uses the existing D4 settings:
- `R2_ACCOUNT_ID` or `R2_ENDPOINT_URL`
- `R2_BUCKET_NAME`
- `R2_ACCESS_KEY_ID`
- `R2_SECRET_ACCESS_KEY`
- optional `R2_PREFIX`

For a separate S3-compatible destination (for example, a private Backblaze B2 bucket):

| Variable | Purpose |
|---|---|
| `BACKUP_S3_ENDPOINT_URL` | HTTPS S3 endpoint from the backup provider |
| `BACKUP_S3_BUCKET` | Existing private backup bucket |
| `BACKUP_S3_ACCESS_KEY_ID` | Backup-provider access key |
| `BACKUP_S3_SECRET_ACCESS_KEY` | Backup-provider secret |
| `BACKUP_S3_REGION` | Optional region; defaults to `us-west-004` |
| `BACKUP_S3_PREFIX` | Optional namespace prefix |
| `BACKUP_ENCRYPTION_KEY` | Base64 encoding of exactly 32 random bytes |
| `BACKUP_ENCRYPTION_KEY_ID` | Non-secret external key identifier |

Do not create or configure real resources as part of this PR. When eventually provisioning the destination, use a different provider/account from the source R2 bucket and keep the bucket private. Store credentials and encryption keys in a protected secret manager; the encryption key must be stored separately from backup data.

## Local / CI usage

Run from `backend` with a local object source configured for tests or a configured R2 source for an explicitly authorized operational run:

```bash
python -m app.storage.r2_object_backup \
  --manifest /secure/path/backup-manifest.json \
  --destination local \
  --destination-dir /secure/path/offsite-backup
```

To select an already provisioned S3-compatible destination, use `--destination s3`. This only selects an adapter; the PR does not provision a bucket or credentials.

The current object-storage interface returns one object as bytes. The application upload limit is 10 MiB, so one object is held in memory at a time. If future requirements allow larger objects, the storage protocol should be extended with streaming downloads rather than raising the memory limit.

## Retry and safety

- A single object failure does not prevent remaining objects from being attempted.
- A failed run does not publish a new full-snapshot index, so the prior valid index remains the incremental baseline.
- Rerunning with the same still-running Backup Manifest reuses the same run-specific artifact keys. If an upload completed before a process interruption, the executor downloads and authenticates the existing artifact instead of overwriting it.
- Existing artifacts are never intentionally overwritten. Use one writer per backup run; concurrent writers targeting the same backup ID are not supported.
- Source objects are read-only. D6c never deletes or modifies source objects.
- Removed source keys are reported in the new snapshot but old backup artifacts are retained. Retention/deletion policy execution is not part of D6c.
- A failed or incomplete source listing aborts before any deletion inference or snapshot publication.
- Provider exceptions are reduced to safe error categories in logs/manifest.

## Validation

Automated tests use an in-memory fake source and local destination. They cover encryption/readback verification, incremental reuse, source deletions, per-object failure isolation, retry with the same manifest, empty inventories, and no-overwrite behavior. CI does not contact Cloudflare, Backblaze, Neon, or any production account.

Run:

```bash
cd backend
pytest -q tests/test_r2_object_backup.py tests/test_postgres_backup.py
```

D6c completes the R2 object-backup component only. D6d still needs to orchestrate complete database-plus-object restore and perform repeatable restore drills. D6 is not complete until both components can be recovered together and verified.
