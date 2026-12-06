import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from answer_quality_evaluator import (EvaluationError, build_report, deterministic_checks,
    evaluate, load_json, render_markdown, validate_dataset, validate_results)

BASE = Path(__file__).resolve().parents[1]

class EvaluatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = load_json(BASE / "answer_quality_dataset_b2.json")
        cls.questions = validate_dataset(cls.dataset)

    def sample(self, **changes):
        row = {"question_id":"SD-001","answer":"The probation period is 90 calendar days.",
          "citations":[{"citation_id":"c1","source_document":"employee-handbook.md"}],
          "scores":{"answer_correctness":1,"faithfulness":1,"citation_precision":1,
            "citation_coverage":1,"abstention_accuracy":1,"multi_document_completeness":None},
          "reviewer":"test-reviewer","review_notes":"Checked against fixture."}
        row.update(changes); return row

    def test_dataset_has_40_unique_questions(self):
        self.assertEqual(len(self.questions),40)
        self.assertEqual(len(set(self.questions)),40)

    def test_valid_result_and_null_is_unscored(self):
        rows=validate_results(self.questions,{"results":[self.sample()]})
        report=build_report(self.dataset,{"run_id":"test"},rows)
        self.assertEqual(report["overall"]["answer_correctness"]["mean"],1.0)
        self.assertEqual(report["overall"]["multi_document_completeness"]["scored"],0)

    def test_unknown_question_rejected(self):
        with self.assertRaisesRegex(EvaluationError,"Unknown question_id"):
            validate_results(self.questions,{"results":[self.sample(question_id="UNKNOWN")]})

    def test_duplicate_result_rejected(self):
        with self.assertRaisesRegex(EvaluationError,"Duplicate result"):
            validate_results(self.questions,{"results":[self.sample(),self.sample()]})

    def test_out_of_range_score_rejected(self):
        with self.assertRaisesRegex(EvaluationError,"between 0 and 1"):
            validate_results(self.questions,{"results":[self.sample(scores={"answer_correctness":1.1})]})

    def test_boolean_score_rejected(self):
        with self.assertRaisesRegex(EvaluationError,"must be a number"):
            validate_results(self.questions,{"results":[self.sample(scores={"answer_correctness":True})]})

    def test_duplicate_citation_id_rejected(self):
        row=self.sample(citations=[{"citation_id":"c1","source_document":"employee-handbook.md"},
          {"citation_id":"c1","source_document":"employee-handbook.md"}])
        with self.assertRaisesRegex(EvaluationError,"duplicate citation_id"):
            validate_results(self.questions,{"results":[row]})

    def test_source_mismatch_is_diagnostic(self):
        row=self.sample(citations=[{"citation_id":"c2","source_document":"attendance-policy.md"}])
        normalized=validate_results(self.questions,{"results":[row]})[0]
        codes={x["code"] for x in deterministic_checks(self.questions["SD-001"],normalized)}
        self.assertIn("unexpected_citation_source",codes)
        self.assertIn("expected_source_not_cited",codes)

    def test_abstention_text_is_review_not_auto_failure(self):
        q=next(x for x in self.dataset["questions"] if x["abstention_expected"])
        row=self.sample(question_id=q["id"],answer="There is no policy information.")
        normalized=validate_results(self.questions,{"results":[row]})[0]
        issue=next(x for x in deterministic_checks(q,normalized) if x["code"]=="abstention_requires_review")
        self.assertEqual(issue["severity"],"info")

    def test_report_contains_missing_ids_and_markdown(self):
        rows=validate_results(self.questions,{"results":[self.sample()]})
        report=build_report(self.dataset,{"run_id":"manual-1"},rows)
        self.assertEqual(len(report["coverage"]["missing_question_ids"]),39)
        self.assertIn("Deterministic diagnostics",render_markdown(report))

    def test_empty_results_are_reported_without_division_by_zero(self):
        rows=validate_results(self.questions,{"results":[]})
        report=build_report(self.dataset,{"run_id":"empty-run"},rows)
        for metric in report["overall"].values():
            self.assertIsNone(metric["mean"])
            self.assertEqual(metric["scored"],0)
            self.assertEqual(metric["unscored"],0)
        self.assertEqual(report["coverage"]["submitted"],0)
        self.assertEqual(len(report["coverage"]["missing_question_ids"]),40)

    def test_evaluate_writes_parseable_json_and_markdown_reports(self):
        payload={"run_id":"e2e-smoke","system":{"name":"test-system"},
                 "results":[self.sample()]}
        with tempfile.TemporaryDirectory() as temp_dir:
            temp=Path(temp_dir)
            results_path=temp/"results.json"
            output_dir=temp/"reports"
            results_path.write_text(json.dumps(payload),encoding="utf-8")
            json_path,markdown_path=evaluate(
                BASE/"answer_quality_dataset_b2.json",results_path,output_dir)
            self.assertTrue(json_path.is_file())
            self.assertTrue(markdown_path.is_file())
            report=json.loads(json_path.read_text(encoding="utf-8"))
            markdown=markdown_path.read_text(encoding="utf-8")
            self.assertEqual(report["run"]["run_id"],"e2e-smoke")
            self.assertEqual(report["coverage"]["submitted"],1)
            self.assertEqual(report["overall"]["answer_correctness"]["mean"],1.0)
            self.assertEqual(report["overall"]["multi_document_completeness"]["scored"],0)
            self.assertIn("B2 Answer Quality Evaluation Report",markdown)
            missing_line=next(line for line in markdown.splitlines() if line.startswith("- Missing IDs: "))
            missing_ids=missing_line.removeprefix("- Missing IDs: ").split(", ")
            self.assertIn("SD-002",missing_ids)
            self.assertEqual(len(missing_ids),39)
            self.assertEqual(len(report["coverage"]["missing_question_ids"]),39)

    def test_empty_answer_diagnostic(self):
        row=self.sample(answer="")
        normalized=validate_results(self.questions,{"results":[row]})[0]
        codes={x["code"] for x in deterministic_checks(self.questions["SD-001"],normalized)}
        self.assertIn("empty_answer",codes)

if __name__=="__main__": unittest.main()
