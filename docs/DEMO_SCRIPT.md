# Portfolio Demo Script (5–8 minutes)

## Before the interview

1. Verify the exact deployed commit before presenting features as live. Repository merge and CI success do not prove Render deployment.
2. Confirm the Demo is using `APP_ENV=demo`, SQLite and LocalObjectStorage. Do not assume data survives a restart.
3. If the live environment is unavailable, use a local run or recorded screenshots and clearly label it.
4. Prepare non-confidential sample documents only. The six version-controlled Demo corpus files can be initialized from the document area.
5. Do not expose API keys, admin passwords, Session tokens or backup encryption keys while screen sharing.

## Walkthrough

### 0:00–0:45 — Problem and design goal

“企业内部知识通常分散在制度、员工手册和流程文档中。这个项目实现一个可追溯的知识库问答 Agent：用户上传资料，系统解析和索引，再基于检索证据生成答案，并把检索与生成过程记录下来，便于排查和评估。”

Emphasize the engineering goal: not merely calling an LLM, but connecting ingestion, retrieval, grounded generation, Session isolation, observability and failure handling.

### 0:45–1:45 — Document ingestion

- Open the knowledge-base area.
- Initialize the built-in Demo corpus or upload a harmless TXT/PDF/DOCX sample.
- Show parse/chunk status and document list.
- Explain chunking and why embedding failure does not discard successfully parsed content.

### 1:45–2:45 — Retrieval and grounded answer

- Ask a question whose answer is explicitly present in a sample policy.
- Show the retrieval mode (Keyword, Vector or Hybrid) and retrieved source evidence.
- Explain that Hybrid combines independent rankings with RRF; optional reranking is provider-backed.
- Point out that the answer includes source references. Be clear that model-generated citations are not an independent formal guarantee of factual support.

### 2:45–3:45 — Multi-turn conversation and isolation

- Ask a follow-up question to demonstrate conversation context.
- If time permits, open a separate browser/private session and show that its documents/search scope is isolated.
- Explain that the token is anonymous Session access, not enterprise identity or a full tenant authorization system.

### 3:45–4:45 — Trace and feedback

- Open the admin console using a preconfigured authorized account.
- Show monitoring, Trace list/detail and a feedback record if sample data is available.
- Explain how request status, retrieval/model timing, source metadata and failure diagnostics help investigate poor answers.
- Do not expose private document contents or credentials during the demo.

### 4:45–5:45 — Backup and operational safety

- Show the encrypted backup panel only if the runtime has its required key configured.
- Explain AES-256-GCM encryption, separate key custody, one-time download token and the local snapshot lock.
- State clearly: this is a manual backup, not scheduled disaster recovery; Render Free storage is ephemeral; download and separately store the archive; restore is isolated, not an online overwrite.

### 5:45–6:45 — Engineering evidence

- Show the architecture diagram and RAG dataflow.
- Show the A6b regression report and test workflow result.
- Distinguish API-level backend E2E and jsdom frontend interaction tests from real-browser E2E and live-provider quality evaluation.
- Mention B2 retrieval evaluation as a small controlled benchmark, not a production benchmark.

### 6:45–7:30 — Trade-offs and next steps

“当前优先保证免费 Demo 可运行和核心流程可验证，因此默认 SQLite + 本地对象存储。代价是 Render Free 不保证持久化。PostgreSQL/R2 适配器作为后续扩展路径保留，但不是当前 Demo 的免费运行依赖。”

Close with the known next step: collect real Trace records and perform human answer-quality scoring (item 2.2.5); verify live deployment separately before making online claims.

## Short fallback (if the demo environment is down)

1. Open README and architecture diagram.
2. Show a short, sanitized recording or screenshots prepared locally.
3. Show test coverage and regression report.
4. Explain Render Free cold starts/ephemeral storage honestly.
5. Do not claim a live feature is working if it has not been verified.
