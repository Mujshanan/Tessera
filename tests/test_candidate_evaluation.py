import math

import pytest

from tessera_core.candidate_evaluation import (
    CandidateProposal,
    EnclosureCheck,
    evaluate_candidate,
)
from tessera_core.run_audit import RetrainingBucket
from tessera_core.template_routing import TemplateVerdict


def proposal(**overrides):
    values = {
        "item_id": "BAY-01",
        "params": {"demand_kn": 80.0, "capacity_kn": 100.0},
        "box_radii": {"demand_kn": 2.0, "capacity_kn": 0.0},
        "confidence": 0.95,
    }
    values.update(overrides)
    return CandidateProposal(**values)


def check(params):
    return EnclosureCheck(
        code_ok=params["demand_kn"] <= params["capacity_kn"],
        center_dcr=params["demand_kn"] / params["capacity_kn"],
    )


def evaluate(candidate=None, **kwargs):
    args = {
        "scope_validator": lambda _proposal: True,
        "lipschitz_validator": lambda _params, _radii, _bounds: True,
        "check_fn": check,
        "lipschitz_bounds": {"demand_kn": 0.001, "capacity_kn": 0.0},
        "limit_tau": 1.0,
    }
    args.update(kwargs)
    return evaluate_candidate(candidate or proposal(), **args)


def test_valid_candidate_passes_only_after_deterministic_check_and_enclosure():
    result = evaluate()
    assert result.verdict is TemplateVerdict.PASS
    assert result.worst_case_dcr == pytest.approx(0.802)
    assert result.retraining_bucket is RetrainingBucket.PASS_PENDING_AUDIT


def test_pass_enters_retraining_only_after_human_audit():
    result = evaluate(human_audited=True)
    assert result.retraining_bucket is RetrainingBucket.RETRAIN_ELIGIBLE


def test_scope_is_resolved_by_trusted_validator_not_proposal_field():
    result = evaluate(scope_validator=lambda _proposal: False)
    assert result.verdict is TemplateVerdict.ABSTAIN
    assert result.retraining_bucket is RetrainingBucket.ABSTAIN_ISOLATED


def test_scope_validator_exception_abstains():
    def broken(_proposal):
        raise RuntimeError("registry unavailable")
    result = evaluate(scope_validator=broken)
    assert result.verdict is TemplateVerdict.ABSTAIN


@pytest.mark.parametrize("confidence", [math.nan, math.inf, -math.inf, -0.1, 1.1, True])
def test_invalid_confidence_abstains(confidence):
    result = evaluate(proposal(confidence=confidence))
    assert result.verdict is TemplateVerdict.ABSTAIN


def test_low_confidence_abstains_but_confidence_never_proves_feasibility():
    low = evaluate(proposal(confidence=0.5))
    assert low.verdict is TemplateVerdict.ABSTAIN
    # High confidence does not override a deterministic failure.
    high = evaluate(proposal(confidence=1.0, params={"demand_kn": 120.0, "capacity_kn": 100.0}))
    assert high.verdict is TemplateVerdict.FAIL


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, True])
def test_nonfinite_or_boolean_parameters_abstain(bad):
    result = evaluate(proposal(params={"demand_kn": bad, "capacity_kn": 100.0}))
    assert result.verdict is TemplateVerdict.ABSTAIN


@pytest.mark.parametrize("bad", [-1.0, math.nan, math.inf, -math.inf, True])
def test_invalid_box_radii_abstain(bad):
    result = evaluate(proposal(box_radii={"demand_kn": bad, "capacity_kn": 0.0}))
    assert result.verdict is TemplateVerdict.ABSTAIN


def test_negative_radius_never_reduces_uncertainty_or_improves_dcr():
    result = evaluate(proposal(box_radii={"demand_kn": -100.0, "capacity_kn": 0.0}))
    assert result.verdict is TemplateVerdict.ABSTAIN


def test_missing_lipschitz_bound_abstains_instead_of_assuming_zero():
    result = evaluate(lipschitz_bounds={"demand_kn": 0.001})
    assert result.verdict is TemplateVerdict.ABSTAIN
    assert "LIPSCHITZ_BOUNDS_INCOMPLETE_OR_EXTRA" in result.reasons


@pytest.mark.parametrize("bounds", [
    {"demand_kn": math.nan, "capacity_kn": 0.0},
    {"demand_kn": math.inf, "capacity_kn": 0.0},
    {"demand_kn": -0.1, "capacity_kn": 0.0},
])
def test_invalid_lipschitz_bounds_abstain(bounds):
    assert evaluate(lipschitz_bounds=bounds).verdict is TemplateVerdict.ABSTAIN


def test_box_axes_must_match_parameter_axes():
    result = evaluate(proposal(box_radii={"demand_kn": 2.0}))
    assert result.verdict is TemplateVerdict.ABSTAIN


def test_enclosure_exceeding_limit_is_fail_not_pass():
    result = evaluate(
        proposal(box_radii={"demand_kn": 30.0, "capacity_kn": 0.0}),
        lipschitz_bounds={"demand_kn": 0.01, "capacity_kn": 0.0},
    )
    assert result.verdict is TemplateVerdict.FAIL
    assert result.worst_case_dcr == pytest.approx(1.1)
    assert result.retraining_bucket is RetrainingBucket.VERIFIED_FAIL


def test_deterministic_code_failure_is_fail_even_if_enclosure_is_small():
    result = evaluate(
        proposal(params={"demand_kn": 120.0, "capacity_kn": 100.0}),
        lipschitz_bounds={"demand_kn": 0.0, "capacity_kn": 0.0},
    )
    assert result.verdict is TemplateVerdict.FAIL


def test_nonfinite_center_dcr_abstains():
    result = evaluate(check_fn=lambda _params: EnclosureCheck(True, math.inf))
    assert result.verdict is TemplateVerdict.ABSTAIN


def test_check_exception_abstains():
    def broken(_params):
        raise ArithmeticError("solver failed")
    result = evaluate(check_fn=broken)
    assert result.verdict is TemplateVerdict.ABSTAIN


def test_probe_budget_exhaustion_abstains_before_solver():
    calls = {"n": 0}
    def spy(params):
        calls["n"] += 1
        return check(params)
    result = evaluate(check_fn=spy, probes_used=17, max_probes=16)
    assert result.verdict is TemplateVerdict.ABSTAIN
    assert calls["n"] == 0


def test_invalid_gate_configuration_abstains():
    assert evaluate(limit_tau=math.nan).verdict is TemplateVerdict.ABSTAIN
    assert evaluate(min_confidence=math.inf).verdict is TemplateVerdict.ABSTAIN


def test_unvalidated_lipschitz_bounds_abstain():
    result = evaluate(lipschitz_validator=lambda _p, _r, _l: False)
    assert result.verdict is TemplateVerdict.ABSTAIN
    assert result.retraining_bucket is RetrainingBucket.ABSTAIN_ISOLATED


def test_lipschitz_validator_exception_abstains():
    def broken(_params, _radii, _bounds):
        raise RuntimeError("certificate store unavailable")
    result = evaluate(lipschitz_validator=broken)
    assert result.verdict is TemplateVerdict.ABSTAIN


def test_retryable_exception_can_be_propagated_to_outer_execution_controller():
    from cal.agent_execution import RunnerTimeoutError

    def timed_out(_params):
        raise RunnerTimeoutError("solver timeout")

    with pytest.raises(RunnerTimeoutError):
        evaluate(
            check_fn=timed_out,
            propagate_exceptions=(RunnerTimeoutError,),
        )


def test_unclassified_exception_still_abstains_by_default():
    def unavailable(_params):
        raise RuntimeError("reference unavailable")

    result = evaluate(check_fn=unavailable)
    assert result.verdict is TemplateVerdict.ABSTAIN
    assert "DETERMINISTIC_CHECK_ERROR:RuntimeError" in result.reasons
