# Production Storage Preflight (D7a)

## Purpose

D7a adds a fail-closed production configuration check and a dependency readiness endpoint before the Neon PostgreSQL + Cloudflare R2 cutover.

It does not provision resources, migrate data, change deployment settings, or deploy the application.

## Environment mode

- `APP_ENV=development` (default): preserve the existing local SQLite and local filesystem defaults.
- `APP_ENV=test`: preserve test isolation and local defaults.
- `APP_ENV=production` (or `prod`): require PostgreSQL over TLS and explicit R2 storage configuration before the FastAPI lifespan initializes application data.

Production requirements:

- `DATABASE_URL` must resolve to PostgreSQL.
- The PostgreSQL URL must use `sslmode=require`, `verify-ca`, or `verify-full`.
- `STORAGE_BACKEND=r2`.
- `R2_BUCKET_NAME`, `R2_ACCESS_KEY_ID`, and `R2_SECRET_ACCESS_KEY` must be present.
- Configure either `R2_ENDPOINT_URL` (HTTPS only) or `R2_ACCOUNT_ID`.

The preflight checks variable presence and URL shape only. It never returns credential values and does not make a remote provider call. Backup destination and encryption-key settings are deliberately not required by the web application process; those belong to separately invoked backup operations.

## Health endpoints

- `GET /health`: liveness only. It confirms that the API process can respond and intentionally does not require database or R2 availability.
- `GET /ready`: readiness. It executes a lightweight `SELECT 1` against the configured database and checks object storage access.
  - Local storage readiness checks that the configured directory (or its parent before first upload) exists and is readable/writable.
  - R2 readiness calls `HeadBucket` against the configured private bucket, verifying endpoint reachability and the configured credentials' bucket-level access.

A successful response is:

```json
{
  "status": "ready",
  "checks": {
    "database": "ok",
    "object_storage": "ok"
  }
}
```

A failed dependency returns HTTP 503 with safe component status only. Raw provider exceptions, connection URLs, credentials, and internal stack traces are not returned.

## Operational notes

- Do not set `APP_ENV=production` until the production PostgreSQL and R2 resources and protected environment variables have been provisioned and verified.
- Neon pooled connection strings are suitable for normal application traffic. Use a direct (non-pooler) connection for Alembic migrations, `pg_dump`, and `pg_restore`, which rely on session-level behavior.
- Keep the application database connection pool small relative to the Render instance count and Neon compute capacity; tune `DATABASE_POOL_SIZE` and `DATABASE_MAX_OVERFLOW` only after observing actual connection usage.
- `/health` should be used for process liveness; `/ready` should be used before routing user traffic or during cutover verification.
- Readiness is a point-in-time check, not a guarantee that later requests will succeed. Application operations must continue to handle database and object-storage failures safely.

## Validation

Automated tests cover development compatibility, missing production variables, rejection of SQLite/local storage in production, TLS enforcement, R2 credential and HTTPS validation, safe readiness responses, and R2 bucket access checks.

Run:

```bash
cd backend
pytest -q tests/test_production_preflight.py tests/test_r2_storage_selection.py tests/test_database_engine.py
```

No test contacts Neon or Cloudflare. R2 readiness tests use a fake S3 client.
