from app.storage.cutover_drill_report import build_drill_report, render_drill_markdown


def test_drill_report_counts_checks_and_identifies_blockers():
    report = build_drill_report(
        [
            {"name": "postgres", "status": "passed"},
            {"name": "fake_r2", "status": "failed"},
            {"name": "live_smoke", "status": "skipped", "details": "Requires explicit production approval."},
        ],
        run_id="123",
        commit_sha="abc123",
        environment="ci",
        started_at="2026-12-02T00:00:00+00:00",
    )

    assert report["passed"] == 1
    assert report["failed"] == 1
    assert report["skipped"] == 1
    assert report["blockers"] == ["fake_r2"]
    assert report["overall_status"] == "failed"


def test_drill_report_is_incomplete_when_checks_are_skipped():
    report = build_drill_report([
        {"name": "backend", "status": "passed"},
        {"name": "live_production", "status": "skipped"},
    ])
    assert report["overall_status"] == "incomplete"


def test_drill_markdown_warns_that_ci_is_not_production_validation():
    report = build_drill_report([{"name": "tests", "status": "passed"}])
    markdown = render_drill_markdown(report)
    assert "not evidence that production" in markdown
    assert "| tests | passed |" in markdown
