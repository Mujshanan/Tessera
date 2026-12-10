from dataclasses import replace

import pytest

from tessera_core.code_checks import CodeCheckResult, CodeCheckStatus


def result(**overrides):
    values = {
        "check_id": "MEMBER-1-TENSION",
        "provision": "AISC 360-22 D2",
        "limit_state": "TENSION",
        "status": CodeCheckStatus.PASS,
        "design_basis_fingerprint": "a" * 64,
        "model_fingerprint": "b" * 64,
        "method_id": "tessera.aisc.tension",
        "method_version": "0.1",
        "explanation": "Demand is below the declared available strength.",
        "demand": 100.0,
        "capacity": 125.0,
        "utilization": 0.8,
        "unit": "kN",
        "evidence_refs": ("solver-run:RUN-001",),
        "assumptions": ("Axial force only",),
        "limitations": ("Connection design is outside this check",),
    }
    values.update(overrides)
    return CodeCheckResult(**values)


def test_pass_result_is_traceable_and_consistent():
    result().validate()


def test_fail_result_requires_utilization_above_one():
    result().validate()
    with pytest.raises(ValueError, match="STATUS_INCONSISTENT"):
        replace(result(), status=CodeCheckStatus.FAIL).validate()
    replace(result(), status=CodeCheckStatus.FAIL, demand=130.0,
            utilization=1.04).validate()


def test_utilization_must_match_demand_and_capacity():
    with pytest.raises(ValueError, match="UTILIZATION_INCONSISTENT"):
        replace(result(), utilization=0.7).validate()


def test_unevaluated_check_cannot_claim_numeric_result():
    item = result(status=CodeCheckStatus.NOT_EVALUATED, demand=None,
                  capacity=None, utilization=None, unit=None)
    item.validate()
    with pytest.raises(ValueError, match="CANNOT_CARRY_RATIO"):
        replace(item, utilization=0.1).validate()


def test_invalid_fingerprint_and_nonfinite_values_are_rejected():
    with pytest.raises(ValueError, match="MODEL_FINGERPRINT_INVALID"):
        replace(result(), model_fingerprint="not-a-hash").validate()
    with pytest.raises(ValueError, match="FINITE_NONNEGATIVE"):
        replace(result(), demand=float("nan")).validate()
