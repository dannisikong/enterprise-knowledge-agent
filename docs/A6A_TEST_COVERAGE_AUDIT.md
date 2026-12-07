# A6a — Automated Test Coverage Audit

## Purpose and boundaries

This audit records the existing automated-test coverage relevant to the free Demo profile and closes a small set of concrete gaps around the A5b administrator backup workflow.

- Tests use temporary directories, in-memory fixtures, and mocked provider calls.
- No live LLM, embedding, reranker, Cloudflare, Neon, or other paid provider is called.
- No production data, Render configuration, environment variables, or deployment is changed.
- This is a behavior-oriented coverage map, not a claim of a measured line-coverage percentage.

## Existing coverage reviewed

| Area | Existing automated coverage | A6a assessment |
| --- | --- | --- |
| Session lifecycle | Token hashing, authenticated expiry refresh, expired-session cleanup, creation rate limiting, and forwarded-header trust boundary | Core security/lifecycle cases covered |
| Session data isolation | Document listing, document text access, retrieval isolation, and legacy records without a session | Core isolation cases covered |
| Upload and parsing | Valid TXT/DOCX, size and extracted-text limits, chunk limits, PDF page limits, malformed DOCX, DOCX expansion limits, embedding failure fallback | Strong targeted security coverage; ZIP behavior is separately covered by `test_zip_document_upload.py` |
| Retrieval | Keyword scoring and reciprocal-rank fusion unit behavior; broader retrieval evaluation tests also exist | Unit behavior covered; real answer quality evaluation still requires real traces and human review |
| Demo runtime and storage health | SQLite/local storage selection, rejection of cloud selectors in Demo, readiness/status behavior, no implicit recovery | Core free-Demo guardrails covered |
| Encrypted backup/restore | SQLite + local-object round trip, empty object storage, wrong key, tampering, manifest/path validation, no-overwrite restore, failure cleanup | Core backup integrity and isolation covered |
| Admin backup download | Admin authentication, CSRF, HttpOnly one-time cookie, successful ZIP download, one-time token use, request gate and lock timeout | Happy path and key security controls covered; generation/package failure cleanup and expired-token behavior were missing |
| Admin backup UI | Successful backup/download initiation and storage/key safety messaging | Error rendering and duplicate-submit prevention were missing |

## A6a additions

### Backend

Added `backend/tests/test_admin_backup_failures.py`:

1. If encrypted snapshot generation fails, the temporary token directory is removed.
2. If ZIP packaging fails, the temporary token directory is removed.
3. An expired download token is rejected and its temporary directory is removed.

These tests exercise cleanup paths without contacting external services.

### Frontend

Added `frontend/src/admin/BackupPanel.test.tsx`:

1. A backup API failure is shown to the administrator and does not trigger a download.
2. The action is disabled while generation is pending, preventing duplicate backup requests; a successful completion starts exactly one download.

## CI validation

The repository CI workflow remains the authoritative automated gate:

- Backend: full pytest suite, PostgreSQL Alembic migration, and PostgreSQL integration/backup/restore-drill tests.
- Frontend: Vitest, TypeScript project build/typecheck, and Vite production build.
- Storage cutover drill report: generated and uploaded as a workflow artifact.

Initial PR validation completed successfully: [GitHub Actions run #293](https://github.com/dannisikong/enterprise-knowledge-agent/actions/runs/47785689223). Backend tests, PostgreSQL migration and integration tests, frontend tests/build, and the storage cutover drill report all completed with success. The PR's latest commit is revalidated by CI separately.

## Known limits / follow-up

- The current frontend suite is component-level Vitest/Testing Library coverage; it is not a real-browser Playwright end-to-end suite.
- The local backup lock coordinates processes sharing the same local data volume only; it is not a distributed lock across hosts.
- Automated restore tests validate isolated restore, not online replacement of a running Demo instance.
- Answer-quality evaluation item 2.2.5 remains separate: it must use real application traces and human scoring. No synthetic result should be represented as a real evaluation.
- This A6a audit does not claim every API route or every parser/provider failure branch is exhaustively tested. Additional gaps found during CI or review should be handled as focused follow-up changes rather than expanding this PR without evidence.
