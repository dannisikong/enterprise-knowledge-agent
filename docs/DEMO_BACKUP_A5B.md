# A5b — Administrator-triggered encrypted Demo backup

## Scope

A5b adds a manual, administrator-authenticated download for the free Demo profile. It reuses the A5a encrypted SQLite + LocalObjectStorage backup format and does not add cloud storage, scheduled backups, or online restore.

The downloadable ZIP contains:

- `manifest.json`
- `database/knowledge.db.enc`
- `objects/objects.tar.enc`

The database and object archive remain AES-256-GCM encrypted. The manifest contains integrity metadata and a non-secret key reference; it does not contain key material.

## Runtime requirements

The online endpoint is enabled only when all of the following are true:

- `APP_ENV=demo`
- `STORAGE_BACKEND=local` (or the default local value)
- `DATABASE_URL` is unset, so the application uses SQLite
- `BACKUP_ENCRYPTION_KEY` is configured as Base64 for exactly 32 random bytes

Optionally set `BACKUP_ENCRYPTION_KEY_ID` to a non-secret identifier. Never put the key itself in source control, the browser, a backup archive, or a chat message. Keep an independent copy of the key; losing it makes the backup unrecoverable.

No Render environment variables are changed by this PR. If the key is not configured in the running environment, the endpoint fails closed with a safe configuration error.

## Consistent snapshot coordination

In Demo mode, `DemoBackupGate` is installed as an ASGI middleware. Every ordinary HTTP request holds a shared POSIX `flock` on `DATA_DIR/.demo-backup.lock` for its full ASGI lifetime, including streaming responses. A Windows development fallback uses an exclusive byte-range file lock (so requests are serialized there); Render/Linux uses shared/exclusive `flock` semantics. This covers writes performed at request completion, such as message/Trace persistence, as well as upload, document, session, conversation, and feedback operations.

The administrator's `POST /admin/backups` endpoint is the only request that bypasses the shared lock. After validating the existing HttpOnly admin cookie and `X-Admin-CSRF` header, it:

1. Creates `DATA_DIR/.demo-backup-maintenance.json` with the worker PID.
2. New requests fail fast with HTTP 503 while maintenance is active.
3. Acquires an exclusive `flock`, waiting for already-running requests (including streaming responses) to finish.
4. Writes the admin audit event while holding the exclusive lock.
5. Runs the A5a SQLite Backup API snapshot and full LocalObjectStorage archive, then encrypts and verifies both components.
6. Packages the encrypted artifacts and manifest into a ZIP archive.
7. Releases the exclusive lock and removes the maintenance marker in a `finally` path.

The lock coordinates processes sharing the same local filesystem. It is not a distributed lock for separate machines or independent container filesystems. This design is appropriate only for the Demo's single local SQLite/data-volume topology. If the app later adds independent instances, a different shared coordination mechanism is required before using online backups.

A stale marker is removed only when its recorded PID is no longer alive. An unreadable marker or a PID that still exists is fail-closed; an operator must inspect the process and marker rather than bypassing the gate. If an in-flight request does not drain within 30 seconds, backup creation returns HTTP 409 and removes the marker without producing a download.

During the exclusive snapshot window, ordinary HTTP requests receive HTTP 503 with a short retry hint. This intentionally pauses reads as well as writes to keep the consistency boundary simple and auditable.

Any future background task that writes to SQLite or the local object directory must participate in this same gate before it is enabled in Demo mode.

## Download security and lifecycle

- Creation is protected by the existing admin cookie session and CSRF header.
- The server creates a 256-bit random, URL-safe one-time download token and stores the archive under a private temporary directory in `DATA_DIR/.admin-backups/`.
- The token is returned only to the backend route handler and set as a short-lived, HttpOnly, Secure-configurable, SameSite=Strict cookie restricted to `/admin/backups/download`; it is not returned to JavaScript or placed in a URL.
- The browser navigates to the fixed download endpoint. It requires both the valid admin cookie and the one-time download cookie, plus an allow-listed Origin/Referer or a browser-provided same-site Fetch Metadata header. It is read-only and therefore does not require a CSRF header.
- The archive is streamed in bounded 1 MiB chunks; it is not loaded wholly into server or browser memory.
- A token can be claimed only once and expires after 10 minutes.
- The temporary directory is removed in the streaming generator's `finally` block, including normal completion and client disconnect. Expired abandoned directories are cleaned before the next backup.
- The response uses attachment disposition, `Cache-Control: no-store`, and `X-Content-Type-Options: nosniff`.

If the download is interrupted, the one-time token is consumed and its temporary files are removed; generate a new backup.

## API

### `POST /admin/backups`

Requires the admin HttpOnly cookie and `X-Admin-CSRF`. Sets the one-time download ticket in a path-restricted HttpOnly cookie and returns only the non-secret backup summary. It does not return the ticket, a server filesystem path, or the encryption key.

### `GET /admin/backups/download`

Requires the admin HttpOnly session cookie and the short-lived one-time download cookie. Streams the encrypted ZIP, clears the download cookie, and removes the temporary package after the response finishes.

## Frontend

The admin console's “加密备份” section explains the current SQLite/local-object configuration, key handling, temporary Render storage risk, and manual backup boundaries. It provides a single generate-and-download action and displays the returned backup ID and artifact sizes.

The UI does not collect, display, persist, or transmit the encryption key.

## Restore

1. Save the downloaded ZIP and the encryption key in separate secure locations.
2. Extract the ZIP into a new directory.
3. Follow the A5a isolated restore procedure in `docs/DEMO_BACKUP_A5A.md`, using the extracted directory as `--backup-dir`.
4. Verify the restored SQLite database and objects in the isolated output directory.

The online application does not expose a restore endpoint and never replaces its active database or uploads directory.

## Operational limitations

- Render Free's local filesystem is temporary. A downloaded backup must be copied off the service and must not be treated as a durable server-side copy.
- This feature is manual; it does not create scheduled or automatic backups.
- It does not provide off-site disaster recovery, a production RPO/RTO guarantee, or online restore.
- The backup contains the full SQLite database and uploaded files, which may include sensitive content.
- The A5a size limits still apply (10 MiB per object, 512 MiB total object data, and 10,000 objects).
- No LLM, Embedding, Reranker, Neon, or Cloudflare API is called.
- This PR does not modify Render configuration, create resources, migrate production data, or deploy the application.
