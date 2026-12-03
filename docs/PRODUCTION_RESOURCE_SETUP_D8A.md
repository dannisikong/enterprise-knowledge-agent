# Production Resource Setup and Security Preflight (D8a)

## Purpose and boundary

D8a documents the target production resources and adds a local, read-only configuration-shape preflight for the planned Neon PostgreSQL + Cloudflare R2 + independent encrypted backup architecture.

This stage does **not** create cloud resources, contact provider APIs, read or export Render data, change Render settings, run a backup, migrate data, or deploy the application. The preflight reads environment variables from the process in which it is run. It does not print their values.

## Target topology

- **Neon PostgreSQL**: structured application data (documents, chunks, embeddings, sessions, conversations, traces and feedback).
- **Cloudflare R2 private bucket**: original uploaded files.
- **Independent S3-compatible backup destination**: encrypted PostgreSQL artifacts and encrypted R2 object snapshots. Prefer a separate provider and separate credentials/failure domain; a second bucket in the production R2 account is not sufficient isolation by itself.
- **Backup encryption key**: 32 random bytes, Base64-encoded, held separately from backup artifacts and manifests.

## Resource setup checklist

### 1. Neon PostgreSQL

Create a dedicated production project/database only after a separate explicit approval.

- Select a region close to the Render backend region where practical; record the selected region and project/database identifiers (never the password-bearing URL).
- Keep public access and network restrictions as narrow as the provider and deployment platform allow.
- Use TLS. Application DATABASE_URL must include sslmode=require or stricter (verify-ca / verify-full).
- Use a pooled connection string for normal application traffic when appropriate. Use a direct, non-pooler connection for Alembic migrations, pg_dump and pg_restore; session-level behavior may not work through transaction poolers.
- Keep the application pool small and tune DATABASE_POOL_SIZE, DATABASE_MAX_OVERFLOW, DATABASE_POOL_TIMEOUT and DATABASE_CONNECT_TIMEOUT only after observing actual connection use.
- Separate schema migration privileges from steady-state application privileges where the deployment workflow permits it. Do not leave a project-owner credential in the long-running web process.
- Record the PostgreSQL major version and the Alembic revision expected by the candidate application commit.

### 2. Cloudflare R2

Create a dedicated **private** bucket only after a separate explicit approval.

- Disable public bucket access; do not configure public ACLs or public object URLs.
- Create an S3 API token scoped to the specific bucket. Grant only the operations required by the adapter: bucket visibility/check and object read, write, list and delete. Do not use an account-wide administrator token.
- Keep the R2 Access Key ID and Secret Access Key separate from Neon credentials.
- Use the account S3 endpoint over HTTPS: https://<account-id>.r2.cloudflarestorage.com, or a verified explicit HTTPS endpoint.
- Use R2_PREFIX to isolate this application's object namespace if the bucket is shared; a dedicated bucket is preferred for production.
- The adapter does not create buckets, change access policy, or issue public URLs.

### 3. Independent encrypted backup destination

The current D6 object backup adapter uses an S3-compatible destination. Configure a destination at a different provider/failure domain (for example, a separately controlled B2 bucket) rather than another bucket in the same R2 account.

- Create a dedicated private backup bucket and a narrowly scoped credential.
- Ensure the backup identity can read/write/list the backup bucket but cannot access the production application bucket unless a separately approved backup process needs source access.
- Keep the backup endpoint HTTPS-only.
- Generate BACKUP_ENCRYPTION_KEY as Base64 of exactly 32 cryptographically random bytes. Store it in a secret manager or protected backup-runner environment, not in Git, a manifest, a ticket, or chat.
- Store BACKUP_ENCRYPTION_KEY_ID as a non-secret opaque identifier (for example, eka-backup-key-v1). Preserve old keys while artifacts encrypted with them remain in retention.
- Keep the encryption key recovery path independent of the backup bucket. Losing the key makes encrypted artifacts unrecoverable.
- Prefer running backup commands in a separately controlled runner/host. The normal web application process does not need backup destination credentials or the backup encryption key.

## Environment variable inventory

These are names only; never commit or share their values.

| Variable | Used by | Purpose |
|---|---|---|
| APP_ENV | Web application | Set to production only after production dependencies are provisioned and verified |
| DATABASE_URL | Application and migration/backup tools | PostgreSQL connection URL with TLS; use direct connection for migrations and pg_dump/pg_restore |
| DATABASE_POOL_SIZE | Application | SQLAlchemy pool size |
| DATABASE_MAX_OVERFLOW | Application | Maximum overflow connections |
| DATABASE_POOL_TIMEOUT | Application | Pool checkout timeout |
| DATABASE_CONNECT_TIMEOUT | Application | Database connection timeout |
| STORAGE_BACKEND | Web application | Must be r2 in production |
| R2_ACCOUNT_ID or R2_ENDPOINT_URL | Web application | R2 S3 endpoint configuration |
| R2_BUCKET_NAME | Web application | Existing private production bucket |
| R2_ACCESS_KEY_ID / R2_SECRET_ACCESS_KEY | Web application | Bucket-scoped R2 credentials |
| R2_PREFIX | Web application | Optional object namespace |
| BACKUP_ENCRYPTION_KEY | Backup runner | Base64-encoded 32-byte AES-256-GCM key |
| BACKUP_ENCRYPTION_KEY_ID | Backup runner | Non-secret key reference stored in backup metadata |
| BACKUP_S3_ENDPOINT_URL | Backup runner | Independent S3-compatible backup endpoint |
| BACKUP_S3_BUCKET | Backup runner | Private backup bucket, distinct from production R2 bucket |
| BACKUP_S3_ACCESS_KEY_ID / BACKUP_S3_SECRET_ACCESS_KEY | Backup runner | Backup destination credentials |
| BACKUP_S3_PREFIX | Backup runner | Optional backup namespace |
| BACKUP_S3_REGION | Backup runner | S3-compatible destination region; adapter default is us-west-004 |

Do not copy the backup-only variables into the Render web service by default. The web service requires only application database and R2 credentials. The backup process requires the database connection, source R2 credentials, independent destination credentials and encryption key; keep those in a restricted execution environment.

## Run the read-only configuration preflight

Run from the backend directory after configuring the intended environment in a protected local shell or secret manager:

```bash
cd backend
python -m app.storage.resource_preflight
```

The command emits a JSON report with passed, warning and blocked checks. It exits with status 1 if any required configuration is blocked.

The report contains only check identifiers, safe explanations and missing environment-variable names. It does not print URLs, hostnames, bucket names, usernames, credentials, encryption keys or raw provider errors.

The command is deliberately offline and read-only: it does not connect to Neon, R2 or the backup provider; it does not create, modify or delete resources or objects.

## What this preflight does and does not prove

A ready report proves only that the local process environment has the expected variable presence and basic URL/key shape.

It does **not** prove:

- The Neon project/database exists, is billable/active, accepts connections, has the intended PostgreSQL version, or has correct grants.
- The R2 bucket exists, is private, has correct CORS/policy settings, or the token has the intended effective permissions.
- The backup bucket exists, is in a separate failure domain, or supports successful uploads/downloads.
- The encryption key is safely escrowed and recoverable.
- Network egress from Render/backup runner works.
- Backups can be restored or the RPO/RTO targets are met.

Those require later, separately authorized provider connectivity checks, backup execution and isolated restore drills (D8b/D8c and the production runbook).

## Security rules

1. Never paste secrets into ChatGPT, GitHub issues/PRs, documentation, logs or CI artifacts.
2. Never commit full connection URLs or .env files.
3. Use separate credentials for application runtime, migrations and backup operations where practical.
4. Keep R2 and backup buckets private; use least-privilege, bucket-scoped tokens.
5. Never put the backup encryption key beside the encrypted artifacts as the only copy.
6. Rotate credentials through the provider and deployment secret store; do not rotate the encryption key without preserving access to historical backup keys.
7. Do not set production mode or switch traffic until resources, credentials, migration readiness, backups and restore evidence have passed the approved gates.


## Free-tier demo decision (2026-12-03)

The original D8a target topology described an independent S3-compatible backup provider. That was a production-resilience recommendation, not a mandatory requirement for this portfolio demo. The user's current hard constraint is **no new paid services or subscriptions**. For the demo, the approved target is:

- Neon PostgreSQL **Free** only.
- Cloudflare R2 **Standard free allowance** only, with usage checked regularly and uploads paused before any expected overage.
- No Backblaze B2 or other paid independent backup destination.
- Use the existing encrypted backup tooling to create local backup artifacts. The user manually downloads and stores these artifacts on a personal device/offline medium, keeping the encryption key separate.
- Do not enable paid auto-upgrade, paid autoscaling, or paid resources. If a free allowance is exhausted, pause the relevant demo capability rather than incur charges.

This is a deliberate demo-grade trade-off: a local backup is not independent off-site disaster recovery, and the project does not claim production RPO/RTO under this free-only setup. The original D8a configuration preflight remains a production-grade shape check and expects an independent backup target; it must not be interpreted as the free-demo readiness check. The free-demo resource guide documents the narrower validation path.
