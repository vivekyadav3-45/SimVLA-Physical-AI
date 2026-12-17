import json
from simvla.evaluation.phase10_evaluator import evaluate_reports, load_reports, write_summary


def test_aggregates_success_and_failure_rates():
    summary = evaluate_reports([
        {"success": True, "completed_steps": 2, "total_steps": 2},
        {"success": False, "completed_steps": 1, "total_steps": 2},
    ])
    assert summary.total_runs == 2
    assert summary.successful_runs == 1
    assert summary.failed_runs == 1
    assert summary.total_steps == 4
    assert summary.completed_steps == 3
    assert summary.step_success_rate == 0.75
    assert summary.run_success_rate == 0.5

def test_empty_input_has_zero_rates():
    summary = evaluate_reports([])
    assert summary.total_runs == 0
    assert summary.run_success_rate == 0.0
    assert summary.step_success_rate == 0.0

def test_loads_phase9_report_and_writes_summary(tmp_path):
    report = tmp_path / "phase9.json"
    report.write_text(json.dumps({
        "success": True, "completed_steps": 2, "total_steps": 2
    }), encoding="utf-8")
    loaded = load_reports([report])
    summary = evaluate_reports(loaded)
    output = write_summary(summary, tmp_path / "summary.json")
    assert json.loads(output.read_text(encoding="utf-8"))["successful_runs"] == 1

def test_rejects_non_phase9_json(tmp_path):
    report = tmp_path / "wrong.json"
    report.write_text('{"hello": "world"}', encoding="utf-8")
    try:
        load_reports([report])
    except ValueError as exc:
        assert "Not a Phase 9 execution report" in str(exc)
    else:
        raise AssertionError("Expected ValueError")
