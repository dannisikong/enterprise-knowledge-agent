# Enterprise Knowledge Agent — Project Context

> Last verified: 2026-11-28 (Asia/Taipei)  
> Purpose: durable handover document for continuing work across ChatGPT conversations.  
> Rule: distinguish verified repository facts, user-reported deployment state, and pending verification. Never infer a deployment from a merge or CI pass.

## Current status — verified 2026-12-01 (includes 2026-11-30 delivery; supersedes older status sections)

### Main branch and delivery state

- Latest `main` HEAD at this check: `071bc5b62a8442d2feabc38d4f83e450a7bf3247`. The latest application merge is PR #25; the two commits after it update project documentation.
- PRs #16–#25 are merged. PR #26, “feat(admin): improve mobile admin experience and tests”, is open as of 2026-12-01 and is not merged.
- PR #21 established `docs/PROJECT_ROADMAP.md` as the backlog/status source of truth and `docs/PROJECT_LOG.md` as the project progress log. This context file and `CHANGELOG.md` remain the cross-conversation handover and concise milestone record.
- Successful main-branch CI runs were verified for the merged work: #16 `46358486558`; #17 `46360216555`; #18 `46373131979`; #19 `46374856603`; #20 `46377264280`; #21 `46378337050`; #22 `46409729922`; #23 `46414337185`; #24 `46418333049`; #25 `46419816898`. These establish repository CI success, not deployment.
- Some intermediate PR commits had failed checks during development; later corrected/final checks and the merged-main CI runs succeeded. Do not characterize the intermediate failures as the final merged state.
- PR #26's latest CI run on 2026-12-01, `46559530392`, completed successfully. This is a PR check only; #26 remains open.
- No Render deployment SHA or online acceptance of PR #16–#25 was verified in this check. Earlier explicit instruction remains: do not deploy or change Render configuration without separate user approval.

### 2026-11-30 merged delivery — repository-verified

**Model and document resilience (PR #16–#19)**
- **#16 — model resilience and fallback:** normalized provider error categories (quota, rate limit, auth/permission, invalid request, transient outage); bounded retries and Retry-After handling; optional backend-environment-variable fallback model for streaming and non-streaming calls. Streaming can switch/retry only before the first content token; after output begins it returns an explicit incomplete-response error. Fallback credentials remain backend-only. No Render variables were changed.
- **#17 — upload/embedding decoupling:** parsed document text and chunks remain saved when embedding generation fails; document remains usable for keyword retrieval and later reindexing; vector count/dimension validation added; upload UI explains the fallback.
- **#18 — embedding status and recovery:** persistent per-document states pending/indexing/indexed/failed, safe error detail in document list, upload/reindex state transitions, successful retry clears old errors, and legacy SQLite backfill/migration.
- **#19 — ZIP partial-failure handling:** each supported archive member is processed independently; a corrupt or failing member does not block valid siblings; batch result distinguishes completed/partial_success/failed; unexpected errors are sanitized and temporary uploads are closed deterministically.

**Trace recovery diagnostics (PR #20)**
- Added backward-compatible `diagnostics_json` with SQLite migration; captures failure stage, provider category, retry count, fallback usage, recovery action/outcome, and bounded model diagnostic events.
- Streaming and non-streaming model calls emit safe retry/fallback lifecycle events; chat and conversation traces persist diagnostics.
- PR description reports 113 backend tests passed and frontend typecheck/build passed. No deployment or environment changes.

**Project documentation (PR #21)**
- Added `docs/PROJECT_ROADMAP.md` as the single source of truth for backlog, priorities, phases, status definitions, and maintenance rules.
- Added `docs/PROJECT_LOG.md` with the 2026-11-30 project snapshot, architecture decisions, risks, and next step.
- The roadmap/log explicitly distinguish merged code from deployment and online acceptance.

**Admin console (PR #22–#25)**
- **#22 — C1 secure admin login and shell:** separate `/admin` entry while preserving `/`; authenticated responsive shell; HttpOnly cookie-based session; CSRF bootstrap/rotation bound to exact allow-listed Origin; admin API calls protected by cookie and `X-Admin-CSRF`. Credentials/CSRF are not persisted in browser storage.
- **#23 — C2 monitoring dashboard:** 7/30/90-day range, manual refresh, request totals, success/error/no-answer rates, daily trend, status breakdown, average total/retrieval/model latency, feedback counts, and loading/empty/error/expired-session states.
- **#24 — C3 searchable Trace list:** 20-item pagination, question search, status and date filters, request/latency/retrieval/model/feedback/error metadata, navigation and responsive states.
- **#25 — C4 Trace diagnostics detail:** per-Trace detail view; decoded diagnostics with safe defaults for malformed/legacy data; request metadata, timing, model/retrieval settings, question/answer, failure classification, retry/fallback events, retrieved chunk metadata, answer sources, and feedback. It clearly indicates when chunk text was not captured; no new trace collection fields were introduced.

### Current admin phase and next actions

- C1–C4 are merged into `main` (repository-verified); this does not establish they are deployed or online-accepted.
- C5 is represented by open PR #26: mobile admin navigation/layout improvements plus Vitest/jsdom interaction tests for navigation/logout, dashboard period switching, and Trace selection. Its latest PR CI run `46559530392` succeeded on 2026-12-01. Wait for review and explicit merge approval; do not merge or deploy automatically.
- Reconcile the roadmap's stage E and F rows with the newer delivery/evaluation evidence in a separately authorized documentation pass; the roadmap currently contains older PR #15–#20 deployment wording and says Vector/Hybrid B2 reports remain outstanding, which conflicts with later project records. Do not silently change files outside the authorized archive scope.
- After C5: verify admin flows and mobile usability against the deployed version only after deployment is separately authorized; address durable storage/backup before relying on Render's ephemeral `/tmp/knowledge-data`; then resume answer-quality evaluation using Trace and feedback.
- **Deployment boundary:** PR merge and green CI are repository evidence only. Render deployment SHA, environment variables, and live admin acceptance remain unverified.
- **Archive scope for this update:** only `docs/PROJECT_CONTEXT.md` and `docs/CHANGELOG.md` are updated. No application code, workflows, configuration, secrets, branch protection, Render settings, or deployment were changed.

---

## Current status — verified 2026-11-28 (supersedes historical next-action notes)

### Repository state and recent delivery

- Latest `main` HEAD at this check: `0101185aaef729b218d2e6611aa6f5968e73cf97`, merge commit for PR #9 (`fix: improve mobile navigation and H5 layout`). No newer commit was present on `main` at the time of this check.
- PR #7 (backend conversation persistence and streaming chat), PR #8 (conversation-based chat UI), and PR #9 (mobile navigation / H5 layout) are merged into `main`. Their corresponding main commits are `3d111443c6e85670202fb78ec43ebed6e0ddba91`, `d19a513e21c5ff301dea8a62dd7a2702a762b82d`, and `0101185aaef729b218d2e6611aa6f5968e73cf97`.
- User-confirmed product state on 2026-11-27: PC chat page and chat interaction worked; H5 layout/navigation interaction was also confirmed usable after the mobile drawer adaptation. This is user-confirmed runtime behavior, not independent production deployment verification.
- Repository CI runs for the merged backend conversation work, chat UI, and H5 navigation commits all completed successfully: `45994164898`, `45997225402`, and `46003015497`; corresponding PR CI runs `45993209235`, `45994624916`, and `46000857292` also succeeded.
- PR #10, “feat: add rolling conversation summary memory”, is currently open (not merged). It is four commits ahead of `main`, changes only backend conversation/context services and conversation tests, and proposes incrementally summarizing older messages while retaining the latest six raw messages. Its PR CI run `46009069984` completed successfully. Do not describe this summary-memory enhancement as merged or deployed.
- The current PR inventory includes open PR #10; PRs #1–#9 are closed. This supersedes earlier historical statements that no PR was open.
- The current-main CI run `46003015497` for `0101185` completed successfully. This does not establish Render deployment state.

### Conversation feature status

- **Repository-verified / merged:** backend conversation persistence, session-scoped conversation APIs, bounded conversation context in grounded prompts, streaming chat, conversation-based chat UI, conversation history, per-message sources, and responsive/mobile navigation changes are on `main`.
- **User-confirmed:** PC chat interaction and H5 navigation/layout were exercised and confirmed working in the 2026-11-27 conversation.
- **Pending PR review/merge:** rolling conversation summary memory is proposed in PR #10; latest-six-message retention and summary fallback are PR-described behavior, not yet part of `main`.
- **Still to validate:** multi-turn follow-up quality across long conversations; whether summary memory preserves critical facts when PR #10 is merged; new-conversation and cross-session isolation; page-refresh/history restoration; per-turn citation correctness; streaming stop/error recovery.
- **Deployment boundary:** PR merges and green CI do not prove that Render is running these commits. No Render deployment SHA was independently verified in this archive check.

### Updated next actions

1. Review PR #10's implementation and test coverage; merge only through the normal explicit approval process. Do not include its proposed summary-memory feature in the current-main capability list until merged.
2. Run focused multi-turn acceptance tests on the current deployed version: contextual follow-up, topic switch, new conversation isolation, session isolation, history restoration, and per-message citations.
3. If PR #10 is merged, separately test long-conversation summarization, retention of key constraints/facts, summary update progression, and graceful fallback when summarization fails.
4. Verify the Render deployment commit before attributing repository changes or test results to the live application.
5. Continue product-quality work only after the above checks; the chat UI, backend conversation persistence/streaming, and H5 navigation are no longer feature-development backlog items.

## Current status — verified 2026-11-28 evening (supersedes older status and next-action sections)

### Main branch and PR delivery

- Latest `main` HEAD at this check: `5ea1833f601b018c922cd3c62ace9edb79235181` (PR #15 merge commit, “feat: add secure admin observability APIs”).
- PRs #10–#15 are now merged; PRs #1–#15 are closed and no open PR was returned by the GitHub PR listing:
  - #10 rolling conversation summary memory;
  - #11 secure ZIP batch document uploads;
  - #12 document management capabilities;
  - #13 session-scoped RAG request tracing;
  - #14 RAG trace diagnostics and answer feedback;
  - #15 secure admin observability APIs.
- Today's merged application work is repository-verified. Do not infer that any of it is deployed to Render from merge or CI success.
- Main-branch CI runs verified successful:
  - #11 / ZIP upload merge: `46124754123`;
  - #12 / document management merge: `46126046945`;
  - #13 / request tracing merge: `46145701775`;
  - #14 / trace diagnostics and feedback merge: `46146805050`;
  - #15 / admin observability merge: `46147364491`.
- PR CI for #10 succeeded (`46009069984`). PR CI for #11 and #12 succeeded (`46124653279`, `46125910487`); PR CI for #13 and #14 succeeded on final reviewed commits (`46138359115`, `46146540629`); PR CI for #15 succeeded (`46147172793`). Some intermediate commits in #11 and #14 had failed CI runs before later fixes; final PR and merged-main checks listed above succeeded.
- The two archive commits immediately before today's application changes (`75d6a6b`, `7e7d97e`) also passed CI (`46121627219`, `46121629881`).
- The repository PR list currently shows no open PR. No Render deployment SHA was independently verified in this check.

### Newly merged capabilities (repository-verified)

- **Conversation summary memory (PR #10):** rolling summaries for older conversation messages, retaining the latest six raw messages; summary is used as conversation background rather than enterprise-policy evidence; best-effort fallback behavior is included. This is now merged, unlike the previous archive snapshot that described it as open.
- **ZIP batch upload (PR #11):** secure batch document upload from ZIP archives.
- **Document management (PR #12):** document management capabilities, including protection against concurrent maintenance actions.
- **RAG request tracing (PR #13):** session-scoped trace persistence and instrumentation of chat endpoints; trace storage isolation and cleanup tests were added.
- **Trace diagnostics and answer feedback (PR #14):** captures question/answer and feedback, persists streamed answer content, and sanitizes trace citation metadata so source chunk text is not exposed by default.
- **Admin observability APIs (PR #15):** secure admin session authentication, global observability queries, and admin API routes. Treat as repository functionality only; do not expose or record admin credentials or secrets.

### Current product status and next actions

- **Already delivered:** backend conversation persistence/streaming, conversation-based chat UI, H5 navigation/layout, rolling conversation summary memory, ZIP batch uploads, document management, session-scoped RAG tracing, trace diagnostics/answer feedback, and secured admin observability API routes.
- **User-confirmed runtime status:** on 2026-11-27 the user confirmed PC chat interaction and H5 layout/navigation worked. No newer user confirmation of today's newly merged features or Render deployment is present in this conversation.
- **Next validation priorities (not yet evidenced as completed):**
  1. Verify the deployed Render commit before attributing new main-branch features to the live application.
  2. Exercise ZIP upload edge cases and document management lifecycle/concurrency behavior.
  3. Inspect trace records end-to-end: correct question/answer persistence, citations, feedback, session isolation, retention/cleanup, and absence of raw chunk text in default diagnostic output.
  4. Validate admin authentication, authorization boundaries, query scoping, and safe observability output without recording credentials.
  5. Test long multi-turn conversations and summary quality: preserve key constraints, follow-up references, and grounding; ensure summary failures do not block chat.
  6. Confirm the observability UI/view is available and usable only if a frontend view is part of the intended scope; PR #15 title and API implementation alone do not prove a visual dashboard exists.
- **Deployment status:** pending verification. CI success and merged PRs establish repository checks, not Render deployment.
- **Archive scope:** this recurring maintenance updated only `docs/PROJECT_CONTEXT.md` and `docs/CHANGELOG.md`; no application code, workflow, configuration, branch protection, secrets, or Render settings were changed.

## 1. Project goal

Build an enterprise knowledge-base assistant (RAG / AI Agent application) as a practical portfolio project for transitioning into AI Agent application development. The focus is a credible end-to-end demo: ingestion, retrieval, grounded answers, citations, evaluation, security, and deployability.

## 2. Repository and environments

- GitHub: https://github.com/dannisikong/enterprise-knowledge-agent
- Backend (Render): https://enterprise-knowledge-agent-main.onrender.com
- Frontend (Render): https://enterprise-knowledge-agent-web.onrender.com
- Latest `main` HEAD verified 2026-11-27 (Asia/Taipei, 19:15): `b11c73a701b62c3c2dee378f16efe7487821c9ef` (docs-only archive commit).
- Latest application-code commit remains `a431fb4727818f9fab5c4bb3c1e85e7c466964c7` (Adapt retrieval evaluator for multi-document B2 benchmark). GitHub compare confirms that all commits from `a431fb` through current `main` modify only `docs/PROJECT_CONTEXT.md` and `docs/CHANGELOG.md`; no application-code changes have landed since `a431fb`.
- Current `main` CI run `45989001273` for `b11c73a` completed successfully on 2026-11-27; both Backend tests and Frontend typecheck/build jobs passed.
- Render deployment state: do not assume latest main is deployed unless user confirms or deployment is independently checked.

## 3. Technology and current configuration

- Frontend: React 18, TypeScript, Vite.
- Backend: Python 3.12, FastAPI.
- Document parsing: PDF / DOCX / TXT / Markdown.
- Persistence: SQLite and local filesystem.
- Retrieval: lightweight keyword matching, vector similarity, hybrid RRF; optional reranking.
- Answer generation: OpenAI-compatible Chat Completions API; SSE streaming.
- User-confirmed embedding baseline: DashScope `text-embedding-v1`. User explicitly chose to keep it for the current retrieval evaluation rather than replace it.
- User-confirmed chat default: DashScope compatible endpoint `https://dashscope.aliyuncs.com/compatible-mode/v1`, model `qwen-max`.
- Important: README examples may show other defaults (for example text-embedding-v4 or OpenAI defaults); do not treat examples as proof of the live Render environment. Confirm actual env/config when needed.
- Render Free backend data directory previously configured as `/tmp/knowledge-data`; ephemeral storage means files/SQLite may disappear after restart/redeploy. Keep source PDFs locally and use a dedicated evaluation session.

## 4. Existing capabilities

- Frontend/backend separated.
- Upload and parse PDF, DOCX, TXT and Markdown.
- Chunking (approx. 800 characters, 120 overlap, with boundary preference).
- Embedding generation and vector persistence.
- Keyword / Vector / Hybrid retrieval and optional reranking.
- RAG answers with source metadata and SSE streaming.
- Model configuration UI.
- Anonymous session isolation and security controls.

## 5. Security and engineering milestones

- Embedding API response and vector-dimension validation, plus reindex endpoint: merged and deployed per user confirmation.
- Security PR #3 commit: `f0956794e5465d1061e760375d8690bb4b0edf28`. Includes session creation rate limiting, hashed session tokens, sliding expiry, session isolation, audit/security checks, upload constraints. User confirmed deployment. Reported backend tests: 55 passed; frontend build succeeded.
- DashScope / Qwen default model changes include commits `eb074534`, `23130cb7`, `5bc4fb97`. CI passed; latest live deployment confirmation was not recorded.
- Production smoke PR #4 commit: `5d6c2ef2c081cdf18056f06b2b8f9839defe28fb`. Workflow/script are intended to avoid modifying user data, calling chat models, or reindexing vectors. User ran it, but a complete result report is not recorded.
- Retrieval evaluation PR #5 commit: `e76becfd823a2d2a7e88f01f859e6a9d28613019`. Adds a 35-question dataset and evaluation script, supports keyword/vector/hybrid and optional reranker. User confirmed deployed.
- Retrieval evaluation workflow PR #6 commit: `cd2c0a3cf5722d377dbf75bdabfd0a66d730bcad`; merged to main at `8807b5105cce05d85eef0e7944c422c7f99d5b98`. User successfully ran Actions; JSON artifacts retained for 14 days.

- B2 compact benchmark corpus and evaluator changes were committed directly to main on 2026-11-26. The repository now contains six synthetic policy documents, a 40-question dataset, manifest, README, and structural validator under `backend/evaluation/b2/`; the retrieval evaluation service, CLI, and tests were also updated. See current workstream below.

## 6. Retrieval baseline and interpretation

Baseline reported by user on 2026-11-25:
- Dataset: 35 questions.
- Corpus: one `employee-handbook.md`, two chunks.
- Embedding: `text-embedding-v1`.
- Keyword: 2/35 hits; Recall@1/3/5 and MRR each 5.71%.
- Vector: 35/35; metrics 100%.
- Hybrid: 35/35; metrics 100%; effective mode reported as hybrid, no fallback.
- Interpretation limits:
  - The sample is too small to claim production retrieval accuracy.
  - Vector and Hybrid tying at 100% does not establish Hybrid superiority.
  - gold rank 1 means the target evidence ranked first, not that the generated answer is correct.
  - Reranker has not yet been evaluated.
  - Keyword implementation is lightweight token/sub-string matching, not full BM25 or robust Chinese segmentation.

## 7. Current workstream — B2 compact multi-document benchmark

Goal: validate retrieval across multiple documents without changing the embedding model or prematurely refactoring retrieval/chunking.

### Repository-verified implementation (2026-11-26)

- Latest application-code commit before the docs-only archive updates: `a431fb4727818f9fab5c4bb3c1e85e7c466964c7` (commit message: “Adapt retrieval evaluator for multi-document B2 benchmark”). The subsequent archive commits changed only the two project-record files.
- The 6-document corpus and 40-question dataset now exist in `backend/evaluation/b2/`:
  - HR: `employee-handbook.md`, `attendance-policy.md`
  - IT: `account-access-policy.md`, `incident-response-policy.md`
  - Finance: `travel-expense-policy.md`
  - Security: `data-security-policy.md`
- Dataset distribution verified from the repository JSON: single_document 10; semantic_paraphrase 8; distractor 8; multi_document 5; no_answer 4; complex_scenario 5.
- Dataset fields include `answerable`, `required_evidence`, and `expected_source_documents`. The repository also contains `manifest.json`, `README.md`, and `validate_dataset.py`.
- A read-only cross-check of the current dataset against all six Markdown files found every declared evidence phrase in its named document and no mismatch between evidence-document references and expected source-document lists. This was a content inspection, not execution of the validator script.
- Important content discrepancy to review: the current repository's six documents and almost all questions are English; only CX-004 is Chinese. The earlier planning conversation was conducted in Chinese. Confirm whether this English corpus is intentional or whether a Chinese-language benchmark is still expected.
- The earlier note about an `HR-005` category correction cannot be matched to the current dataset: current IDs use SD/SP/DI/MD/NA/CX prefixes and no `HR-005` exists. CX-004 currently matches the required exact wording: “P3 故障最长多久内响应？”
- The downloadable ZIP discussed in chat was not verified as generated. The repository corpus is now present and can be used directly; do not claim a ZIP deliverable exists.
- PR inventory: PRs #1–#6 are closed; no open PR was present in the inspected repository PR list. The B2 corpus/evaluator changes were committed directly to `main`, not merged through a new PR.

### Evaluator changes now on main

- `backend/app/services/retrieval_evaluation.py` now accepts multiple `required_evidence` items, expected source documents, and answerability.
- Answerable-query metrics include Recall@1/3/5, MRR, Evidence Recall@K, evidence completeness@K, and source coverage@K.
- For no-answer questions, the current metric is named `no_answer_nonempty@K`: it measures whether retrieval returned any candidates. It is **not** a judged false-positive rate and does not measure whether the answer generator abstains. This distinction must remain explicit in reports.
- `backend/scripts/evaluate_retrieval.py` now defaults to the B2 dataset, validates required fields, creates a dedicated session, uploads the six documents, and evaluates selected retrieval modes. Each script invocation creates its own session.
- Tests were added for multi-evidence, source coverage, no-answer candidate presence, and mixed aggregation.
- Application-code CI for `a431fb`: run `45783910071`, completed successfully on 2026-11-26. Both “Backend tests” and “Frontend typecheck and build” jobs succeeded. The latest `main` docs-only HEAD `b11c73a` also has a successful CI run `45989001273` (2026-11-27), with both jobs passing. An earlier intermediate CI run failed on evidence-recall rounding expectations; a follow-up correction commit passed.
- Two `Retrieval Evaluation` workflow-dispatch runs were verified on 2026-11-27 against workflow code at `81fc646cb0b73d36618bb52b1454969301e30e58`: run `45986181481` and run `45927059311`; both completed successfully. In both runs, the production-API evaluation job, Keyword, Vector, Hybrid, and artifact-upload steps all succeeded. Each produced a `retrieval-evaluation-reports` artifact (10,791 bytes; retained until 2026-12-11). Artifact contents were not independently downloaded during this archive check; use the user-provided JSON reports recorded below for metric values. These successful workflow runs do not independently prove which application commit is currently deployed on Render.
- The current manual retrieval workflow still targets the Render production API and invokes each mode separately. Its comment still says the dataset has 35 questions, and `docs/retrieval-evaluation.md` still describes the old 35-question single-handbook experiment; both are stale relative to the B2 default.
- Latest main changes are repository-verified only. No user-confirmed Render deployment of HEAD `a431fb4` is recorded; do not assume it is live.

### Historical approval and experiment assumptions

- User approved the compact scope: six synthetic Markdown policy documents and 40 questions with the distribution above.
- Keep embedding baseline `text-embedding-v1`; do not replace it during this experiment.
- The earlier 35-question single-document baseline remains historical and is not a B2 result.
- Retrieval rank/evidence matching does not establish answer correctness, citation faithfulness, or safe refusal behavior.
- No application code, workflow, or Render changes are authorized by the recurring documentation task itself.

## 8. Next actions

1. Review the language/content discrepancy in the committed B2 corpus and decide whether the current English benchmark is acceptable or a Chinese benchmark is required. Also reconcile the obsolete `HR-005` note against the current SD/SP/DI/MD/NA/CX IDs.
2. Run `python backend/evaluation/b2/validate_dataset.py` in a suitable local environment and retain the output. The validator file exists, but the inspected latest CI jobs did not show that this script was executed.
3. Review the no-answer metric semantics. If the target remains “retrieval false-positive rate,” define relevance judgments for returned candidates; separately measure answer abstention. Do not relabel `no_answer_nonempty@K` as a false-positive rate.
4. Update the stale retrieval-evaluation guide and workflow comment, then check the B2 manual workflow's production API behavior. These are outside the recurring docs-only write scope and require normal user approval before changing files.
5. After the corpus and metrics are accepted, obtain explicit user approval before running the production B2 evaluation. Confirm that the intended Render version is deployed first; the workflow creates isolated sessions and uploads the six synthetic documents.
6. Compare Keyword, Vector, and Hybrid on the same benchmark definition; report category breakdowns, evidence completeness, source coverage, and no-answer limitations. Keep `text-embedding-v1` unchanged.
7. Then evaluate answer faithfulness, citation validity, refusal behavior, prompt injection, and cross-session isolation; prepare architecture diagrams, evaluation report, README/demo walkthrough, résumé bullets, and interview explanation.

## 9. Collaboration and change-control rules

- Start new conversations by reading this file and the latest changelog entry.
- First inspect GitHub read-only; report current main SHA and relevant files.
- Before modifying code, provide a concrete plan and wait for explicit user approval.
- Keep docs-only project-record updates separate from application-code changes.
- Direct commits to main, PR merge, Render environment changes, and production deployment are separate high-impact steps; obtain explicit approval for each unless the user has explicitly granted a narrow recurring docs-only authorization.
- Never claim a commit is deployed merely because it is merged or CI passed.
- Batch related work where practical; avoid unnecessary one-step-at-a-time confirmations.
- Clearly label status as: verified in repository / user-confirmed live / pending verification / proposed.
- Recurring project-archive maintenance is narrowly authorized to update only `docs/PROJECT_CONTEXT.md` and `docs/CHANGELOG.md`, committing docs-only changes to `main`; it must not change application code, workflows, configuration, branch protection, secrets, or Render.
- Never store API keys, tokens, passwords, or confidential source documents in project docs.

## 8. B2 retrieval evaluation — user-provided reports

### Evaluation evidence and scope

- User supplied Keyword, Vector, and Hybrid JSON reports for the same B2 dataset: `enterprise_rag_b2_compact`, version `1.0.0`, 40 questions, six synthetic policy documents, and the category distribution 10/8/8/5/4/5.
- All three reports show all six documents as `embedding_status: indexed` with two chunks each. Each report identifies its own effective mode (keyword, vector, or hybrid); Hybrid did not fall back to Keyword.
- All three reports state `reranker_statuses: ["not_requested"]`; this comparison is without reranking.
- These are user-provided workflow report contents, not independently re-fetched artifacts. Treat the reported metrics as user-supplied experimental evidence.
- The reports use the same dataset definition and embedding baseline, `text-embedding-v1`; no embedding-model change was made.

### Aggregate comparison

| Metric | Keyword | Vector | Hybrid |
|---|---:|---:|---:|
| Recall@1 | 0.8889 | 0.9167 | **0.9444** |
| Recall@3 | **1.0000** | 0.9722 | 0.9722 |
| Recall@5 | 1.0000 | 1.0000 | 1.0000 |
| Evidence Recall@1 | 0.8287 | 0.8657 | **0.8843** |
| Evidence Recall@3 | **0.9491** | 0.9444 | 0.9352 |
| Evidence Recall@5 | 0.9583 | 1.0000 | **1.0000** |
| Evidence Complete@1 | 0.7778 | 0.8056 | **0.8333** |
| Evidence Complete@3 | 0.8889 | **0.9167** | 0.8889 |
| Evidence Complete@5 | 0.9167 | **1.0000** | **1.0000** |
| Source Coverage@1 | 0.8611 | 0.9444 | 0.9167 |
| Source Coverage@3 | **1.0000** | **1.0000** | 0.9722 |
| Source Coverage@5 | 1.0000 | 1.0000 | 1.0000 |
| MRR | 0.9306 | 0.9514 | **0.9653** |

### Interpretation and decision

- Hybrid leads on top-1 retrieval: Recall@1, Evidence Recall@1, Evidence Complete@1, and MRR. It is the strongest current candidate for the default retrieval mode on this benchmark, subject to answer-quality testing; this is a recommendation, not a code/config change.
- Vector leads Evidence Complete@3 (0.9167 versus 0.8889 for Keyword and Hybrid) and ties Hybrid at 100% Evidence Complete@5.
- Keyword leads Recall@3 and Evidence Recall@3, so Hybrid is not uniformly best at every cutoff.
- At @5, Vector and Hybrid achieve full evidence recall/completeness; Keyword Evidence Complete@5 is 0.9167.
- Category-level patterns: all three modes are perfect on the 10 single-document questions at the reported cutoffs. Vector is strongest on the five multi-document questions (Evidence Recall@3/@5 and completeness@3/@5 all 1.0); Hybrid reaches full evidence completeness at @5 but its @3 completeness is 0.8. Complex scenarios remain the main weakness at small cutoffs: Hybrid and Vector reach Evidence Complete@1 of 0.2 and @3 of 0.6, while all modes reach full completeness by @5. Semantic paraphrase contains ranking misses, especially SP-002; the reports show that its gold evidence can rank as low as fourth.
- Cases worth retaining as regression examples include SP-002, MD-001, CX-001, CX-002, CX-003, and CX-005. Inspect per-question evidence before changing retrieval logic.
- The no-answer metric `no_answer_nonempty@K=1.0` only means retrieval returned candidates for all four no-answer questions. It does not measure false-positive relevance, answer hallucination, or whether the generator abstains. A separate judged refusal/answer-quality evaluation is required.
- The current benchmark is small and synthetic (six documents, 40 questions). Do not generalize these scores to production accuracy.

### Current stage status

- B2 Keyword / Vector / Hybrid retrieval comparison: complete based on the three user-provided reports.
- Reranker: not evaluated; all three reports say `not_requested`. Do not enable it by assumption. A focused reranker A/B test can be considered later if top-1 evidence ranking remains a bottleneck.
- No retrieval algorithm, embedding model, workflow, Render configuration, or deployment was changed as part of this evaluation.
- Recommended next workstream: move to the product-level multi-turn chat experience and conversation management, while preserving the current retrieval modes as evaluation baselines.

## 9. Next workstream — multi-turn chat and conversational UI

### P1 product scope

1. Chat interface: conversation list, new conversation, message history, distinct user/assistant message bubbles, persistent bottom composer, Markdown rendering, streaming output, stop generation, and per-answer source citations.
2. Backend conversation model: distinct Conversation ID (not the existing knowledge-base Session ID), bind each conversation to its authorized Session, persist messages, and retrieve bounded history server-side.
3. Multi-turn grounded context: resolve follow-up references using conversation context, but retrieve evidence for the current turn; prior assistant answers must not become authoritative facts. Keep each turn's citations attached to that answer.
4. Isolation and lifecycle: a new conversation must not inherit another conversation's history; conversations must not cross Session boundaries.

### Acceptance scenarios

- Ask annual-leave allowance, then follow up with “What about during probation?”; the follow-up should resolve correctly and cite current retrieved evidence.
- Ask about remote-work approval, then ask a short contextual follow-up such as “What about the start time?”.
- Switch to an unrelated travel-expense question and ensure stale context does not distort retrieval.
- Start a new conversation and verify it does not inherit the prior conversation's history.
- Stop a streaming response and verify the UI returns to an input-ready state.
- Verify citations/sources remain associated with the correct assistant message across multiple turns.

### Change-control

- The user confirmed the documentation/evaluation wrap-up and the proposed next-stage direction. This does not yet authorize application-code changes.
- Before changing application code, inspect the current frontend/backend implementation and present a consolidated implementation plan with API/data model, persistence implications, tests, and migration considerations. Wait for explicit approval before coding.
- Do not treat the existing knowledge-base Session as a Conversation ID. Do not assume Render's ephemeral filesystem is suitable for durable conversation history.

## 10. Historical follow-up notes and unresolved checks

- Earlier repository review flagged the B2 corpus as English-dominant (only CX-004 is Chinese) and found no `HR-005` in the current SD/SP/DI/MD/NA/CX dataset IDs. These are benchmark-design/documentation questions, not blockers to interpreting the three supplied runs; revisit only if a Chinese-language benchmark is required.
- The validator script exists, but unless a run result is captured, do not claim it was executed.
- The old `docs/retrieval-evaluation.md` and workflow comment may still describe the previous 35-question benchmark; they were not modified in this docs-only update.

## 11. How to resume in a new ChatGPT conversation

Paste this instruction:

“请先阅读仓库 docs/PROJECT_CONTEXT.md 和 docs/CHANGELOG.md，以它们为项目交接依据。先核对 GitHub main 最新 Commit 和当前任务状态；区分仓库事实与线上部署状态。B2 三种检索模式的用户报告已完成比较，下一步从多轮对话 UI 与后端 Conversation 设计开始。先只读检查现有实现并给出完整实施方案，等待我批准后再修改代码。”

## 11. B2 retrieval evaluation — final three-mode comparison (2026-11-27)

### Evidence and run scope

- The user supplied the Keyword, Vector, and Hybrid JSON reports in this conversation. This section records the reported results; it is not an independent rerun of the workflow.
- All three reports identify dataset `enterprise_rag_b2_compact`, version `1.0.0`, 40 questions, six corpus documents, and the same category distribution: 10 single-document, 8 semantic paraphrase, 8 distractor, 5 multi-document, 4 no-answer, and 5 complex-scenario questions.
- Each report records all six documents as `embedding_status: indexed`, with two chunks per document. Vector reports `available: true`; Hybrid reports `available: true` and `effective_modes: ["hybrid"]`, so neither is reported as unavailable or silently falling back.
- All three reports say `reranker_statuses: ["not_requested"]`; no reranker comparison has been performed.
- The existing `text-embedding-v1` baseline was retained. The results below are retrieval/evidence-ranking measurements, not answer correctness, citation faithfulness, or end-to-end user satisfaction.

### Aggregate metrics

| Metric | Mode | @1 | @3 | @5 |
|---|---|---:|---:|---:|
| Recall | Keyword | 88.89% | 100.00% | 100.00% |
| Recall | Vector | 91.67% | 97.22% | 100.00% |
| Recall | Hybrid | **94.44%** | 97.22% | 100.00% |
| Evidence Recall | Keyword | 82.87% | **94.91%** | 95.83% |
| Evidence Recall | Vector | 86.57% | 94.44% | 100.00% |
| Evidence Recall | Hybrid | **88.43%** | 93.52% | **100.00%** |
| Evidence Complete | Keyword | 77.78% | 88.89% | 91.67% |
| Evidence Complete | Vector | 80.56% | **91.67%** | **100.00%** |
| Evidence Complete | Hybrid | **83.33%** | 88.89% | **100.00%** |
| Source Coverage | Keyword | 86.11% | **100.00%** | 100.00% |
| Source Coverage | Vector | 94.44% | 100.00% | 100.00% |
| Source Coverage | Hybrid | **91.67%** | 97.22% | 100.00% |

- MRR: Keyword 0.9306; Vector 0.9514; Hybrid 0.9653.
- The three modes reach 100% Recall@5. Vector and Hybrid reach 100% Evidence Recall@5 and Evidence Complete@5; Keyword Evidence Complete@5 is 91.67%.
- Hybrid leads on Recall@1, Evidence Recall@1, Evidence Complete@1, and MRR. Vector leads Evidence Complete@3 and ties Hybrid at @5. Keyword leads Evidence Recall@3 and Source Coverage@3. No single mode dominates every cutoff/metric.

### Category and case-level interpretation

- Single-document retrieval is strong across modes; Vector reports 10/10 perfect across its single-document category metrics.
- Semantic paraphrase remains less consistent at the top ranks. In particular, SP-002 ranks the correct evidence fourth in both the supplied Vector and Hybrid reports; the Keyword report also identifies this as a ranking weakness.
- Multi-document performance is generally strong by @5, but MD-001 demonstrates that a correct first source does not guarantee complete evidence at @1. The supplied Vector report reaches complete evidence by @3; Hybrid reaches it by @5. Keyword also showed incomplete multi-evidence retrieval in its report.
- Complex scenarios are the clearest weakness at shallow cutoffs. For Vector, category Evidence Complete is 20% at @1, 60% at @3, and 100% at @5. Hybrid is also 20% at @1, 60% at @3, and 100% at @5. Several CX cases require multiple retrieved passages before all required evidence is present.
- The no-answer category reports `no_answer_nonempty@K = 1.0` for all three modes. This only means retrieval returned candidates for every no-answer query. It is not a false-positive rate and says nothing about whether the answer generator correctly abstains.

### Current recommendation and limitations

- Use Hybrid as the provisional default for the demo because it has the strongest first-result ranking (Recall@1 and MRR) and strongest Evidence Complete@1.
- Keep Vector and Keyword available as comparison/baseline modes. Vector has the strongest Evidence Complete@3 and ties Hybrid at Evidence Complete@5; Keyword remains competitive at @3.
- Do not change retrieval algorithms, embedding model, or production configuration solely on these results. First evaluate the existing optional reranker against the same B2 dataset and compare shallow-cutoff evidence completeness, especially SP-002, MD-001, and CX-001/CX-002/CX-003/CX-005.
- The benchmark corpus is synthetic and small (six documents, 40 questions, two chunks per document in the reported run). These results are useful for controlled regression and portfolio demonstration, not a claim of production-grade accuracy.
- A retrieval candidate being present is not proof that the answer is supported. A separate answer-generation evaluation is still needed for correctness, groundedness, citation validity, and abstention on unsupported questions.

## 12. Next workstream — conversational product experience

The user confirmed moving on after the B2 evaluation summary. Proposed next phase (implementation still subject to normal code-change approval):

1. **P0 archive:** record the B2 three-mode results and conclusions in this project context and changelog. (This documentation update.)
2. **P1 chat UI:** replace the single-turn answer panel with a conversation view, message bubbles, persistent bottom composer, new conversation action, conversation list, streaming output, stop-generation control, and per-answer source display.
3. **P1 backend conversations:** introduce Conversation identity separate from the knowledge-base Session; bind each conversation to one Session; store messages; load bounded recent history server-side; retain sources per assistant turn.
4. **P1 follow-up understanding:** support contextual follow-ups without allowing prior assistant text to override retrieved policy evidence. Keep the existing SSE streaming path where practical.
5. **Acceptance scenarios:** ask about annual leave then follow up about probation; ask an unrelated expense question; start a new conversation and verify no old conversational context leaks across; verify source citations remain attached to the correct answer.
6. **P2 quality and safety:** query rewriting, multi-document synthesis, answer abstention, citation validation, and prompt-injection regression tests.
7. **P3 productization:** durable storage, operational observability, deployment verification, architecture/demo materials, and résumé/interview artifacts.

No application code, workflow, Render setting, or deployment was changed as part of this documentation update.



## 13. Latest GitHub verification — 2026-11-27 evening

- Repository default branch is `main`; latest HEAD at the time of this check is `b11c73a701b62c3c2dee378f16efe7487821c9ef`.
- Comparing application commit `a431fb4727818f9fab5c4bb3c1e85e7c466964c7` with current main shows only `docs/PROJECT_CONTEXT.md` and `docs/CHANGELOG.md` changed. The application-code tree is unchanged since `a431fb`.
- CI for current main HEAD: run [45989001273](https://github.com/dannisikong/enterprise-knowledge-agent/actions/runs/45989001273), completed successfully; Backend tests and Frontend typecheck/build both passed.
- Production-API retrieval evaluation: runs [45986181481](https://github.com/dannisikong/enterprise-knowledge-agent/actions/runs/45986181481) and [45927059311](https://github.com/dannisikong/enterprise-knowledge-agent/actions/runs/45927059311), both completed successfully on workflow code at `81fc646`. The Keyword, Vector, Hybrid, and artifact-upload steps succeeded in both. Each run produced a `retrieval-evaluation-reports` artifact of 10,791 bytes, expiring 2026-12-11. Artifact contents were not downloaded/inspected during this check; aggregate metrics remain sourced from the user-provided JSON reports documented in Section 11.
- PR inventory check: PRs #1–#6 are closed; no open PR appeared in the returned list.
- Deployment status remains unverified. A successful workflow calling the production API is not proof that Render is running a particular commit.
- This archive check changed no application code, workflow, configuration, secret, branch protection, or Render setting.
