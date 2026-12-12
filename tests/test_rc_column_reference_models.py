import pytest
from pydantic import ValidationError

from tessera_core.rc_column_reference_models import (
    ClauseCheckResult,
    Quantity,
    aggregate_clause_results,
)


def result(clause_id, status, margin, *, verification="INDEPENDENTLY_REPRODUCED",
           required=True, reason_code=None, applicability_reason=None):
    return ClauseCheckResult(
        clause_id=clause_id,
        category="BIAXIAL_PM",
        required=required,
        status=status,
        verification_status=verification,
        reason_code=reason_code,
        applicability_reason=applicability_reason,
        ratio_definition="DEMAND_OVER_CAPACITY" if margin is not None else None,
        ratio=(1.0 - margin) if margin is not None else None,
        margin=margin,
    )


def test_quantity_requires_explicit_unit_and_finite_value():
    assert Quantity(value=1200.0, unit="kN").unit == "kN"
    with pytest.raises(ValidationError):
        Quantity(value=float("inf"), unit="kN")


def test_clause_result_rejects_inconsistent_margin_and_ratio():
    with pytest.raises(ValidationError, match="MARGIN_RATIO_INCONSISTENT"):
        ClauseCheckResult(
            clause_id="22.4.5",
            category="BIAXIAL_PM",
            required=True,
            status="FAIL",
            verification_status="INDEPENDENTLY_REPRODUCED",
            ratio_definition="DEMAND_OVER_CAPACITY",
            ratio=1.06,
            margin=-0.05,
        )


def test_clause_result_rejects_mixed_demand_capacity_units():
    with pytest.raises(ValidationError, match="DEMAND_CAPACITY_UNIT_MISMATCH"):
        ClauseCheckResult(
            clause_id="V-01",
            category="SHEAR",
            required=True,
            status="PASS",
            verification_status="VERIFIED",
            demand=Quantity(value=80.0, unit="kN"),
            capacity=Quantity(value=100.0, unit="N"),
            ratio_definition="DEMAND_OVER_CAPACITY",
            ratio=0.8,
            margin=0.2,
        )


def test_fail_and_required_abstain_are_both_retained():
    rows = [
        result("22.4.5", "FAIL", -0.06),
        result("6.6.4", "ABSTAIN", None, reason_code="SECOND_ORDER_INPUT_MISSING"),
        result("10.7", "PASS", 0.18),
    ]
    summary = aggregate_clause_results(
        rows, required_clause_ids=["22.4.5", "6.6.4", "10.7"]
    )
    assert summary.verdict == "ABSTAIN"
    assert summary.governing_failure_clause_id == "22.4.5"
    assert summary.governing_abstain_clause_id == "6.6.4"
    assert summary.tightest_pass_clause_id == "10.7"


def test_governing_failure_is_smallest_margin_then_stable_clause_key():
    rows = [
        result("22.4.5", "FAIL", -0.06),
        result("22.4.4", "FAIL", -0.06),
        result("10.7", "PASS", 0.18),
    ]
    summary = aggregate_clause_results(rows, required_clause_ids=[
        "22.4.5", "22.4.4", "10.7"
    ])
    assert summary.verdict == "FAIL"
    assert summary.governing_failure_clause_id == "22.4.4"


def test_missing_required_clause_forces_abstain():
    summary = aggregate_clause_results(
        [result("22.4.5", "PASS", 0.1)],
        required_clause_ids=["22.4.5", "6.6.4"],
    )
    assert summary.verdict == "ABSTAIN"
    assert summary.missing_required_clause_ids == ("6.6.4",)
    assert summary.governing_abstain_clause_id == "6.6.4"


def test_unverified_required_failure_does_not_become_authoritative_fail():
    row = result("22.4.5", "FAIL", -0.06, verification="NOT_VERIFIED")
    summary = aggregate_clause_results([row], required_clause_ids=["22.4.5"])
    assert summary.verdict == "ABSTAIN"
    assert summary.governing_failure_clause_id is None
    assert summary.governing_abstain_clause_id == "22.4.5"


def test_documented_not_applicable_result_does_not_block():
    row = result(
        "6.6.4.5", "NOT_APPLICABLE", None,
        applicability_reason="Applicability excluded by reviewed analysis-method contract.",
    )
    summary = aggregate_clause_results([row], required_clause_ids=["6.6.4.5"])
    assert summary.verdict == "PASS"


def test_duplicate_clause_ids_are_rejected():
    rows = [result("22.4.5", "PASS", 0.1), result("22.4.5", "PASS", 0.2)]
    with pytest.raises(ValueError, match="DUPLICATE_CLAUSE_RESULT_ID"):
        aggregate_clause_results(rows, required_clause_ids=["22.4.5"])
