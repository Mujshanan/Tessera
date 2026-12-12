from benchmarks.productivity_001.make_candidates import build_candidates
from benchmarks.productivity_001.run_truss_batch import run_candidates


def test_frozen_candidate_set_has_declared_strata_and_stable_seed():
    first = build_candidates(20261210)
    second = build_candidates(20261210)
    assert first == second
    assert len(first) == 100
    assert sum(x["case_class"] == "ordinary" for x in first) == 90
    assert sum(x["case_class"] == "near_degenerate_geometry" for x in first) == 5
    assert sum(x["case_class"] == "deliberately_invalid" for x in first) == 5


def test_truss_batch_records_computation_and_correct_invalid_rejection():
    candidates = [
        {
            "candidate_id": "CAL-STAGE0",
            "case_class": "ordinary",
            "span_m": 4.0,
            "rise_m": 3.0,
            "area_m2": 0.001,
            "load_N": 100000.0,
        },
        {
            "candidate_id": "INVALID-AREA",
            "case_class": "deliberately_invalid",
            "span_m": 4.0,
            "rise_m": 3.0,
            "area_m2": 0.0,
            "load_N": 100000.0,
        },
    ]
    result = run_candidates(candidates, ":memory:")
    assert result["candidate_count"] == 2
    assert result["candidate_computed_count"] == 1
    assert result["candidate_pass_count"] == 2
    assert result["candidate_fail_count"] == 0
    assert result["task_call_counts"]["solver"] == 1
    assert result["task_call_counts"]["reference"] == 1
    assert result["candidate_outcomes"][0]["evidence_sha256"]
    assert result["candidate_outcomes"][1]["outcome_correct"] is True
