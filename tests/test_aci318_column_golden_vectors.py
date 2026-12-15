"""Synthetic CAL-GV-ACI318-25-COL aggregation golden vectors.

These fixtures test schema/aggregation semantics only. Their engineering
inputs, capacities, clause mappings and expected ratios are not ACI-validated.
"""
from itertools import permutations

import pytest

from tessera_core.rc_column_reference_models import (
    ClauseCheckResult,
    Quantity,
    aggregate_clause_results,
)


def _row(clause_id, category, status, demand, capacity, unit, ratio, margin,
         reason, *, axis=None, combo="1.2D+1.6L"):
    return ClauseCheckResult(
        clause_id=clause_id,
        category=category,
        axis=axis,
        load_combo_id=combo,
        required=True,
        status=status,
        verification_status="INDEPENDENTLY_REPRODUCED",
        reason_code=reason,
        demand=Quantity(value=demand, unit=unit) if demand is not None else None,
        capacity=Quantity(value=capacity, unit=unit) if capacity is not None else None,
        ratio_definition="DEMAND_OVER_CAPACITY" if ratio is not None else None,
        ratio=ratio,
        margin=margin,
    )


def _abstain(clause_id, category, reason, *, axis="X"):
    return ClauseCheckResult(
        clause_id=clause_id,
        category=category,
        axis=axis,
        load_combo_id="1.2D+1.6L",
        required=True,
        status="ABSTAIN",
        verification_status="NOT_VERIFIED",
        reason_code=reason,
    )


def _gv01():
    return [
        _row("ACI-318-25-6.6.4.5-non-slender-check", "SLENDERNESS",
             "PASS", 18.4, 34.1, "1", 0.5396, 0.4604,
             "PASS_NON_SLENDER_WITHIN_LIMIT", axis="XY"),
        _row("ACI-318-25-22.4.2-axial-cap", "AXIAL_CAP",
             "PASS", 1800.0, 5400.0, "kN", 0.3333, 0.6667,
             "PASS_AXIAL_BELOW_CAP", axis="XY"),
        _row("ACI-318-25-22.4.2-biaxial-pmxmy", "BIAXIAL_PM",
             "PASS", 0.85, 1.0, "1", 0.85, 0.15,
             "PASS_BIAXIAL_INTERACTION", axis="XY"),
        _row("ACI-318-25-22.5-shear-strength", "SHEAR",
             "PASS", 210.0, 420.0, "kN", 0.5, 0.5,
             "PASS_SHEAR_CAPACITY", axis="X"),
        _row("ACI-318-25-25.7.2-transverse-ties", "DETAILING",
             "PASS", 150.0, 320.0, "mm", 0.4688, 0.5312,
             "PASS_TIE_SPACING_COMPLIANT", axis="XY", combo=None),
    ]


def _gv02():
    return [
        _row("ACI-318-25-22.4.2-biaxial-pmxmy", "BIAXIAL_PM",
             "FAIL", 1.05, 1.0, "1", 1.05, -0.05,
             "FAIL_BIAXIAL_INTERACTION_EXCEEDED", axis="XY"),
        _row("ACI-318-25-25.7.2-transverse-ties", "DETAILING",
             "FAIL", 400.0, 320.0, "mm", 1.25, -0.25,
             "FAIL_TIE_SPACING_EXCEEDS_MAX", axis="XY", combo=None),
    ]


def _gv03():
    return [
        _row("ACI-318-25-22.4.2-axial-cap", "AXIAL_CAP",
             "PASS", 4380.0, 4380.0, "kN", 1.0, 0.0,
             "PASS_EXACT_AXIAL_CAP_BOUNDARY", axis="XY"),
        _row("ACI-318-25-22.4.2-biaxial-pmxmy", "BIAXIAL_PM",
             "PASS", 0.72, 1.0, "1", 0.72, 0.28,
             "PASS_BIAXIAL_INTERACTION", axis="XY"),
    ]


def _gv04():
    return [
        _abstain("ACI-318-25-6.6.4-second-order-magnifier", "SLENDERNESS",
                 "ABSTAIN_SOLVER_NON_CONVERGENT"),
        _row("ACI-318-25-22.5-shear-strength", "SHEAR",
             "FAIL", 390.0, 348.21, "kN", 1.12, -0.12,
             "FAIL_SHEAR_CAPACITY_EXCEEDED", axis="X"),
    ]


def _gv05():
    return [
        _row("ACI-318-25-22.4.2-biaxial-pmxmy", "BIAXIAL_PM",
             "FAIL", 1.1, 1.0, "1", 1.1, -0.1,
             "FAIL_BIAXIAL_INTERACTION_EXCEEDED", axis="XY"),
        _row("ACI-318-25-22.5-shear-strength", "SHEAR",
             "FAIL", 330.0, 300.0, "kN", 1.1, -0.1,
             "FAIL_SHEAR_CAPACITY_EXCEEDED", axis="X"),
    ]


@pytest.mark.parametrize(
    "vector_id,builder,verdict,governing_clause,governing_margin",
    [
        ("GV-01", _gv01, "PASS",
         "ACI-318-25-22.4.2-biaxial-pmxmy", 0.15),
        ("GV-02", _gv02, "FAIL",
         "ACI-318-25-25.7.2-transverse-ties", -0.25),
        ("GV-03", _gv03, "PASS",
         "ACI-318-25-22.4.2-axial-cap", 0.0),
        ("GV-04", _gv04, "ABSTAIN",
         "ACI-318-25-6.6.4-second-order-magnifier", None),
        ("GV-05", _gv05, "FAIL",
         "ACI-318-25-22.4.2-biaxial-pmxmy", -0.1),
    ],
)
def test_aci318_column_golden_vector(
    vector_id, builder, verdict, governing_clause, governing_margin
):
    rows = builder()
    summary = aggregate_clause_results(
        rows, required_clause_ids=[row.clause_id for row in rows]
    )
    assert summary.verdict == verdict, vector_id
    assert summary.governing_clause_id == governing_clause, vector_id
    assert summary.governing_margin == governing_margin, vector_id


def test_gv02_and_gv05_are_order_invariant():
    for builder in (_gv02, _gv05):
        original = builder()
        expected = aggregate_clause_results(
            original, required_clause_ids=[row.clause_id for row in original]
        )
        for ordered in (list(reversed(original)), *permutations(original)):
            actual = aggregate_clause_results(
                list(ordered),
                required_clause_ids=[row.clause_id for row in original],
            )
            assert actual.verdict == expected.verdict
            assert actual.governing_clause_id == expected.governing_clause_id
            assert actual.governing_margin == expected.governing_margin


def test_gv04_retains_verified_failure_while_abstaining():
    rows = _gv04()
    summary = aggregate_clause_results(
        rows, required_clause_ids=[row.clause_id for row in rows]
    )
    assert summary.verdict == "ABSTAIN"
    assert summary.governing_clause_id == "ACI-318-25-6.6.4-second-order-magnifier"
    assert summary.governing_margin is None
    assert summary.governing_failure_clause_id == "ACI-318-25-22.5-shear-strength"
    assert summary.governing_abstain_clause_id == "ACI-318-25-6.6.4-second-order-magnifier"
