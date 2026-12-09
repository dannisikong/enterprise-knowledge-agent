from __future__ import annotations

import json

from app.services import admin_evaluation_service


def test_keyword_evaluation_uses_bundled_corpus_and_writes_report(tmp_path, monkeypatch):
    corpus = tmp_path / "b2"
    docs = corpus / "documents"
    docs.mkdir(parents=True)
    (docs / "policy.md").write_text("Employees receive 10 days of paid annual leave each year.", encoding="utf-8")
    dataset = {
        "dataset_name": "test-dataset",
        "version": "1.0",
        "documents": ["policy.md"],
        "questions": [{
            "id": "Q-1",
            "category": "single_document",
            "query": "How many annual leave days?",
            "answerable": True,
            "required_evidence": [{"document": "policy.md", "evidence_phrase": "10 days of paid annual leave"}],
            "expected_source_documents": ["policy.md"],
            "notes": "",
        }],
    }
    (corpus / "retrieval_dataset_b2.json").write_text(json.dumps(dataset), encoding="utf-8")
    monkeypatch.setattr(admin_evaluation_service, "B2_ROOT", corpus)
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "runtime"))

    report = admin_evaluation_service.run_keyword_evaluation(k=5)

    assert report["metrics"]["query_count"] == 1
    assert report["metrics"]["recall@5"] == 1
    assert report["metrics"]["evidence_complete@5"] == 1
    assert report["execution"] == {
        "external_api_calls": 0,
        "model_calls": 0,
        "embedding_calls": 0,
        "reranker_calls": 0,
    }
    saved = admin_evaluation_service.get_report(report["run_id"])
    assert saved["run_id"] == report["run_id"]
    assert admin_evaluation_service.list_reports()[0]["run_id"] == report["run_id"]


def test_keyword_evaluation_rejects_unknown_question_and_invalid_k():
    import pytest

    with pytest.raises(ValueError, match="between 1 and 10"):
        admin_evaluation_service.run_keyword_evaluation(k=11)
    with pytest.raises(ValueError, match="do not exist"):
        admin_evaluation_service.run_keyword_evaluation(question_ids=["missing"])



def test_admin_evaluation_routes_require_admin_csrf_and_run_offline(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from app import main
    from app.services import admin_auth_service

    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ADMIN_PASSWORD", "test-admin-password-strong")
    monkeypatch.setenv("ADMIN_COOKIE_SECURE", "false")
    monkeypatch.setenv("CORS_ORIGINS", "http://testserver")
    monkeypatch.setattr(admin_auth_service, "_db_path", lambda: tmp_path / "knowledge.db")

    with TestClient(main.app) as client:
        assert client.get("/admin/evaluation/dataset").status_code == 401
        login = client.post("/admin/auth/login", json={"password": "test-admin-password-strong"})
        assert login.status_code == 200
        csrf = login.json()["csrf_token"]
        headers = {"X-Admin-CSRF": csrf}

        dataset = client.get("/admin/evaluation/dataset", headers=headers)
        assert dataset.status_code == 200
        assert dataset.json()["dataset_size"] == 40

        run = client.post("/admin/evaluation/runs", headers=headers, json={"k": 5})
        assert run.status_code == 200
        result = run.json()
        assert result["mode"] == "keyword"
        assert result["metrics"]["query_count"] == 40
        assert result["execution"]["external_api_calls"] == 0

        history = client.get("/admin/evaluation/reports", headers=headers)
        assert history.status_code == 200
        assert history.json()[0]["run_id"] == result["run_id"]
        detail = client.get(
            f"/admin/evaluation/reports/{result['run_id']}", headers=headers
        )
        assert detail.status_code == 200
        assert detail.json()["details"][0]["id"]
