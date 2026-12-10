import pytest

from tessera_core.candidate_governance import (
    CALStatus,
    CandidateEvaluation,
    Disposition,
    GateResult,
    GateStatus,
    HorizonStatus,
    ReferenceStatus,
    reference_cache_key,
)


FP = "a" * 64


def gate(name, status=GateStatus.PASS):
    return GateResult(name, status, (f"evidence:{name}",), f"{name} checked")


def candidate(**overrides):
    values = {
        "candidate_id": "FFD-0001",
        "input_fingerprint": FP,
        "geometry": gate("geometry"),
        "numerical": gate("numerical"),
        "structural": gate("structural"),
        "reference_status": ReferenceStatus.PASS,
        "cal_status": CALStatus.PASS,
        "horizon_status": HorizonStatus.IN_HORIZON,
        "reference_run_id": "REF-RUN-001",
        "cal_evidence_ref": "cal-evidence:CAL-001",
        "surrogate_screened": True,
    }
    values.update(overrides)
    return CandidateEvaluation(**values)


def test_complete_exact_cal_pass_is_pareto_eligible():
    item = candidate()
    assert item.disposition() == Disposition.PASS
    assert item.verified_pareto_eligible


def test_missing_gate_abstains_instead_of_passing():
    item = candidate(geometry=None)
    assert item.disposition() == Disposition.ABSTAIN
    assert not item.verified_pareto_eligible


def test_invalid_geometry_abstains():
    item = candidate(geometry=gate("geometry", GateStatus.ABSTAIN))
    assert item.disposition() == Disposition.ABSTAIN


def test_failed_structural_bound_fails_and_is_not_pareto_eligible():
    item = candidate(structural=gate("structural", GateStatus.FAIL))
    assert item.disposition() == Disposition.FAIL_BOUNDS
    assert not item.verified_pareto_eligible


def test_surrogate_screening_never_substitutes_for_exact_reference():
    item = candidate(reference_status=ReferenceStatus.NOT_RUN, reference_run_id=None)
    assert item.disposition() == Disposition.ABSTAIN
    assert not item.verified_pareto_eligible


def test_cal_abstention_cannot_pass():
    item = candidate(cal_status=CALStatus.ABSTAIN, cal_evidence_ref=None)
    assert item.disposition() == Disposition.ABSTAIN


def test_horizon_reset_is_an_action_and_blocks_pass_until_reanchored():
    item = candidate(horizon_status=HorizonStatus.RESET_REQUIRED)
    assert item.reset_required
    assert item.disposition() == Disposition.ABSTAIN
    assert not item.verified_pareto_eligible


def test_horizon_breach_abstains():
    item = candidate(horizon_status=HorizonStatus.BREACHED)
    assert item.disposition() == Disposition.ABSTAIN


def test_reference_failure_fails_bounds_and_retains_run_provenance():
    item = candidate(reference_status=ReferenceStatus.FAIL, reference_run_id="REF-RUN-FAILED")
    assert item.disposition() == Disposition.FAIL_BOUNDS


def test_decisive_gate_requires_evidence():
    item = candidate(geometry=GateResult("geometry", GateStatus.PASS, (), "checked"))
    with pytest.raises(ValueError, match="DECISIVE_GATE_REQUIRES_EVIDENCE"):
        item.disposition()


def test_reference_cache_key_binds_inputs_solver_and_rules():
    base = reference_cache_key(
        candidate_input_fingerprint=FP,
        solver_identity={"name": "ReferenceSolver", "version": "1.0"},
        ruleset_fingerprint="b" * 64,
    )
    assert base != reference_cache_key(
        candidate_input_fingerprint="c" * 64,
        solver_identity={"name": "ReferenceSolver", "version": "1.0"},
        ruleset_fingerprint="b" * 64,
    )
    assert base != reference_cache_key(
        candidate_input_fingerprint=FP,
        solver_identity={"name": "ReferenceSolver", "version": "1.1"},
        ruleset_fingerprint="b" * 64,
    )
    assert base != reference_cache_key(
        candidate_input_fingerprint=FP,
        solver_identity={"name": "ReferenceSolver", "version": "1.0"},
        ruleset_fingerprint="d" * 64,
    )


def test_invalid_fingerprints_are_rejected():
    with pytest.raises(ValueError, match="CANDIDATE_INPUT_FINGERPRINT_INVALID"):
        reference_cache_key(
            candidate_input_fingerprint="not-a-hash",
            solver_identity={"name": "ReferenceSolver"},
            ruleset_fingerprint="b" * 64,
        )

def test_cal_pass_requires_evidence_reference():
    item = candidate(cal_evidence_ref=None)
    with pytest.raises(ValueError, match="DECISIVE_CAL_RESULT_REQUIRES_EVIDENCE"):
        item.disposition()
