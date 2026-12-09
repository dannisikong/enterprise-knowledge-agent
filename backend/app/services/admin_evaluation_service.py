from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.services.chunking import split_text
from app.services.retrieval import keyword_score
from app.services.retrieval_evaluation import aggregate_metrics, evaluate_query

B2_ROOT = Path(__file__).resolve().parents[2] / "evaluation" / "b2"
REPORT_LIMIT = 30


def _load_dataset() -> dict:
    path = B2_ROOT / "retrieval_dataset_b2.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("questions"), list):
        raise ValueError("The bundled evaluation dataset is invalid.")
    return payload


def get_dataset() -> dict:
    payload = _load_dataset()
    return {
        "dataset_name": payload.get("dataset_name", "unknown"),
        "version": payload.get("version", "unknown"),
        "language": payload.get("language", ""),
        "dataset_size": len(payload["questions"]),
        "categories": payload.get("categories", {}),
        "documents": payload.get("documents", []),
        "questions": [
            {
                "id": item["id"],
                "category": item["category"],
                "query": item["query"],
                "answerable": bool(item["answerable"]),
                "required_evidence": item.get("required_evidence", []),
                "expected_source_documents": item.get("expected_source_documents", []),
                "notes": item.get("notes", ""),
            }
            for item in payload["questions"]
        ],
    }


def _report_dir() -> Path:
    data_dir = Path(os.getenv("DATA_DIR", str(Path(__file__).resolve().parents[2] / "data")))
    return data_dir / "evaluation_reports"


def list_reports(limit: int = 20) -> list[dict]:
    directory = _report_dir()
    if not directory.is_dir():
        return []
    reports = []
    for path in sorted(directory.glob("*.json"), key=lambda item: item.stat().st_mtime, reverse=True)[:max(1, min(limit, REPORT_LIMIT))]:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            reports.append({
                "run_id": payload["run_id"],
                "created_at": payload["created_at"],
                "dataset_name": payload["dataset_name"],
                "dataset_version": payload["dataset_version"],
                "mode": payload["mode"],
                "query_count": payload["metrics"]["query_count"],
                "metrics": payload["metrics"],
            })
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return reports


def run_keyword_evaluation(
    *,
    category: str | None = None,
    question_ids: list[str] | None = None,
    k: int = 5,
) -> dict:
    if k < 1 or k > 10:
        raise ValueError("k must be between 1 and 10.")
    dataset = _load_dataset()
    questions = dataset["questions"]
    valid_categories = {item["category"] for item in questions}
    if category and category not in valid_categories:
        raise ValueError("Unknown evaluation category.")
    selected_ids = set(question_ids or [])
    if len(selected_ids) > 100:
        raise ValueError("At most 100 question IDs may be selected.")
    unknown_ids = selected_ids - {item["id"] for item in questions}
    if unknown_ids:
        raise ValueError("One or more selected question IDs do not exist.")

    selected = [
        item for item in questions
        if (not category or item["category"] == category)
        and (not selected_ids or item["id"] in selected_ids)
    ]
    if not selected:
        raise ValueError("No evaluation questions match the selected scope.")

    documents = {}
    for filename in dataset.get("documents", []):
        path = B2_ROOT / "documents" / filename
        if not path.is_file():
            raise ValueError(f"Evaluation corpus document is missing: {filename}")
        text = path.read_text(encoding="utf-8")
        documents[filename] = [
            {
                "chunk_id": f"{filename}:{index}",
                "document_id": filename,
                "filename": filename,
                "chunk_index": index,
                "content": chunk,
            }
            for index, chunk in enumerate(split_text(text))
        ]

    detail_rows = []
    metric_rows = []
    for question in selected:
        candidates = []
        for filename, chunks in documents.items():
            for chunk in chunks:
                score = keyword_score(question["query"], chunk["content"])
                if score > 0:
                    candidates.append({**chunk, "score": round(score, 4)})
        candidates.sort(key=lambda item: (-item["score"], item["filename"], item["chunk_index"]))
        results = candidates[:k]
        metrics = evaluate_query(
            results,
            k=k,
            required_evidence=question.get("required_evidence", []),
            expected_source_documents=question.get("expected_source_documents", []),
            answerable=bool(question["answerable"]),
        )
        metric_rows.append(metrics)
        detail_rows.append({
            "id": question["id"],
            "category": question["category"],
            "query": question["query"],
            "answerable": bool(question["answerable"]),
            "metrics": metrics,
            "retrieved": [
                {
                    "filename": item["filename"],
                    "chunk_index": item["chunk_index"],
                    "score": item["score"],
                    "content": item["content"][:1200],
                }
                for item in results
            ],
            "missing_evidence": [
                evidence.get("evidence_phrase", "")
                for evidence in question.get("required_evidence", [])
                if not any(evidence.get("evidence_phrase", "") in item["content"] for item in results)
            ],
        })

    metrics = aggregate_metrics(metric_rows, k=k)
    category_metrics = {}
    for name in sorted({item["category"] for item in selected}):
        category_metrics[name] = aggregate_metrics(
            [row for question, row in zip(selected, metric_rows) if question["category"] == name],
            k=k,
        )

    run_id = uuid4().hex
    report = {
        "run_id": run_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "dataset_name": dataset.get("dataset_name", "unknown"),
        "dataset_version": dataset.get("version", "unknown"),
        "mode": "keyword",
        "k": k,
        "scope": {"category": category, "question_ids": sorted(selected_ids)},
        "metrics": metrics,
        "category_metrics": category_metrics,
        "details": detail_rows,
        "execution": {
            "external_api_calls": 0,
            "model_calls": 0,
            "embedding_calls": 0,
            "reranker_calls": 0,
        },
    }
    directory = _report_dir()
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"{run_id}.json"
    temporary = directory / f".{run_id}.tmp"
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(target)
    return report


def get_report(run_id: str) -> dict | None:
    if not run_id or len(run_id) > 64 or any(char not in "0123456789abcdef-" for char in run_id.lower()):
        return None
    path = _report_dir() / f"{run_id}.json"
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
