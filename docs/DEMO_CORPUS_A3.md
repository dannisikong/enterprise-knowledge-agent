# Demo Corpus Initialization (A3)

## Purpose

The Demo can rebuild its six version-controlled B2 Markdown fixtures after ephemeral Render Free storage is lost. Initialization is explicitly triggered by the current authenticated session; it is not run on every request.

## Behavior

- Reuses the six files in `backend/evaluation/b2/documents/`.
- Stores a stable fixture key per session in `demo_seed_documents`; uploaded documents with identical filenames are never treated as fixtures.
- Repeated initialization is idempotent.
- A deleted fixture document, missing source object, or missing chunk rows can be restored on the next explicit initialization.
- The six fixtures are isolated per session.
- The operation does not call Embedding, LLM, Reranker, or any external provider. New/rebuilt chunks have `embedding_status=pending` and are available to keyword retrieval.
- If the database and session are both lost, a new session can initialize a fresh corpus. This does not restore old conversations, session tokens, user uploads, or traces.

## API

`POST /demo/corpus/initialize` requires the normal `X-Session-Token` header and restores the six fixtures for that session.

## Storage limitations

The fixtures are recoverable because their source files are version-controlled. User uploads and SQLite/session data on Render Free remain ephemeral and may be lost after restart, redeploy, or instance replacement. This feature is not a persistence or backup solution.
