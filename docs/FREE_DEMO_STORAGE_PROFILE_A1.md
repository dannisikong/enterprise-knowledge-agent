# Free Demo Storage Profile (A1)

## Decision

The job-search demo uses a zero-new-cloud-storage-cost profile:

- Structured data: SQLite.
- Uploaded source files: `LocalObjectStorage` on the application filesystem.
- Default object storage selector: `STORAGE_BACKEND=local`.
- Database selector: leave `DATABASE_URL` unset so the application uses its SQLite default.
- Runtime profile: `APP_ENV=demo`.
- No Neon connection, Cloudflare R2 bucket, R2 token, or independent cloud backup destination is required.

The existing PostgreSQL, R2, migration, backup and restore implementations remain in the repository as optional extension/engineering capabilities. They are not prerequisites for the free demo runtime.

## Configuration

Start from `backend/.env.example` and keep the demo storage settings:

```dotenv
APP_ENV=demo
STORAGE_BACKEND=local
# DATABASE_URL must remain unset
```

Do not copy a production `DATABASE_URL` or set `STORAGE_BACKEND=r2` into the demo environment. The application currently uses SQLite when `DATABASE_URL` is absent and local object storage when `STORAGE_BACKEND` is `local` (or omitted).

`APP_ENV=demo` is intentionally distinct from `production`/ `prod`: the existing production-only startup validation continues to require PostgreSQL and R2 for the production profile. This A1 change documents and templates the demo configuration; later stages will add explicit runtime safeguards and user-visible ephemeral-storage diagnostics.

## Data durability boundary

Render Free does not provide a persistent application disk. SQLite files and uploaded source files stored under the service filesystem can disappear after restart, redeploy, or instance replacement. This profile is suitable for a portfolio demonstration, not durable user data.

- Keep the six curated evaluation fixture documents in the repository as reproducible demo inputs; do not treat uploaded files as permanent.
- A future sample-data initialization step must be idempotent and must not overwrite user data.
- Local encrypted backups are manual and user-operated. They are not automatic cloud backups or disaster recovery.
- Missing source files, SQLite data, embeddings, or traces after an instance replacement must be handled explicitly in later stages; do not claim that the data was recovered automatically.

## Cost boundary

This profile does not create or require paid cloud storage/database resources. Model, embedding, and reranking API providers may still charge for requests; keep those integrations optional and do not run paid evaluations without separate cost approval. No API key or connection secret belongs in Git, an issue, or chat.

## Scope of A1

- Align the backend environment template with the selected free demo profile.
- Record the storage architecture, required environment settings, and durability/cost boundaries.
- Preserve optional PostgreSQL/R2 code paths; do not delete migrations, backup tooling, or adapters.
- Do not create provider resources, configure secrets, modify Render environment variables, migrate production data, or deploy.

## Follow-up stages

- A2: add explicit demo-mode runtime safeguards so accidental cloud environment variables cannot silently switch the demo to PostgreSQL/R2.
- A3: add reproducible, idempotent sample-document initialization.
- A4: detect missing local source objects and expose clear recovery guidance.
- A5: validate the manual local backup/restore path for this profile.
- A6: run the complete automated test matrix and update the project roadmap/log after the PR is merged.
