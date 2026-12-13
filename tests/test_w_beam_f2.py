import math

import pytest

from tessera_core.w_beam_f2 import (
    WBeamF2CalculationError,
    calculate_w_beam_f2,
)
from tessera_core.w_beam_f2_contract import WBeamF2Input
from tessera_core.w_beam_f2_verifier import (
    WBeamF2VerificationError,
    verify_w_beam_f2,
)


HASH_A = "a" * 64
HASH_B = "b" * 64
INCH = 0.0254
KSI_PA = 6_894_757.293168
KIP_FT_NM = 1_355.8179483314


def make_cb(segment_id, lb_ft, demand_kip_ft, ratios):
    return {
        "segment_id": segment_id,
        "source_result_sha256": HASH_B,
        "unbraced_segment_start_m": 0.0,
        "unbraced_segment_end_m": lb_ft * 12 * INCH,
        "m_max_abs_nm": demand_kip_ft * KIP_FT_NM,
        "m_quarter_abs_nm": demand_kip_ft * KIP_FT_NM * ratios[0],
        "m_midspan_abs_nm": demand_kip_ft * KIP_FT_NM * ratios[1],
        "m_three_quarter_abs_nm": demand_kip_ft * KIP_FT_NM * ratios[2],
        "derivation_method": "AISC_F1_1_FROM_ANALYSIS_MOMENT_DIAGRAM",
    }


def make_input(*, example, method="LRFD", pending=False, lb_ft=None, demand=None):
    if example == "F.1-2B":
        lb_ft = 11.7 if lb_ft is None else lb_ft
        ratios = (0.972, 1.0, 0.972)
        default_demand = 266.0 if method == "LRFD" else 184.0
        segment = "W18X50-CENTER"
    elif example == "F.1-3B":
        lb_ft = 17.5 if lb_ft is None else lb_ft
        ratios = (0.438, 0.750, 0.938)
        default_demand = 266.0 if method == "LRFD" else 184.0
        segment = "W18X50-HALF"
    else:
        raise ValueError(example)
    demand = default_demand if demand is None else demand
    cb = make_cb(segment, lb_ft, demand, ratios) if demand > 0 else None
    disposition = "PENDING" if pending else "ACCEPTED"
    payload = {
        "template_id": "w_beam_aisc360_f2",
        "template_version": "0.1.0",
        "code_edition": "AISC 360-22",
        "project_id": "AISC-COMPANION-V16",
        "revision_id": "V16.0",
        "run_id": example,
        "member_id": "W18X50",
        "section_id": "W18X50",
        "section_catalog_record_id": "AISC-V16-W18X50",
        "catalog_manifest_sha256": HASH_A,
        "material_id": "A992",
        "material_standard": "ASTM A992/A992M",
        "material_grade": "50",
        "fy_pa": 50 * KSI_PA,
        "elastic_modulus_pa": 29000 * KSI_PA,
        "material_evidence": {
            "source_sha256": HASH_A,
            "description": "AISC Companion identifies ASTM A992/A992M, Fy 50 ksi.",
            "reviewer_disposition": disposition,
        },
        "section_properties": {
            "shape_family": "W",
            "manufacturing_process": "ROLLED",
            "symmetry": "DOUBLY_SYMMETRIC",
            "is_modified": False,
            "bf_m": 7.50 * INCH,
            "tf_m": 0.570 * INCH,
            "tw_m": 0.355 * INCH,
            "d_m": 18.0 * INCH,
            "kdes_m": 0.972 * INCH,
            "ho_m": 17.4 * INCH,
            "Zx_m3": 101.0 * INCH**3,
            "Sx_m3": 88.9 * INCH**3,
            "ry_m": 1.65 * INCH,
            "Iy_m4": 40.1 * INCH**4,
            "Cw_m6": 3040.0 * INCH**6,
            "J_m4": 1.24 * INCH**4,
            "evidence": {
                "source_sha256": HASH_A,
                "description": "W18x50 properties from AISC v16.0 record; source verification remains required.",
                "reviewer_disposition": disposition,
            },
        },
        "design_method": method,
        "bending_axis": "major_x",
        "unbraced_length_m": lb_ft * 12 * INCH,
        "cb_moment_diagram": cb,
        "mu_nm": demand * KIP_FT_NM if method == "LRFD" else None,
        "ma_nm": demand * KIP_FT_NM if method == "ASD" else None,
        "moment_diagram_evidence": {
            "source_sha256": HASH_B,
            "description": "Companion moment diagram ordinates normalized to segment maximum.",
            "reviewer_disposition": disposition,
        },
        "restraint_evidence": {
            "source_sha256": HASH_A,
            "description": "Companion bracing layout; project restraint verification not implied.",
            "reviewer_disposition": disposition,
        },
        "analysis_identity": {
            "solver": "Companion worked example",
            "solver_version": "V16.0",
            "model_fingerprint_sha256": HASH_A,
            "result_sha256": HASH_B,
            "load_combination_id": "COMPANION-FLEXURE",
        },
    }
    return WBeamF2Input.model_validate(payload)


def test_companion_f12b_inelastic_ltb_matches_published_rounded_result():
    result = calculate_w_beam_f2(make_input(example="F.1-2B"))
    assert result.ltb_branch == "INELASTIC_LTB_F2_2"
    assert result.cb == pytest.approx(1.01362, rel=2e-4)
    assert result.lp_m / (12 * INCH) == pytest.approx(5.83, abs=0.02)
    assert result.lr_m / (12 * INCH) == pytest.approx(16.9, abs=0.1)
    # AISC example reports 338 kip-ft after rounding its intermediate values.
    assert result.mn_nm / KIP_FT_NM == pytest.approx(338.0, rel=0.01)
    assert result.available_moment_nm / KIP_FT_NM == pytest.approx(304.0, rel=0.01)
    assert result.calculation_status == "CALCULATION_ONLY_PENDING_INDEPENDENT_VERIFICATION"


def test_companion_f13b_elastic_ltb_matches_published_rounded_result():
    result = calculate_w_beam_f2(make_input(example="F.1-3B"))
    assert result.ltb_branch == "ELASTIC_LTB_F2_3_F2_4"
    assert result.cb == pytest.approx(1.2983, rel=2e-4)
    assert result.fcr_pa / KSI_PA == pytest.approx(43.2, abs=0.1)
    assert result.mn_nm / KIP_FT_NM == pytest.approx(320.0, abs=0.5)
    assert result.available_moment_nm / KIP_FT_NM == pytest.approx(288.0, abs=0.6)


def test_asd_available_strength_uses_omega_b():
    result = calculate_w_beam_f2(make_input(example="F.1-2B", method="ASD"))
    assert result.resistance_factor_or_safety_factor == 1.67
    assert result.available_moment_nm / KIP_FT_NM == pytest.approx(202.0, rel=0.01)


def test_zero_demand_needs_no_cb_and_has_zero_dcr():
    result = calculate_w_beam_f2(make_input(example="F.1-2B", demand=0.0))
    assert result.cb == 1.0
    assert result.demand_capacity_ratio == 0.0


def test_pending_evidence_blocks_calculation():
    with pytest.raises(WBeamF2CalculationError, match="REQUIRED_EVIDENCE_NOT_ACCEPTED"):
        calculate_w_beam_f2(make_input(example="F.1-2B", pending=True))


def test_noncompact_flange_is_outside_f2_domain():
    value = make_input(example="F.1-2B")
    payload = value.model_dump(mode="python")
    payload["section_properties"]["tf_m"] = 0.001
    payload["section_properties"]["ho_m"] = (
        payload["section_properties"]["d_m"] - payload["section_properties"]["tf_m"]
    )
    altered = WBeamF2Input.model_validate(payload)
    with pytest.raises(WBeamF2CalculationError, match="SECTION_OUTSIDE_COMPACT_F2_DOMAIN"):
        calculate_w_beam_f2(altered)


def test_branch_at_lp_is_yielding_only():
    base = make_input(example="F.1-2B")
    # Use the computed Lp for an exact branch-boundary test.
    payload = base.model_dump(mode="python")
    lp_m = calculate_w_beam_f2(base).lp_m
    payload["unbraced_length_m"] = lp_m
    payload["cb_moment_diagram"]["unbraced_segment_end_m"] = lp_m
    # Preserve segment demand and ordinates; Cb is independent of segment length.
    value = WBeamF2Input.model_validate(payload)
    result = calculate_w_beam_f2(value)
    assert result.ltb_branch == "YIELDING_ONLY_LB_LE_LP"


def test_branch_at_lr_is_inelastic():
    base = make_input(example="F.1-2B")
    result0 = calculate_w_beam_f2(base)
    payload = base.model_dump(mode="python")
    payload["unbraced_length_m"] = result0.lr_m
    payload["cb_moment_diagram"]["unbraced_segment_end_m"] = result0.lr_m
    value = WBeamF2Input.model_validate(payload)
    result = calculate_w_beam_f2(value)
    assert result.ltb_branch == "INELASTIC_LTB_F2_2"


def test_independent_verifier_recomputes_and_agrees_with_production_result():
    value = make_input(example="F.1-3B")
    production = calculate_w_beam_f2(value).as_dict()
    verification = verify_w_beam_f2(value, production)
    assert verification["independent_calculation_agrees"] is True
    assert verification["engineering_approval"] == "NOT_PROVIDED"
    assert verification["cal_disposition"] == "NOT_ISSUED_BY_THIS_VERIFIER"


def test_independent_verifier_detects_tampered_production_result():
    value = make_input(example="F.1-2B")
    production = calculate_w_beam_f2(value).as_dict()
    production["mn_nm"] = float(production["mn_nm"]) * 1.01
    verification = verify_w_beam_f2(value, production)
    assert verification["independent_calculation_agrees"] is False
    assert verification["checks"]["mn_nm"] is False


def test_branch_immediately_above_lr_is_elastic():
    base = make_input(example="F.1-2B")
    result0 = calculate_w_beam_f2(base)
    lb = result0.lr_m + 1e-8
    payload = base.model_dump(mode="python")
    payload["unbraced_length_m"] = lb
    payload["cb_moment_diagram"]["unbraced_segment_end_m"] = lb
    value = WBeamF2Input.model_validate(payload)
    result = calculate_w_beam_f2(value)
    assert result.ltb_branch == "ELASTIC_LTB_F2_3_F2_4"


def test_flange_compactness_boundary_is_inclusive():
    value = make_input(example="F.1-2B")
    payload = value.model_dump(mode="python")
    limit = 0.38 * math.sqrt(value.elastic_modulus_pa / value.fy_pa)
    payload["section_properties"]["tf_m"] = (
        payload["section_properties"]["bf_m"] / (2.0 * limit) * (1.0 + 1e-12)
    )
    payload["section_properties"]["ho_m"] = (
        payload["section_properties"]["d_m"] - payload["section_properties"]["tf_m"]
    )
    boundary = WBeamF2Input.model_validate(payload)
    result = calculate_w_beam_f2(boundary)
    assert result.lambda_flange == pytest.approx(result.lambda_flange_p)


def test_web_compactness_boundary_is_inclusive():
    value = make_input(example="F.1-2B")
    payload = value.model_dump(mode="python")
    limit = 3.76 * math.sqrt(value.elastic_modulus_pa / value.fy_pa)
    h_b4 = (
        payload["section_properties"]["d_m"]
        - 2.0 * payload["section_properties"]["kdes_m"]
    )
    payload["section_properties"]["tw_m"] = h_b4 / limit * (1.0 + 1e-12)
    boundary = WBeamF2Input.model_validate(payload)
    result = calculate_w_beam_f2(boundary)
    assert result.lambda_web == pytest.approx(result.lambda_web_p)


def test_independent_verifier_abstains_on_pending_evidence():
    value = make_input(example="F.1-2B", pending=True)
    claimed = calculate_w_beam_f2(
        make_input(example="F.1-2B")
    ).as_dict()
    with pytest.raises(WBeamF2VerificationError, match="REQUIRED_EVIDENCE_NOT_ACCEPTED"):
        verify_w_beam_f2(value, claimed)
