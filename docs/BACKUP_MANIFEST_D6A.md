# Backup Manifest Foundation (D6a)

## Purpose

D6a introduces a versioned, secret-free manifest for one backup run. It is deliberately separate from the D5 migration manifest: migration records describe moving data between stores, while this manifest describes backup artifacts and their recoverability metadata.

Implementation: `backend/app/storage/backup_manifest.py`.

## Manifest contents

- Stable `backup_id`, format version, UTC timestamps and overall run status.
- Source identifiers for the PostgreSQL database and object storage, plus a destination identifier. These are labels, not connection strings or URLs.
- Separate `database` and `objects` component states, artifact counts and safe error codes.
- Artifact metadata: component, storage label, object key, stored size, SHA-256, status and encryption metadata.
- Initial retention policy: daily 7, weekly 4, monthly 3.
- Encryption is required by default. The manifest may record an algorithm and an external key reference, but never key material.

The initial retention values are policy metadata only. D6a does not schedule backups or delete old artifacts.

## Lifecycle

`BackupManifest.create(path)` creates a pending manifest. `start()` marks the run active. `record_component()`, `record_artifact()`, `record_encryption()` and `add_error()` record progress. `finish()` computes one of:

- `completed`: both components completed, encryption is recorded as complete, and every recorded artifact is encrypted.
- `partial`: at least one component completed or artifact metadata exists, but the complete conditions are not met.
- `failed`: no component completed and no artifact was recorded.

Manifest writes use a temporary file, flush/fsync and atomic replacement. The file is created with private temporary-file permissions on supported platforms.

## Security and limitations

- Never put database URLs, access credentials, API keys, passwords, signed URLs or encryption key material in the manifest.
- Store only an opaque key reference such as an environment/secret-manager identifier.
- Artifact SHA-256 is intended to describe the bytes stored at the backup destination (ciphertext once encryption is implemented).
- D6a records metadata only. It does not execute `pg_dump`, read R2, encrypt data, upload artifacts, apply retention, or restore anything.
- No cloud resources are created or accessed; no production backup, migration, Render configuration change or deployment is performed.

## Tests

Run from `backend`:

```bash
pytest tests/test_backup_manifest.py
```

The tests cover creation/resume, encrypted artifact metadata, complete/partial/failed outcomes, credential-like value rejection, checksum and retention validation, atomic JSON output, and completed-run restart protection.
