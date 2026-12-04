#!/usr/bin/env python3
"""Offline B2 answer-quality evaluator: validation, deterministic diagnostics and aggregation."""
from __future__ import annotations
import argparse, json, math
from collections import defaultdict
from pathlib import Path
from typing import Any

METRICS = ("answer_correctness", "faithfulness", "citation_precision",
           "citation_coverage", "abstention_accuracy", "multi_document_completeness")
DATASET_PATH = Path(__file__).with_name("answer_quality_dataset_b2.json")

class EvaluationError(ValueError):
    """Invalid evaluation input."""

def load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EvaluationError(f"Cannot read JSON file {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise EvaluationError(f"{path} must contain a JSON object")
    return value

def validate_dataset(dataset: dict[str, Any]) -> dict[str, dict[str, Any]]:
    questions = dataset.get("questions")
    if not isinstance(questions, list) or not questions:
        raise EvaluationError("Dataset must contain a non-empty questions array")
    indexed = {}
    for item in questions:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"].strip():
            raise EvaluationError("Every dataset question must have a non-empty string id")
        if item["id"] in indexed:
            raise EvaluationError(f"Duplicate dataset question id: {item['id']}")
        indexed[item["id"]] = item
    if dataset.get("dataset_size", len(indexed)) != len(indexed):
        raise EvaluationError(f"dataset_size mismatch: expected {dataset.get('dataset_size')}, found {len(indexed)}")
    return indexed

def _score(value: Any, qid: str, metric: str):
    if value is None: return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise EvaluationError(f"{qid}.{metric} must be a number from 0 to 1 or null")
    value = float(value)
    if not math.isfinite(value) or not 0 <= value <= 1:
        raise EvaluationError(f"{qid}.{metric} must be between 0 and 1")
    return value

def validate_results(dataset_questions, payload):
    if payload.get("schema_version", 1) != 1:
        raise EvaluationError("Unsupported results schema_version; expected 1")
    results = payload.get("results")
    if not isinstance(results, list):
        raise EvaluationError("Results file must contain a results array")
    seen, normalized = set(), []
    for row in results:
        if not isinstance(row, dict): raise EvaluationError("Each result must be an object")
        qid = row.get("question_id")
        if not isinstance(qid, str) or qid not in dataset_questions:
            raise EvaluationError(f"Unknown question_id: {qid!r}")
        if qid in seen: raise EvaluationError(f"Duplicate result for question_id: {qid}")
        seen.add(qid)
        answer = row.get("answer", "")
        if not isinstance(answer, str): raise EvaluationError(f"{qid}.answer must be a string")
        citations = row.get("citations", [])
        if not isinstance(citations, list): raise EvaluationError(f"{qid}.citations must be an array")
        ids, clean_citations = set(), []
        for citation in citations:
            if not isinstance(citation, dict): raise EvaluationError(f"{qid}: citation must be an object")
            cid, source = citation.get("citation_id"), citation.get("source_document")
            if not isinstance(cid, str) or not cid.strip(): raise EvaluationError(f"{qid}: citation_id is required")
            if cid in ids: raise EvaluationError(f"{qid}: duplicate citation_id {cid}")
            if not isinstance(source, str) or not source.strip(): raise EvaluationError(f"{qid}: source_document is required")
            ids.add(cid); clean_citations.append({"citation_id": cid, "source_document": source})
        scores = row.get("scores", {})
        if not isinstance(scores, dict): raise EvaluationError(f"{qid}.scores must be an object")
        unknown = set(scores) - set(METRICS)
        if unknown: raise EvaluationError(f"{qid}: unknown metrics: {sorted(unknown)}")
        clean_scores = {metric: _score(scores.get(metric), qid, metric) for metric in METRICS}
        reviewer, notes = row.get("reviewer", ""), row.get("review_notes", "")
        if not isinstance(reviewer, str) or not isinstance(notes, str):
            raise EvaluationError(f"{qid}: reviewer and review_notes must be strings")
        normalized.append({"question_id": qid, "answer": answer, "citations": clean_citations,
                           "scores": clean_scores, "reviewer": reviewer, "review_notes": notes,
                           "needs_adjudication": bool(row.get("needs_adjudication", False))})
    return normalized

def deterministic_checks(question, result):
    """Structural/source checks only; semantic entailment is intentionally not inferred."""
    issues, qid = [], question["id"]
    if not result["answer"].strip():
        issues.append({"code":"empty_answer","severity":"error","message":"Answer is empty."})
    expected = set(question.get("expected_source_documents", []))
    actual = {c["source_document"] for c in result["citations"]}
    unexpected, missing = sorted(actual-expected), sorted(expected-actual)
    if unexpected:
        issues.append({"code":"unexpected_citation_source","severity":"warning",
                       "message":"Citation source outside expected set: "+", ".join(unexpected)})
    if missing:
        issues.append({"code":"expected_source_not_cited","severity":"warning",
                       "message":"Expected source not cited: "+", ".join(missing)})
    if not result["citations"]:
        issues.append({"code":"no_citations","severity":"warning","message":"No citations supplied; verify during human review."})
    if question.get("abstention_expected") and result["answer"].strip():
        issues.append({"code":"abstention_requires_review","severity":"info",
                       "message":"Abstention is expected; non-empty text requires human review, not automatic failure."})
    if result["needs_adjudication"]:
        issues.append({"code":"needs_adjudication","severity":"warning","message":"Reviewer marked this result for adjudication."})
    return issues

def aggregate(rows):
    result = {}
    for metric in METRICS:
        values = [r["scores"][metric] for r in rows if r["scores"][metric] is not None]
        result[metric] = {"mean": round(sum(values)/len(values),4) if values else None,
                          "scored":len(values), "unscored":len(rows)-len(values)}
    return result

def build_report(dataset, payload, rows):
    questions = {q["id"]:q for q in dataset["questions"]}
    by_category, details, issues = defaultdict(list), [], []
    for row in rows:
        q = questions[row["question_id"]]
        checks = deterministic_checks(q,row)
        by_category[q["category"]].append(row)
        details.append({"question_id":q["id"],"category":q["category"],"answerable":q["answerable"],
                        "scores":row["scores"],"reviewer":row["reviewer"],"review_notes":row["review_notes"],
                        "needs_adjudication":row["needs_adjudication"],"deterministic_checks":checks})
        issues.extend({"question_id":q["id"],**c} for c in checks)
    answered = [r for r in rows if questions[r["question_id"]]["answerable"]]
    unanswered = [r for r in rows if not questions[r["question_id"]]["answerable"]]
    return {
      "report_schema_version":1,
      "dataset":{"name":dataset.get("dataset_name"),"version":dataset.get("version"),"question_count":len(questions)},
      "run":{"run_id":payload.get("run_id"),"system":payload.get("system",{}),
             "evaluated_at":payload.get("evaluated_at"),"generated_at":payload.get("evaluated_at")},
      "coverage":{"submitted":len(rows),"missing_question_ids":sorted(set(questions)-{r["question_id"] for r in rows}),
                 "answerable_questions":len(answered),"unanswerable_questions":len(unanswered),
                 "needs_adjudication":[r["question_id"] for r in rows if r["needs_adjudication"]]},
      "overall":aggregate(rows),
      "by_category":{k:{"question_count":len(v),**aggregate(v)} for k,v in sorted(by_category.items())},
      "abstention_subsets":{"answerable":aggregate(answered)["abstention_accuracy"],
                            "unanswerable":aggregate(unanswered)["abstention_accuracy"]},
      "deterministic_checks":{"issue_count":len(issues),"issues":issues,
        "interpretation":"Structural/source-identity diagnostics only; they do not establish semantic correctness or citation entailment."},
      "questions":sorted(details,key=lambda x:x["question_id"])}

def render_markdown(report):
    lines=["# B2 Answer Quality Evaluation Report","",
      f"- Dataset: {report['dataset']['name']} v{report['dataset']['version']}",
      f"- Run ID: {report['run'].get('run_id') or 'not supplied'}",
      f"- System: {report['run'].get('system') or 'not supplied'}",
      f"- Submitted: {report['coverage']['submitted']} / {report['dataset']['question_count']}",
      f"- Missing IDs: {', '.join(report['coverage']['missing_question_ids']) or 'None'}",
      f"- Needs adjudication: {', '.join(report['coverage']['needs_adjudication']) or 'None'}","",
      "## Overall scores","","| Metric | Mean | Scored | Unscored |","|---|---:|---:|---:|"]
    for metric,v in report["overall"].items():
        mean = "—" if v["mean"] is None else f"{v['mean']:.4f}"
        lines.append(f"| {metric} | {mean} | {v['scored']} | {v['unscored']} |")
    lines += ["","## Scores by category",""]
    for category,summary in report["by_category"].items():
        lines += [f"### {category} ({summary['question_count']} questions)","","| Metric | Mean | Scored |","|---|---:|---:|"]
        for metric in METRICS:
            v=summary[metric]; mean="—" if v["mean"] is None else f"{v['mean']:.4f}"
            lines.append(f"| {metric} | {mean} | {v['scored']} |")
        lines.append("")
    lines += ["## Abstention accuracy subsets","","| Subset | Mean | Scored |","|---|---:|---:|"]
    for subset,v in report["abstention_subsets"].items():
        mean="—" if v["mean"] is None else f"{v['mean']:.4f}"
        lines.append(f"| {subset} | {mean} | {v['scored']} |")
    lines += ["","## Deterministic diagnostics","",
      f"- Issues: {report['deterministic_checks']['issue_count']}",
      "- "+report["deterministic_checks"]["interpretation"],""]
    for issue in report["deterministic_checks"]["issues"]:
        lines.append(f"- {issue['question_id']} **{issue['severity']} / {issue['code']}** — {issue['message']}")
    lines += ["","## Per-question review","","| ID | Category | Correctness | Faithfulness | Citation precision | Citation coverage | Abstention | Multi-doc | Checks |",
              "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for item in report["questions"]:
        vals=[item["scores"][m] for m in METRICS]
        fmt=["—" if v is None else f"{v:.2f}" for v in vals]
        lines.append("| "+" | ".join([item["question_id"],item["category"],*fmt,str(len(item["deterministic_checks"]))])+" |")
    lines += ["","## Interpretation guardrails","",
      "- Scores are manually entered; the evaluator does not infer semantic scores.",
      "- A citation source match does not prove that the passage supports the answer.",
      "- Non-empty text for an abstention question is flagged for review, not automatically failed.",
      "- Null scores are excluded from means and reported as unscored.",
      "- Disputed rows remain visible and require adjudication before aggregate scores are treated as final.",""]
    return "\n".join(lines)

def evaluate(dataset_path, results_path, output_dir):
    dataset=load_json(dataset_path); questions=validate_dataset(dataset)
    payload=load_json(results_path); rows=validate_results(questions,payload)
    report=build_report(dataset,payload,rows); output_dir.mkdir(parents=True,exist_ok=True)
    jp,mp=output_dir/"answer_quality_report.json",output_dir/"answer_quality_report.md"
    jp.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    mp.write_text(render_markdown(report),encoding="utf-8")
    return jp,mp

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset",type=Path,default=DATASET_PATH)
    parser.add_argument("--results",type=Path,required=True,help="Human-reviewed results JSON")
    parser.add_argument("--output-dir",type=Path,default=Path("evaluation-reports/answer-quality"))
    args=parser.parse_args()
    try: jp,mp=evaluate(args.dataset,args.results,args.output_dir)
    except EvaluationError as exc: parser.error(str(exc))
    print(f"JSON report: {jp}\nMarkdown report: {mp}")
    return 0
if __name__=="__main__": raise SystemExit(main())
