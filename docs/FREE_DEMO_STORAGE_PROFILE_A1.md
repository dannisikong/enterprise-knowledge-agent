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

`APP_ENV=demo` is intentionally distinct from `production`/ `prod`: the existing production-only startup validation continues to require PostgreSQL and R2 for the production profile. A2 adds a separate Demo validation path: a configured `DATABASE_URL` or non-local `STORAGE_BACKEND` blocks startup with a safe, actionable error. The Demo profile does not silently switch to PostgreSQL or R2.

## Data durability boundary

Render Free does not provide a persistent application disk. SQLite files and uploaded source files stored under the service filesystem can disappear after restart, redeploy, or instance replacement. This profile is suitable for a portfolio demonstration, not durable user data.

- Keep the six curated evaluation fixture documents in the repository as reproducible demo inputs; do not treat uploaded files as permanent.
- A future sample-data initialization step must be idempotent and must not overwrite user data.
- Local encrypted backups are manual and user-operated. They are not automatic cloud backups or disaster recovery.
- Missing source files, SQLite data, embeddings, or traces after an instance replacement must be handled explicitly; do not claim that the data was recovered automatically.

## Cost boundary

This profile does not create or require paid cloud storage/database resources. Model, embedding, and reranking API providers may still charge for requests; keep those integrations optional and do not run paid evaluations without separate cost approval. No API key or connection secret belongs in Git, an issue, or chat.

## Scope of A1 and A2

- A1 aligned the backend environment template with the selected free demo profile and documented its storage and cost boundaries.
- A2 adds explicit Demo runtime validation and automated tests for SQLite/local selection without cloud credentials.
- PostgreSQL/R2 adapters, migrations, backup tooling, and production preflight remain available as optional engineering capabilities.
- No provider resources, Render environment variables, production data, or deployment are changed by these code/documentation stages.

## Follow-up stages

- A3: add reproducible, idempotent sample-document initialization.
- A4: detect missing local source objects and expose clear recovery guidance.
- A5: validate the manual local backup/restore path for this profile.
- A6: run the complete automated test matrix and update the project roadmap/log after the PR is merged.
