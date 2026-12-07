# Portfolio Acceptance Checklist

Use this checklist before sharing the repository or presenting the project in an interview. A checked item should have current evidence; do not infer online behavior from merged source code.

## Repository and documentation

- [ ] README describes the current free Demo path and matches `backend/.env.example`.
- [ ] Local setup instructions have been run from a clean checkout.
- [ ] Documentation links resolve and Mermaid diagrams render.
- [ ] Optional PostgreSQL/R2 paths are clearly distinguished from the default free Demo.
- [ ] No API keys, passwords, Session tokens, encryption keys or private user documents are committed.
- [ ] Project roadmap and log reflect the merged state.

## Build and automated validation

- [ ] Backend test suite passes.
- [ ] Frontend Vitest tests pass.
- [ ] Frontend TypeScript typecheck and production build pass.
- [ ] PostgreSQL migration/integration CI jobs pass where configured in the workflow.
- [ ] Storage cutover drill/report job passes where configured.
- [ ] A6a coverage audit and A6b regression report are linked and their limitations are understood.

## Functional demo

- [ ] Demo corpus can be initialized in a fresh Session.
- [ ] TXT/PDF/DOCX/Markdown ingestion is demonstrated with non-sensitive sample files.
- [ ] Keyword retrieval works without an embedding provider.
- [ ] Vector/Hybrid behavior is demonstrated only when compatible embedding configuration and indexed vectors are available.
- [ ] Chat answer streams and displays source references.
- [ ] Multi-turn context and Session isolation are demonstrated.
- [ ] Trace detail and feedback can be inspected in an authorized admin session.
- [ ] Backup is demonstrated only when the encryption key is safely configured; backup archive and key are stored separately.

## Live deployment (separate verification)

- [ ] Record the exact Render backend/frontend deployment commit SHAs.
- [ ] Verify runtime environment variables without exposing their values.
- [ ] Verify `/health` and `/ready` behavior.
- [ ] Verify upload, retrieval, chat, citations, Trace and admin access against the live version.
- [ ] Confirm the Render Free ephemeral-storage warning is visible and understood.
- [ ] Confirm a downloaded backup is stored outside the Render instance.
- [ ] Do not state that data is durable or disaster recovery is automatic.

## Interview presentation

- [ ] Complete the 5–8 minute walkthrough in [DEMO_SCRIPT.md](DEMO_SCRIPT.md).
- [ ] Explain the ingestion → chunking → indexing → retrieval → grounded generation → citation/Trace path.
- [ ] Explain why Keyword is a baseline and why RRF does not create missing candidates.
- [ ] Explain provider failure handling and the boundary after the first SSE token.
- [ ] Explain anonymous Session isolation versus real identity/tenant authorization.
- [ ] Explain the trade-off of free local persistence versus durable managed services.
- [ ] Distinguish automated test coverage from real-provider answer-quality evaluation.
- [ ] Prepare one concrete failure/debugging story using a sanitized Trace or test case.

## Known open item

- [ ] Complete retrieval/answer-quality evaluation item 2.2.5 using real application Trace data and human scoring. Do not fabricate or substitute mocked responses for this evaluation.
