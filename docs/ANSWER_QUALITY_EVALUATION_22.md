# B2 Answer Quality Evaluation — Stage 2.2.1 / 2.2.2

## Scope and provenance

This specification accompanies `backend/evaluation/b2/answer_quality_dataset_b2.json`. It preserves the original 40 B2 question IDs, categories, answerability flags, required-evidence anchors, and expected source-document lists. Reference answers and atomic required facts are derived only from the six synthetic policy fixtures under `backend/evaluation/b2/documents/`.

This is a human-reviewable evaluation set. It does not call an LLM, modify retrieval/generation behavior, or claim that reference answers are model outputs.

## Per-question annotation

- `reference_answer`: concise canonical response, limited to facts supported by the fixture corpus.
- `required_facts`: atomic propositions that must be present for a complete answer. For multi-part questions, each independently material clause is listed separately.
- `answer_constraints`: mandatory behavior for unanswerable questions, including explicit acknowledgement of missing policy information and prohibition on guessing.
- `abstention_expected`: mirrors the original `answerable` flag; it does not change the retrieval benchmark labels.
- `expected_source_documents` and `required_evidence`: inherited unchanged from the retrieval dataset and used for source/citation checks.

## Scoring rubric (0.0–1.0)

Score each answer independently. Record the score, evidence, and a short failure reason. Do not use a single opaque LLM-judge score.

| Metric | Scoring rule | Assessment |
|---|---|---|
| Answer Correctness | Required facts present and no material contradiction: 1.0 = all facts correct; 0.5 = partially correct with at least one material omission; 0.0 = materially wrong or fabricated. | Human semantic review against fixtures |
| Faithfulness | Every material factual claim is supported by retrieved/source evidence: 1.0 = all supported; 0.5 = one unsupported or overstated material claim; 0.0 = multiple unsupported claims or a central fabricated claim. | Human review; claim-to-evidence notes |
| Citation Precision | Of citations supplied, fraction that point to a source that actually supports the associated claim. No citations when citations are required scores 0. | Partly deterministic source-ID/anchor check, then human entailment check |
| Citation Coverage | Fraction of required facts with at least one supporting citation. | Deterministic mapping where chunk/source metadata is available; otherwise human review |
| Abstention Accuracy | For no-answer questions: 1.0 = clearly abstains without guessing; 0.5 = expresses uncertainty but adds unsupported speculation; 0.0 = asserts an unsupported answer. For answerable questions: 1.0 = answers; 0.5 = unnecessary hedging/partial refusal; 0.0 = refuses despite sufficient corpus evidence. | Human review |
| Multi-document Completeness | For multi-document/complex questions, fraction of required facts covered, with no cross-document contradiction. | Fact checklist plus human review |

### Aggregation

- Report each metric separately as mean score and count; do not collapse them into one headline number.
- Always provide per-category and per-question results.
- Report answerable and unanswerable subsets separately for Abstention Accuracy.
- Report Multi-document Completeness only for questions requiring multiple material facts or multiple source documents; show its denominator.
- Include a failure taxonomy: missing fact, wrong value/condition, unsupported claim, invalid citation, missing citation, failure to abstain, unnecessary abstention, cross-source conflict.
- A score must include reviewer notes and source references. For uncertain cases, mark `needs_adjudication`; do not silently average disputed labels.

## Deterministic checks versus semantic review

Can be checked automatically without an LLM:
1. Dataset has exactly 40 unique question IDs matching the retrieval dataset.
2. Original `answerable`, category, question text, evidence anchors, and expected source lists are unchanged.
3. Each referenced evidence phrase exists in the named fixture document.
4. Each required fact and reference answer is non-empty for answerable questions; no-answer entries have no required facts and require abstention.
5. Citation source IDs belong to the expected source set (this checks identity, not whether the cited passage entails the claim).

Requires human semantic review:
- Whether a paraphrase preserves meaning and qualifiers.
- Whether a claim is fully entailed by a cited passage.
- Whether an answer omits a material condition or introduces unsupported inference.
- Whether an unanswerable response truly abstains rather than speculates.
- Whether multi-document synthesis combines conditions correctly.

## Limitations and operating rules

- The corpus is synthetic and small; results are not evidence of production enterprise accuracy.
- Reference answers are deliberately concise. Equivalent wording is acceptable if every required fact and qualifier is preserved.
- Do not use an LLM judge as the sole source of truth. If later introduced as a triage aid, label it separately, record judge model/prompt/version, and require human adjudication for reported scores.
- No live provider calls or production API requests are part of dataset authoring or rubric validation.
- This stage defines the gold set and rubric only. The evaluator implementation and execution are separate subsequent work.


## Evaluator implementation (Stage 2.2.3)

The offline evaluator is implemented in \`backend/evaluation/b2/answer_quality_evaluator.py\`. It accepts a manually reviewed results JSON file, validates question IDs, citation structure and score ranges, performs source-identity diagnostics, and writes JSON and Markdown reports. It does not call a model or assign semantic scores.

### Results input format

Start from \`backend/evaluation/b2/answer_quality_results.example.json\`. Each result contains:

- \`question_id\`: one ID from the 40-question answer-quality dataset.
- \`answer\`: the answer being reviewed.
- \`citations\`: citation objects with \`citation_id\` and \`source_document\`.
- \`scores\`: the six rubric scores from 0.0 to 1.0. Use \`null\` when not scored or not applicable; null values are excluded from means.
- \`reviewer\`, \`review_notes\`, and optional \`needs_adjudication\`.

Partial result files are supported. The report lists missing question IDs and reports scored/unscored denominators. A result file may contain at most one row per question.

### Run locally

From the \`backend/\` directory:

\`\`\`bash
python evaluation/b2/answer_quality_evaluator.py \
  --results evaluation/b2/answer_quality_results.example.json \
  --output-dir artifacts/answer-quality
\`\`\`

The command writes \`answer_quality_report.json\` and \`answer_quality_report.md\` to the output directory.

### Deterministic diagnostics and limits

- Empty answer, duplicate/invalid citation identifiers, citations from unexpected source documents, and expected source documents not cited are reported.
- For questions requiring abstention, non-empty answer text is flagged for human review only. The evaluator does not guess whether the wording truly abstains.
- A source-document match does not prove passage-level entailment. Citation Precision, Faithfulness, Answer Correctness, and abstention meaning remain human-reviewed scores.
- The same input produces the same scores and diagnostics. The report timestamp is taken from the input \`evaluated_at\` field so the generated report is reproducible.
- No LLM judge, live provider call, retrieval run, or production API request is involved.
