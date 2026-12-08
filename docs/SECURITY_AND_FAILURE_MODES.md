# Security Controls and Failure Modes

This is a practical engineering summary of controls implemented in the repository. It is not a security certification or a production threat-model sign-off. Verify the deployed commit and runtime configuration before assuming a control is active in a live environment.

## 1. Session boundary

- Visitors receive an anonymous Session token. The server stores a SHA-256 hash rather than the raw token.
- Session activity uses a sliding 24-hour inactivity TTL; expired sessions and associated data are cleaned in bounded batches.
- Document listing, document text, retrieval and conversation access are scoped to the authenticated Session.
- The browser keeps its anonymous token in session-scoped browser storage. This is not a user account, verified identity, role system or enterprise tenant authorization.

**Failure boundary:** loss/expiry of the Session token can make its data inaccessible. On Render Free, loss of the local SQLite file may remove the Session and its data entirely.

## 2. Upload and parsing defenses

The backend applies limits before accepting or expanding untrusted content. Implemented controls include:
- Per-file upload size limit (10 MiB).
- PDF page-count limit (500 pages).
- DOCX archive entry, expanded-size and compression-ratio limits (including 2,000 entries, 50 MiB expanded content and 200:1 ratio guard).
- Extracted text and generated chunk-count limits (including a 2-million-character extraction ceiling and 5,000-chunk ceiling).
- ZIP members are processed independently and batch results distinguish complete, partial and failed outcomes.
- Temporary upload/archive resources are closed/cleaned on error paths covered by tests.

**Failure boundary:** parser libraries and file formats still have residual attack surface. These limits do not make arbitrary uploaded files safe. Do not upload confidential or irreplaceable documents to a public demo.

## 3. API abuse controls

- Rate limits are applied to general requests and Session creation (documented implementation defaults: 60 requests/minute and 10 Session creations/minute).
- The in-process limiter is local to a process and resets on restart. It is not a distributed limiter and should not be described as production-grade DDoS protection.
- Forwarded-header trust is constrained to avoid blindly trusting arbitrary proxy headers.

## 4. Admin authentication and CSRF

- The admin console uses an authenticated HttpOnly cookie session.
- State-changing admin requests require the CSRF header and an allow-listed Origin; CSRF bootstrap/rotation is bound to the accepted origin.
- Admin session and CSRF values are not persisted in browser local storage.
- Backup download uses an additional short-lived, one-time HttpOnly cookie; the ticket is not placed in the URL or exposed to frontend JavaScript.

**Failure boundary:** the admin credential/session configuration and allow-listed origins must be securely configured in the actual runtime. A green CI run does not prove the live Render configuration is correct.

## 5. Model provider and retrieval failures

- Embedding generation is decoupled from parsing and chunk persistence. If embedding fails, documents remain available for keyword retrieval and can be reindexed later.
- Retrieval offers Keyword, Vector and Hybrid (RRF) modes. Keyword matching is a lightweight baseline, not BM25.
- Provider errors are classified (for example quota, rate limit, authentication/permission, invalid request and transient outage); retries are bounded and honor Retry-After where applicable.
- An optional fallback chat model can be configured server-side. For streaming, fallback/retry can occur only before the first content token.
- Once answer tokens have been emitted, a later provider failure cannot be silently replaced with a second complete answer; the stream reports an incomplete/error outcome.

**Failure boundary:** mock-provider tests verify application behavior, not provider uptime, live model quality, billing, rate limits or real-world network conditions. Do not commit provider keys or expose backend credentials in frontend build variables.

## 6. Backup security and consistency

The free Demo backup path is intentionally narrow:
- Requires `APP_ENV=demo`, SQLite (`DATABASE_URL` unset), `STORAGE_BACKEND=local`, and a valid Base64-encoded 32-byte `BACKUP_ENCRYPTION_KEY`.
- Database and object archive are encrypted with AES-256-GCM. The manifest records integrity metadata and a non-secret key reference, not the key itself.
- The administrator-triggered endpoint requires the admin session and CSRF protection to create a backup.
- A short-lived one-time download token is carried in an HttpOnly cookie, streamed in bounded chunks and cleaned after download/expiry.
- A local filesystem lock coordinates requests sharing the same data volume during snapshot creation; ordinary requests are paused during the exclusive snapshot window.

**Important limitations:**
- The lock is not distributed across hosts or independent filesystems.
- The backup is manual; no scheduled backup, off-site backup service, RPO/RTO guarantee or online restore is provided.
- The download package initially resides on the service's local filesystem. On Render Free it may disappear after restart/instance replacement; download it and store it elsewhere.
- Keep the encryption key separately from the backup. Losing the key makes the encrypted backup unrecoverable. Never put it in source control, browser storage or chat.
- Restore is an isolated restore operation. The application does not expose an online endpoint that overwrites the active database.

See [A5a CLI and restore guide](DEMO_BACKUP_A5A.md) and [A5b administrator download guide](DEMO_BACKUP_A5B.md) for exact operational steps.

## 7. Demo deployment boundaries

- `APP_ENV=demo`, SQLite and LocalObjectStorage are the intended free Demo profile.
- Render Free local storage is ephemeral; liveness/readiness checks do not guarantee persistence.
- The optional PostgreSQL/R2 implementation and production setup documents are extension paths, not prerequisites for the free Demo.
- No live deployment, environment-variable change or production data migration is implied by a source merge or CI success.

## 8. What the automated tests do not prove

- Frontend tests use Vitest/Testing Library with jsdom; they are not full real-browser Playwright tests.
- End-to-end backend flows use temporary local data and mocked model streams; they do not measure live LLM/embedding quality.
- SSE network disconnects, reverse-proxy buffering/timeouts and all browser cancellation cases are not comprehensively validated.
- Trace answer-quality evaluation item 2.2.5 still requires real application traces and human scoring.
- The test suite is behavior-oriented; the project does not claim exhaustive route/branch coverage or a measured line-coverage percentage.

References: [A6a test coverage audit](A6A_TEST_COVERAGE_AUDIT.md), [A6b regression report](A6B_REGRESSION_REPORT.md).
