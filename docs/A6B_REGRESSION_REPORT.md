# A6b — End-to-End Regression Report

> Status: review baseline; final workflow run results are recorded in the PR/CI after this report is added. This report describes automated coverage, not production acceptance.

## 1. Purpose and scope

A6b consolidates the end-to-end coverage added in PR #56 (backend API flow) and PR #57 (frontend user flow), and cross-checks it against the A6a backup failure-path audit.

The objective is to document which user journeys are exercised together, distinguish API-level integration tests from browser-level tests, and make the remaining validation boundaries explicit. It is not a new feature phase and does not duplicate existing tests solely to increase test count.

## 2. Regression coverage map

| Journey / boundary | Automated coverage | Test layer | Notes |
| --- | --- | --- | --- |
| TXT upload → document listing → keyword retrieval | test_document_to_grounded_conversation_trace_and_feedback_flow | FastAPI TestClient | Uses temporary SQLite/local object storage |
| Retrieved evidence → streamed answer → persisted messages and citations | Same backend flow test | API integration | LLM stream is mocked; asserts retrieved policy context reaches the stream adapter |
| Answer → Trace list/detail → user feedback | Same backend flow test | API integration | Verifies source document linkage and feedback persistence |
| ZIP batch import → searchable documents | test_zip_imported_documents_are_searchable_and_session_isolated | API integration | Uses an in-memory ZIP payload |
| Session isolation for documents and search | Same ZIP/session test | API integration | Verifies a second session cannot see the owner's imported documents or search results |
| Frontend upload success → parsed/chunk feedback → refreshed list | uploads a document, refreshes the list, and reports the parsed result | Vitest + Testing Library | API responses are mocked |
| Frontend upload failure → input reset → retry availability | shows a useful upload error and allows the user to retry | Vitest + Testing Library | Exercises user-visible failure handling |
| Frontend SSE answer → citation marker → evidence expansion | streams an answer, renders citations, and expands the referenced evidence | Vitest + Testing Library | Uses an in-memory ReadableStream; not a real network connection |
| Admin backup generation/package failure cleanup | A6a backup failure tests | Backend unit/service tests | Temporary filesystem; no real backup target |
| Expired one-time backup download token cleanup | A6a backup failure tests | Backend unit/service tests | Verifies expired token cannot claim an artifact |
| Admin backup UI failure/loading/duplicate-submit behavior | A6a BackupPanel tests | Vitest + Testing Library | Admin API is mocked |

## 3. Coverage decisions and gaps

### Covered by existing tests

- The backend integration test exercises a coherent document-to-answer-to-observability journey rather than isolated service calls.
- ZIP import and session-level document/search isolation are checked through HTTP endpoints.
- The frontend tests cover upload success and failure states, plus a streamed answer with source evidence disclosure.
- Backup error cleanup and the admin UI's pending/error behavior are covered by the A6a tests.

### Not claimed / remaining boundaries

- **No real LLM or embedding evaluation:** model streaming is mocked in the backend journey and API responses are mocked in frontend tests. These tests validate application orchestration, not answer quality or provider behavior.
- **No real browser E2E:** frontend tests run in Vitest/jsdom with Testing Library. They do not validate an actual browser engine, deployed frontend, mobile browser, or live cross-origin cookie/SSE behavior.
- **No live Render persistence guarantee:** temporary test storage does not prove persistence across Render Free restarts. The current Demo profile explicitly accepts ephemeral local storage.
- **No real backup disaster-recovery claim:** backup tests exercise local temporary data and isolated restore/security behavior; they do not validate an external backup destination, scheduled backup, or production recovery objectives.
- **No answer-quality sign-off:** evaluation item 2.2.5 still requires real Trace samples and human assessment. Mocked end-to-end tests cannot substitute for this.
- **SSE transport resilience:** the existing tests cover a successful stream and application-level result handling. They do not claim resilience against every network disconnect, proxy timeout, or browser cancellation scenario.

### Why this phase does not add duplicate tests

The A6b-1 and A6b-2 additions already cover the highest-value cross-layer journeys in the agreed free Demo scope. A6a separately covers backup failure handling. The audit did not identify a sufficiently grounded, non-duplicative regression assertion to add without inventing product behavior or expanding scope. The deliverable is therefore a traceable coverage map and explicit boundary report; if CI or subsequent review exposes a concrete defect, it should be addressed in a focused follow-up.

## 4. Test environment and cost boundary

- Backend integration tests use temporary directories, temporary SQLite databases, local object storage, and mocked LLM streaming.
- Frontend tests use Vitest/jsdom, Testing Library, mocked API functions, and in-memory streams.
- No production data, Render configuration, deployment, paid resource, Cloudflare R2, Neon PostgreSQL instance, live LLM API, or live embedding API is used by these A6b tests.
- PostgreSQL migration/integration checks remain part of the repository CI workflow where configured; their CI result is reported by the workflow run, not inferred from the local SQLite tests.

## 5. CI acceptance record

The PR's GitHub Actions run is the source of truth for the final status. Record the exact run URL and final job outcomes in the PR review/merge record. Do not infer aggregate test counts from the individual A6b test files; the workflow includes the repository's broader test suite.

| Check | Required result |
| --- | --- |
| Backend test suite | Success |
| Frontend tests | Success |
| Frontend typecheck/build | Success |
| PostgreSQL migration/integration jobs (when present in workflow) | Success |
| Storage cutover drill/report (when present in workflow) | Success |

## 6. Conclusion

A6b establishes a meaningful automated regression baseline for the free Demo's document ingestion, retrieval, grounded conversation, citations, Trace/feedback, session isolation, frontend upload/chat interaction, and administrator backup failure handling.

It is a maintainable integration-test baseline, not a claim of complete test coverage, real-browser E2E, live provider correctness, persistent hosting storage, or production disaster recovery.
