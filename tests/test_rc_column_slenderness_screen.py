import math
import pytest
from pydantic import ValidationError

from tessera_core.rc_column_slenderness_screen import (
    AxisSlendernessInput, evaluate_axis_slenderness
)
from tessera_core.rc_column_slenderness_screen_verifier import (
    independently_verify_axis_slenderness,
)


def inp(*, frame="BRACED", lu=3000.0, m1=-0.5, m2=1.0, k=1.0,
        method="RECTANGULAR_030H", transverse=False, axis="X"):
    kw = dict(axis=axis, frame_classification=frame, unsupported_length_mm=lu,
              effective_length_factor=k, radius_method=method,
              end_moment_1_kNm=m1, end_moment_2_kNm=m2,
              transverse_load_between_supports=transverse,
              source_record_id="MODEL-1", review_record_id="REVIEW-1")
    if method == "RECTANGULAR_030H":
        kw["dimension_in_axis_direction_mm"] = 400.0
    elif method == "CIRCULAR_025D":
        kw["diameter_mm"] = 500.0
    else:
        kw.update(gross_I_mm4=1_920_000_000.0, gross_A_mm2=160_000.0)
    return AxisSlendernessInput(**kw)


@pytest.mark.parametrize("m1,lu,limit,status", [
    (-0.5, 3000.0, 28.0, "SCREENED_NEGLECT"),
    (0.5, 3000.0, 40.0, "SCREENED_NEGLECT"),
    (1.0, 5040.0, 40.0, "SECOND_ORDER_REQUIRED"),
])
def test_braced_cases(m1, lu, limit, status):
    r = evaluate_axis_slenderness(inp(m1=m1, lu=lu))
    assert r.governing_limit == pytest.approx(limit)
    assert r.status == status


def test_sway_boundary_and_above():
    assert evaluate_axis_slenderness(inp(frame="SWAY", lu=2640)).status == "SCREENED_NEGLECT"
    assert evaluate_axis_slenderness(inp(frame="SWAY", lu=2641)).status == "SECOND_ORDER_REQUIRED"


def test_ratio_below_unconfirmed_clamp_abstains():
    r = evaluate_axis_slenderness(inp(m1=-1.0, lu=3600))
    assert r.status == "ABSTAIN"
    assert r.reason_codes == ("SLENDERNESS_MOMENT_RATIO_LOWER_BOUND_REQUIRES_REVIEW",)


def test_circular_radius_boundary():
    r = evaluate_axis_slenderness(inp(method="CIRCULAR_025D", m1=0.0, lu=4250))
    assert r.radius_of_gyration_mm == pytest.approx(125.0)
    assert r.governing_limit == pytest.approx(34.0)
    assert r.status == "SCREENED_NEGLECT"


@pytest.mark.parametrize("kwargs,reason", [
    ({"m1": 2.0, "m2": 1.0}, "SLENDERNESS_M1_EXCEEDS_M2"),
    ({"m1": 0.0, "m2": 0.0}, "SLENDERNESS_M2_ZERO_REQUIRES_REVIEW"),
    ({"frame": "SWAY", "k": 0.9}, "SLENDERNESS_SWAY_K_BELOW_ONE"),
])
def test_invalid_inputs_rejected(kwargs, reason):
    with pytest.raises(ValidationError, match=reason):
        inp(**kwargs)


def test_transverse_load_abstains_pending_review():
    r = evaluate_axis_slenderness(inp(transverse=True))
    assert r.status == "ABSTAIN"
    assert r.reason_codes == ("SLENDERNESS_TRANSVERSE_LOAD_RULE_REQUIRES_REVIEW",)


def test_independent_reference_reproduces_result():
    i = inp()
    r = evaluate_axis_slenderness(i)
    ref = independently_verify_axis_slenderness(i.model_dump(mode="json"), r.model_dump(mode="json"))
    assert ref["verified"] is True
    assert ref["aci_code_compliance"] == "NOT_ASSESSED"


def test_independent_reference_detects_tampering():
    i = inp()
    r = evaluate_axis_slenderness(i).model_dump(mode="json")
    r["slenderness_ratio"] += 1.0
    ref = independently_verify_axis_slenderness(i.model_dump(mode="json"), r)
    assert ref["verified"] is False


def test_axis_swap_with_geometry_swap_preserves_metrics():
    x = inp(axis="X", lu=3000)
    y = inp(axis="Y", lu=3000)
    rx, ry = evaluate_axis_slenderness(x), evaluate_axis_slenderness(y)
    assert rx.slenderness_ratio == pytest.approx(ry.slenderness_ratio)
    assert rx.governing_limit == ry.governing_limit
    assert rx.status == ry.status
