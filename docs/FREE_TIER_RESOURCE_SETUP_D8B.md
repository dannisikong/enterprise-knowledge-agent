# Free-tier Resource Setup for the Portfolio Demo (D8b-1)

## Decision and non-negotiable cost boundary

This repository is a job-search portfolio demo, not a revenue-generating production service. The operating constraint is **zero new recurring cloud-service spend**:

- Use Neon Free only for PostgreSQL.
- Use Cloudflare R2 Standard only within its free allowance for uploaded source files.
- Do not create Backblaze B2, paid backup buckets, paid database plans, or other paid cloud resources.
- Do not enable automatic paid upgrades, paid autoscaling, or paid overage options where a provider offers a choice.
- If a free quota is exhausted or likely to be exceeded, pause uploads/writes or temporarily use local demo mode. Do not silently upgrade or incur charges.

Provider free-tier limits and policies can change. Re-check the provider dashboard and official pricing immediately before creating resources. This guide does not guarantee that every usage pattern will remain free.

## Target topology

- Render Free: existing backend and frontend services (no new Render services).
- Neon Free: structured data (sessions, documents, chunks, embeddings, conversations and traces).
- Cloudflare R2 Standard: private source-document objects only, within the current free allowance.
- Local encrypted backups: use the repository's existing backup tooling to create encrypted artifacts locally; the user manually downloads/stores them on a personal device or offline medium.

No independent cloud backup provider is used in this demo profile. A local backup is not an off-site disaster-recovery copy and does not provide production-grade RPO/RTO. Keep the backup encryption key separate from the backup artifacts; never commit or paste it into chat.

## Neon Free setup checklist

1. Create one Neon project using the Free plan only.
2. Choose a region reasonably close to the existing Render backend where possible; record the region, project name and database name, but never record a password-bearing connection URL in Git.
3. Create/use the application database and use TLS (sslmode=require or stricter).
4. Use the pooled connection string for normal application traffic if supported by the application's current SQLAlchemy configuration. Use a direct connection for Alembic migrations and pg_dump/pg_restore.
5. Keep the project within the current Free plan compute, storage and network allowances. Check the dashboard before and after migration; avoid loading unnecessary evaluation corpora or duplicate embeddings.
6. Do not click an upgrade/paid plan option. If the free allowance is insufficient, stop and reassess rather than upgrading.

## Cloudflare R2 free allowance checklist

1. Create one R2 Standard bucket and keep it private; do not enable public bucket access.
2. Create an API token scoped to that bucket with only the operations the application needs.
3. Use HTTPS for the S3-compatible endpoint. Keep the Access Key ID and Secret Access Key out of Git, issues, logs and chat.
4. Keep the bucket in the Standard storage class; do not select paid storage classes or add optional paid products.
5. Monitor stored bytes, Class A/B operations and any applicable data-transfer/other charges in the Cloudflare dashboard.
6. Set a conservative application-side demo upload cap and pause uploads before approaching the free allowance. A provider quota is not necessarily a hard spending cap.
7. Do not treat R2's free allowance as unlimited storage. Remove only known test/demo files through the application's normal deletion workflow; do not manually delete objects referenced by database records.

## Local encrypted backup procedure

1. Use the existing D6 backup implementation and its AES-256-GCM encryption format; do not invent a second backup format for this phase.
2. Run backups from a controlled local environment with the required source credentials and encryption key supplied through protected environment variables.
3. Write encrypted database and object backup artifacts to a local directory outside the repository.
4. Verify the generated artifact checksums and backup manifest using the existing tooling.
5. Manually copy/download the encrypted artifacts to a separate personal device or offline medium. Do not store the only copy beside the source data.
6. Preserve the encryption key independently. Losing it makes encrypted backups unrecoverable.
7. Perform restore tests only into the existing isolated restore target flow; never restore over the live database or production object prefix.

This is a manual, user-operated backup workflow. It is not a scheduled off-site backup service. Do not configure a cloud backup destination in the free-demo profile.

## Configuration and validation boundary

The existing backend/app/storage/resource_preflight.py from D8a checks the original production topology and currently expects an independent S3-compatible backup destination and encryption key. That check is intentionally stricter than this free-demo profile. A successful D8a preflight is not required to claim the free-demo resource plan is ready, and a blocked D8a report must not be bypassed by inserting dummy credentials.

Before D8c connects real providers, add/agree on a separate free-demo validation path that checks only the selected Neon Free and R2 configuration and clearly reports that backup mode is manual_local, without requiring B2 credentials. Provider connectivity and permission checks must be read-only and separately authorized.

## Cost and safety gates

- No new paid service, subscription, plan upgrade or resource creation is included in D8b-1.
- Before creating Neon/R2 resources, the user reviews the current provider pricing and plan selection screens.
- Never paste connection strings, API tokens, passwords or encryption keys into ChatGPT or GitHub.
- Do not add credentials to GitHub Actions secrets or Render until the user separately authorizes that specific configuration step.
- Do not modify Render environment variables, migrate production data, deploy, or perform production writes in D8b-1.
- If a provider requires a payment method, offers no reliable way to prevent overage, or the selected configuration may incur charges, stop and ask the user before proceeding.

## Acceptance criteria for D8b-1

- The repository documents the free-only target topology and the manual local backup trade-off.
- The production-only independent backup target is explicitly marked as optional/not used by this demo profile.
- No cloud resource, provider credential, production data or Render configuration is touched.
- CI and documentation checks pass; the PR remains unmerged until the user explicitly approves merge.
