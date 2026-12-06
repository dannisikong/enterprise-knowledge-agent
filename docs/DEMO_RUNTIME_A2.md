# Demo Runtime Safeguards (A2)

## Runtime profile

The portfolio demo uses `APP_ENV=demo` with SQLite and local filesystem object storage:

- Leave `DATABASE_URL` unset. The database engine then resolves to SQLite.
- Set `STORAGE_BACKEND=local` (or omit it; local is the default).
- No Neon, Cloudflare R2, or backup-provider credentials are required.
- Render Free storage is ephemeral. Database rows, uploads, sessions, and traces may be lost after restart, redeploy, or instance replacement.

## Startup safeguards

The existing application lifespan calls `validate_production_configuration()`. That validator now has three explicit behaviors:

1. `APP_ENV=demo`: reject a non-empty `DATABASE_URL` and reject any `STORAGE_BACKEND` other than `local`. This prevents stale cloud configuration from silently switching the Demo to PostgreSQL or R2.
2. `APP_ENV=production` or `prod`: retain the existing fail-closed PostgreSQL/TLS and R2 configuration requirements.
3. Other environments: preserve the existing development/test defaults.

The validator checks configuration only. It does not contact providers, create resources, write cloud objects, migrate data, or print secret values.

## Readiness

`GET /health` remains a liveness check. `GET /ready` checks the selected database and object-storage adapter. In Demo mode, the expected checks are SQLite connectivity and local directory read/write availability; readiness does not imply durable storage.

## Validation

Automated tests cover:

- Demo startup configuration with no cloud credentials.
- SQLite and LocalObjectStorage selection.
- Rejection of a configured `DATABASE_URL` in Demo mode.
- Rejection of `STORAGE_BACKEND=r2` in Demo mode.
- Default local selection when `STORAGE_BACKEND` is omitted.
- Existing production PostgreSQL/TLS/R2 fail-closed checks and readiness behavior.

## Operational boundary

This stage does not change Render environment variables, deploy the service, create Neon/R2 resources, or migrate any data. It also does not make the Demo filesystem persistent or provide automatic backups.
