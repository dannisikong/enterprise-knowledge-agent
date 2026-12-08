# System Architecture

> Scope: repository-verified architecture for the free portfolio Demo. This document describes the current implementation, not a claim that every optional provider is configured in the deployed service.

## 1. System overview

```mermaid
flowchart LR
  U[Browser user] --> FE[React 18 + TypeScript]
  FE -->|HTTP / SSE| API[FastAPI]
  API --> S[Anonymous Session and access boundary]
  API --> ING[Document ingestion]
  ING --> PARSE[PDF / DOCX / TXT / Markdown parsing]
  PARSE --> CHUNK[Chunking]
  CHUNK --> DB[(SQLite)]
  CHUNK --> EMB[Optional embedding provider]
  EMB --> DB
  API --> RET[Keyword / Vector / Hybrid retrieval]
  DB --> RET
  RET --> RR[Optional reranker]
  RR --> CTX[Grounded prompt context]
  CTX --> LLM[Configured chat provider]
  LLM -->|SSE tokens| FE
  API --> TRACE[Conversation, citations, Trace and feedback]
  TRACE --> DB
  API --> OBJ[(LocalObjectStorage)]
  ADMIN[Admin console] --> API
```

The browser application is a React/Vite SPA. The API is a FastAPI service. The browser communicates with the backend over HTTP; chat responses can be streamed using Server-Sent Events (SSE).

## 2. Document ingestion and indexing

```mermaid
flowchart TD
  A[Upload PDF / DOCX / TXT / Markdown or ZIP] --> B[Validate file and archive limits]
  B --> C[Extract text]
  C --> D[Split into overlapping chunks]
  D --> E[Persist document, chunks and source object]
  E --> F{Embedding configured?}
  F -->|Yes| G[Generate and validate vectors]
  F -->|No or provider failure| H[Keep keyword-searchable; embedding pending/failed]
  G --> I[Persist vectors and index state]
  H --> I
```

- The default chunking configuration is approximately 800 characters with 120 characters of overlap; boundaries prefer paragraph/sentence boundaries where possible.
- Supported document formats include PDF, DOCX, TXT and Markdown. ZIP import processes supported members independently; a bad member need not invalidate valid siblings.
- Embeddings are optional. If embedding generation is unavailable or fails, parsed content remains available for keyword retrieval and can be reindexed later.
- The repository Demo corpus initializer can restore the six version-controlled sample documents for a new/current Session. It does not recover previous user uploads or lost sessions.

## 3. Query and answer flow

```mermaid
sequenceDiagram
  participant B as Browser
  participant A as FastAPI
  participant R as Retrieval
  participant D as SQLite / local objects
  participant M as Model provider
  B->>A: Question + Session token
  A->>R: Query + retrieval mode + top K
  R->>D: Search current Session's documents/chunks
  D-->>R: Candidate chunks
  R->>R: Keyword / Vector / Hybrid RRF
  opt Reranker configured and requested
    R->>M: Rerank candidates
    M-->>R: Reordered candidates
  end
  R-->>A: Evidence chunks and metadata
  A->>M: Grounded prompt with retrieved context
  M-->>A: Streamed answer fragments
  A-->>B: SSE sources, token, done/error events
  A->>D: Persist conversation, citations and Trace
  B->>A: Optional feedback
  A->>D: Persist feedback
```

Retrieval modes:
- **Keyword:** lightweight token-presence/keyword baseline; it is not BM25.
- **Vector:** cosine similarity over stored embeddings.
- **Hybrid:** combines keyword and vector rankings with Reciprocal Rank Fusion (RRF).
- **Reranking:** optional provider-backed reranking of retrieved candidates.

The answer prompt asks the model to ground responses in retrieved evidence and cite source IDs. Citations are displayed with source metadata, but generated citations are not an independent proof that every answer claim is supported.

## 4. Persistence boundaries

| Data | Free Demo default |
|---|---|
| Sessions, documents, chunks, messages, citations, Trace and feedback metadata | SQLite |
| Original uploaded files and local object payloads | LocalObjectStorage filesystem |
| Embeddings | Stored with the relevant chunk/index data in SQLite |
| Demo sample corpus | Version-controlled Markdown fixtures, imported into a Session on explicit initialization |
| Encrypted backup download package | Temporary local data directory until downloaded |

The free Demo selects SQLite when `DATABASE_URL` is unset and local object storage when `STORAGE_BACKEND=local` (the default). Do not configure PostgreSQL or R2 for this profile.

**Render Free warning:** the service filesystem is ephemeral. A restart, redeploy or instance replacement may lose the SQLite database, uploaded objects, sessions, conversations and Trace data. The sample corpus can be reinitialized, but this does not reconstruct user data. Downloaded encrypted backups must be copied to a separate device/storage location; a backup left only on the service is not durable.

The repository retains optional PostgreSQL/R2 adapters and production-oriented migration/runbook material as extension paths. They are not required by, nor part of, the free Demo runtime profile.

## 5. Operational components

- **Session isolation:** anonymous session token boundary for visitor-owned documents and conversations; it is not enterprise identity, tenant authorization or verified user authentication.
- **Trace and feedback:** request-level retrieval/model diagnostics, answer/source context and user feedback support debugging and later quality review.
- **Admin console:** authenticated administrative monitoring and Trace inspection, plus manual encrypted Demo backup where its runtime prerequisites are met.
- **Health endpoints:** liveness and readiness are distinct; readiness of local storage does not imply durable storage.
- **Resilience:** model provider failures are classified; bounded retry/fallback behavior is used where configured. Streaming fallback is only possible before the first content token; a failure after output starts cannot transparently replace already-sent output.

## 6. Related documentation

- [Demo runtime profile](DEMO_RUNTIME_A2.md)
- [Demo corpus initialization](DEMO_CORPUS_A3.md)
- [Encrypted backup CLI and isolated restore](DEMO_BACKUP_A5A.md)
- [Administrator backup download](DEMO_BACKUP_A5B.md)
- [Security and failure modes](SECURITY_AND_FAILURE_MODES.md)
- [Automated test coverage audit](A6A_TEST_COVERAGE_AUDIT.md)
- [End-to-end regression report](A6B_REGRESSION_REPORT.md)
- [Project roadmap](PROJECT_ROADMAP.md)
