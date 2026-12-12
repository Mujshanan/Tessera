import json

import pytest

from benchmarks.productivity_001.analyze import analyze, load_records


def record(arm, minutes, accepted, **extra):
    return {
        "benchmark_id": "TB-PROD-001",
        "benchmark_version": "0.1",
        "arm": arm,
        "repetition": 1,
        "run_id": f"{arm}-run",
        "run_status": "completed",
        "human_minutes": minutes,
        "accepted_deliverables": accepted,
        "compute_cost": 0.0,
        "rework_cost": 0.0,
        "currency": "USD",
        "critical_false_acceptance": False,
        **extra,
    }


def test_computes_relative_human_effort_reduction():
    result = analyze([
        record("control", 120, 1),
        record("treatment", 60, 1),
    ])
    assert result["arms"]["control"]["human_hours_per_accepted_deliverable_aggregate"] == 2
    assert result["arms"]["treatment"]["human_hours_per_accepted_deliverable_aggregate"] == 1
    assert result["relative_reduction_in_human_hours_per_accepted_deliverable"] == 1


def test_zero_accepted_deliverables_does_not_create_infinite_ratio():
    result = analyze([
        record("control", 60, 0),
        record("treatment", 30, 1),
    ])
    assert result["arms"]["control"]["human_hours_per_accepted_deliverable_aggregate"] is None
    assert result["relative_reduction_in_human_hours_per_accepted_deliverable"] is None


def test_critical_false_acceptance_blocks_productivity_claim():
    item = record("treatment", 30, 1, critical_false_acceptance=True)
    assert analyze([item])["productivity_claim_status"] == "blocked_critical_false_acceptance"


def test_counts_candidate_and_solver_metrics():
    item = record(
        "treatment", 30, 1, candidate_count=100, candidate_pass_count=94,
        exact_solver_calls=100, independent_reference_calls=100,
    )
    summary = analyze([item])["arms"]["treatment"]
    assert summary["candidate_count"] == 100
    assert summary["candidate_pass_count"] == 94
    assert summary["exact_solver_calls"] == 100


def test_rejects_missing_required_fields(tmp_path):
    path = tmp_path / "runs.jsonl"
    path.write_text(json.dumps({"benchmark_id": "TB-PROD-001"}), encoding="utf-8")
    with pytest.raises(ValueError, match="missing"):
        load_records(path)


def test_rejects_invalid_numeric_values(tmp_path):
    item = record("control", -2, 1)
    path = tmp_path / "runs.jsonl"
    path.write_text(json.dumps(item), encoding="utf-8")
    with pytest.raises(ValueError, match="non-negative"):
        load_records(path)
