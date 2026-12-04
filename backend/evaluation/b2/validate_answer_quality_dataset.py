#!/usr/bin/env python3
"""Validate B2 answer-quality annotations against the retrieval gold set and fixtures."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
retrieval = json.loads((ROOT / "retrieval_dataset_b2.json").read_text(encoding="utf-8"))
quality = json.loads((ROOT / "answer_quality_dataset_b2.json").read_text(encoding="utf-8"))
docs = {
    name: (ROOT / "documents" / name).read_text(encoding="utf-8")
    for name in retrieval["documents"]
}
assert len(quality["questions"]) == 40
assert len({q["id"] for q in quality["questions"]}) == 40
original = {q["id"]: q for q in retrieval["questions"]}
for q in quality["questions"]:
    source = original[q["id"]]
    for field in ("category", "query", "answerable", "required_evidence", "expected_source_documents"):
        assert q[field] == source[field], f"{q['id']}: original field changed: {field}"
    assert q["abstention_expected"] is (not source["answerable"]), q["id"]
    if source["answerable"]:
        assert q["reference_answer"].strip(), q["id"]
        assert q["required_facts"], q["id"]
        assert not q["answer_constraints"], q["id"]
    else:
        assert q["reference_answer"].strip(), q["id"]
        assert not q["required_facts"], q["id"]
        assert q["answer_constraints"], q["id"]
    for evidence in q["required_evidence"]:
        assert evidence["document"] in docs, f"{q['id']}: unknown evidence document"
        assert evidence["evidence_phrase"] in docs[evidence["document"]], (
            f"{q['id']}: evidence phrase missing from {evidence['document']}"
        )
    for document in q["expected_source_documents"]:
        assert document in docs, f"{q['id']}: unknown expected source {document}"
print("B2 answer-quality dataset valid: 40 questions; original retrieval labels preserved.")
