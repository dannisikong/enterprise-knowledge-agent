# Enterprise Knowledge Agent — Project Context

> Last verified against repository state: 2026-12-07 (Asia/Taipei).  
> Purpose: handover notes for continued project work.  
> Evidence rule: distinguish merged source/CI from Render deployment and online acceptance. Never infer deployment from a merge or green CI.

## Project purpose and user constraints

- Portfolio project for transitioning from senior React/TypeScript frontend engineering toward AI Agent application development.
- User has approximately 9 years of frontend experience, including fintech and complex business systems; target is a credible engineering portfolio, not a production SaaS launch.
- **Free-tier only for the current job-search Demo.** Do not create paid resources, add paid dependencies, or require Neon/Cloudflare R2 for the active Demo path.
- Default runtime: `APP_ENV=demo`, SQLite (`DATABASE_URL` unset), `STORAGE_BACKEND=local` / LocalObjectStorage.
- PostgreSQL/R2 adapters and production runbooks remain optional extension paths; do not remove them without authorization.
- No deployment, Render environment/config change, production data migration, or secret handling in chat without separate explicit authorization.
- Work through an independent branch and PR. Run CI, report evidence and limitations, then ask the user before merging. After user-confirmed merge, update `docs/PROJECT_ROADMAP.md` and `docs/PROJECT_LOG.md`.

## Repository and services

- Repository: https://github.com/dannisikong/enterprise-knowledge-agent
- Render backend (deployment SHA not independently verified): https://enterprise-knowledge-agent-main.onrender.com
- Render frontend (deployment SHA not independently verified): https://enterprise-knowledge-agent-web.onrender.com
- Backend: FastAPI / Python 3.12.
- Frontend: React 18 / TypeScript / Vite.
- Render Free local filesystem is ephemeral. SQLite rows, uploaded objects, sessions, conversations and Trace records may be lost after restart, redeploy or instance replacement.
- Six version-controlled Demo corpus documents can be initialized again; this does not recover old user uploads, sessions, conversations or Trace records.

## Current verified project state

- PRs #2–#58 are merged (PR #1–#58 historical sequence; #1 also closed). Most recent application/testing milestone: PR #58 A6b-3 regression report.
- Latest verified main commit in the 2026-12-07 check: `b82055a243f56307736540928e70ea6084048051`, which records A6b-3 completion. This A6c work is on a separate branch until the PR is merged.
- A1–A5, A6a, A6b-1, A6b-2 and A6b-3 are merged.
- A6b test evidence:
  - Backend API-level flows: TXT upload → documents → Keyword retrieval → streamed answer → persisted messages/citations → Trace/feedback; ZIP batch import and Session isolation.
  - Frontend Vitest/Testing Library/jsdom: upload success/failure, retry, SSE answer, citation display/evidence expansion.
  - A6a covers backup failure cleanup and admin backup UI error/pending/success paths.
  - A6b-3 report: `docs/A6B_REGRESSION_REPORT.md`.
- CI for PR #58: GitHub Actions run #47805249403 completed successfully; backend tests, frontend typecheck/build/tests and storage cutover drill report succeeded.
- Frontend tests are jsdom/component interaction tests, not real-browser Playwright E2E. Backend E2E tests use temporary data and mocked model streams.
- No live LLM/embedding/reranker calls are required by the test suites.
- Real Trace answer-quality evaluation item 2.2.5 remains open; it requires real application Trace records and human scoring.

## Runtime, storage and backup decisions

- Demo runtime requires no cloud database or object-storage provider.
- `backend/.env.example` is the source of truth for example variables. It currently sets DashScope-compatible embedding base URL and `EMBEDDING_MODEL=text-embedding-v1`; provider credentials are optional and external API calls may incur charges.
- Embedding failure does not discard successfully parsed/chunked content; Keyword retrieval remains available.
- A5a provides encrypted local CLI backup and isolated restore. A5b adds admin-authenticated manual backup download.
- Backup requires `APP_ENV=demo`, SQLite, local storage and a valid Base64 key for exactly 32 random bytes. Never ask the user to paste the key into chat.
- Backup uses AES-256-GCM, integrity metadata, one-time short-lived download credentials and a local lock for processes sharing the same data volume.
- The lock is not distributed. Backup is manual, not scheduled/off-site disaster recovery; no online overwrite restore exists. On Render Free the temporary package can disappear, so the downloaded archive must be saved separately and the key held separately.
- Never describe this as durable storage, automatic backup or production RPO/RTO.

## Current workflow and next steps

1. A6c branch: `docs/a6c-portfolio-finish`.
2. Scope: README correction, architecture/dataflow, security/failure boundaries, 5–8 minute Demo script and final portfolio acceptance checklist.
3. Keep the work documentation-only; no runtime behavior changes, provider calls, paid resources, Render changes, deployment or data migration.
4. CI must pass. Then ask the user for explicit merge confirmation.
5. After merge, update roadmap/log and verify documentation links/branch status.
6. After A6c, prioritize running the Demo, interview explanation and job search over feature expansion. Revisit answer-quality evaluation 2.2.5 when real Trace data is available.

## Important product/engineering limitations

- Keyword retrieval is a lightweight token/keyword baseline, not BM25.
- RRF cannot recover evidence absent from candidate retrieval.
- Model-generated citations are not independent claim-level verification.
- Anonymous Session isolation is not verified identity, enterprise role-based access or tenant authorization.
- Provider-backed embeddings/reranking/chat may incur costs; do not run them without explicit agreement.
- Render Free local storage is ephemeral.
- Merge/CI does not prove deployment; verify Render deployment SHA and runtime configuration before making live-feature claims.
