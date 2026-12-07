# Enterprise Knowledge Agent

An enterprise knowledge-base RAG assistant built with React, TypeScript and FastAPI. It demonstrates the full application path from document ingestion and indexing to hybrid retrieval, grounded streaming answers, citations, session isolation, observability and secure Demo backup.

> **Free Demo profile:** SQLite + local filesystem object storage. Render Free filesystems are ephemeral. This is a portfolio/demo deployment, not a durable production service. Do not upload confidential or irreplaceable documents.

## At a glance

- **Frontend:** React 18, TypeScript, Vite
- **Backend:** Python 3.12, FastAPI
- **Document ingestion:** PDF, DOCX, TXT, Markdown; ZIP batch import
- **Chunking:** overlapping chunks with paragraph/sentence boundary preference
- **Retrieval:** Keyword, Vector and Hybrid (Reciprocal Rank Fusion)
- **Optional ranking:** provider-backed reranking
- **Generation:** OpenAI-compatible Chat Completions API with SSE streaming
- **Persistence (free Demo):** SQLite + LocalObjectStorage
- **Operations:** anonymous Session isolation, conversation history, Trace diagnostics, feedback, admin monitoring and manual encrypted backup

## Main capabilities

1. Upload and parse documents; inspect document/chunk/index status.
2. Split extracted text into overlapping chunks and optionally generate embeddings.
3. Compare Keyword, Vector and Hybrid retrieval; optionally rerank candidates.
4. Stream grounded answers with source references and multi-turn conversation context.
5. Isolate documents and conversations by anonymous Session.
6. Inspect request-level Trace information, retrieval/model diagnostics and feedback in the admin console.
7. Initialize the six version-controlled Demo corpus documents in a Session.
8. Create a manually downloaded encrypted Demo backup when the runtime key is configured; restore only into an isolated target.

## Architecture and engineering notes

See [System Architecture](docs/ARCHITECTURE.md) for component, ingestion and query-flow diagrams.

Key implementation choices:
- Parsing/chunk persistence is decoupled from embedding generation. If embeddings are unavailable, parsed content remains usable through Keyword retrieval.
- Hybrid retrieval combines independent Keyword and Vector rankings using RRF.
- Provider errors are classified and handled with bounded retries and optional server-side fallback. Streaming fallback is only possible before the first content token.
- Trace and feedback are part of the application workflow, not just console logs.
- The admin backup path uses AES-256-GCM encrypted artifacts, one-time download credentials and a local snapshot lock; it is manual, not scheduled disaster recovery.

See [Security Controls and Failure Modes](docs/SECURITY_AND_FAILURE_MODES.md) for control details and explicit limitations.

## Run locally

### 1. Backend

Python 3.12 is recommended.

```bash
cd backend
python -m venv .venv
# macOS / Linux
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1

pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` only if you want to configure provider-backed embeddings, reranking or chat. The variables in `backend/.env.example` are optional provider settings; calls to external providers may incur charges. Never commit real keys.

Start the API from the `backend` directory:

```bash
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

The free Demo profile uses `APP_ENV=demo`, leaves `DATABASE_URL` unset and uses `STORAGE_BACKEND=local`. These are already represented in `.env.example`. SQLite is selected when `DATABASE_URL` is unset. Do not set PostgreSQL/R2 selectors for this free Demo profile.

### 2. Frontend

In another terminal:

```bash
cd frontend
npm install
npm run dev
```

Open the Vite development URL (normally http://localhost:5173). The Vite development proxy forwards API requests to the local backend.

### 3. Automated checks

Backend tests:

```bash
cd backend
python -m pytest -q
```

Frontend tests, typecheck and production build:

```bash
cd frontend
npm test -- --run
npm run build
```

The GitHub Actions workflow also runs database migration/integration checks and the storage cutover drill/report where configured. See [A6a Test Coverage Audit](docs/A6A_TEST_COVERAGE_AUDIT.md) and [A6b Regression Report](docs/A6B_REGRESSION_REPORT.md) for the tested flows and boundaries.

## Provider configuration

Provider settings are optional and independently configured in `backend/.env.example`:

| Purpose | Environment variables | Example in repository |
|---|---|---|
| Embeddings | `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `EMBEDDING_MODEL` | DashScope-compatible endpoint, `text-embedding-v1` |
| Reranking | `RERANK_API_KEY`, `RERANK_BASE_URL`, `RERANK_MODEL` | Cohere-compatible rerank endpoint |
| Chat | `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` | OpenAI-compatible chat endpoint |

The API key names describe compatibility interfaces; they do not mean a provider is bundled or free. External model/embedding/reranking calls can incur charges. Unit and end-to-end tests use mocks and do not require live provider credentials. Without an available embedding provider, Keyword retrieval remains usable. Chat generation requires a configured chat provider.

## Free Demo storage and backup

The intended zero-cost Demo profile is:

- `APP_ENV=demo`
- `DATABASE_URL` unset → SQLite
- `STORAGE_BACKEND=local` → LocalObjectStorage

The repository retains optional PostgreSQL/R2 adapters and production setup/migration documentation as future extension paths. They are **not** required by the free Demo profile.

**Render Free uses ephemeral local storage.** A restart, redeploy or instance replacement may remove the SQLite database, uploaded files, Sessions, conversations and Trace records. The six version-controlled sample documents can be reinitialized, but prior user uploads and conversation history cannot be reconstructed from those fixtures.

The encrypted backup feature is manual. It requires a separately configured Base64 key containing exactly 32 random bytes. Keep the key separately from the downloaded archive. Download the archive off the service and store it on another device/location. There is no scheduled backup, cloud backup or online overwrite restore.

Detailed guides:
- [Demo runtime profile](docs/DEMO_RUNTIME_A2.md)
- [Demo corpus initialization](docs/DEMO_CORPUS_A3.md)
- [A5a encrypted backup CLI and isolated restore](docs/DEMO_BACKUP_A5A.md)
- [A5b administrator backup download](docs/DEMO_BACKUP_A5B.md)

## Retrieval evaluation

The repository contains a versioned B2 retrieval evaluation dataset and recorded Keyword/Vector/Hybrid results in [Project Roadmap](docs/PROJECT_ROADMAP.md). These are controlled offline retrieval experiments over a small sample corpus, not a production benchmark and not an evaluation of live answer faithfulness.

Real answer-quality evaluation item **2.2.5** remains open until real application Trace records are collected and scored by a human reviewer. Mocked model output must not be presented as real answer-quality evidence.

## Portfolio walkthrough

- [5–8 minute Demo Script](docs/DEMO_SCRIPT.md)
- [Portfolio Acceptance Checklist](docs/PORTFOLIO_ACCEPTANCE_CHECKLIST.md)
- [System Architecture](docs/ARCHITECTURE.md)
- [Security Controls and Failure Modes](docs/SECURITY_AND_FAILURE_MODES.md)

## Known limitations and honest boundaries

- Keyword retrieval is a lightweight token/keyword baseline, not BM25 or production-grade Chinese full-text search.
- Vector/Hybrid quality depends on compatible embeddings and indexed vectors.
- RRF cannot recover evidence that was never retrieved.
- Model-generated citations are source references, not independent verification that every claim is supported.
- Anonymous Session isolation is not enterprise identity, role-based access control or tenant authorization.
- Frontend automated tests use Vitest/Testing Library and jsdom; they are not full real-browser Playwright tests.
- Backend end-to-end tests use temporary local data and mocked model streams; they do not validate live provider quality or uptime.
- SSE disconnect/proxy timeout/browser cancellation behavior is not comprehensively covered.
- Render Free storage is ephemeral; the manual backup is not automatic disaster recovery.
- A merge or green CI run does not prove that a particular commit has been deployed to Render. Verify the deployed SHA and runtime configuration before claiming a live feature is available.

## Project progress

The authoritative backlog/status is [Project Roadmap](docs/PROJECT_ROADMAP.md), and the chronological record is [Project Log](docs/PROJECT_LOG.md). The A6b automated regression phase is complete. A6c packages the architecture, security and portfolio walkthrough documentation. Real Trace answer-quality evaluation 2.2.5 remains a separate follow-up.
