import json
import math

import pytest

from tessera_core.aci318_balanced import (
    derive_aci318_balanced_phi_inputs_candidate,
)
from tessera_core.aci318_section import ACI318SectionParameters
from tessera_core.aci318_section_verifier import (
    independently_evaluate_aci_nominal_section,
)
from tessera_core.rc_column import RCColumnDesignInput


def _design():
    payload = {
        "schema_id": "TESSERA-RC-COLUMN-INPUT-0.2",
        "project_id": "CC-001",
        "revision_id": "BALANCED-PHI-TEST",
        "design_code": "ACI318-25",
        "design_code_edition": "2025",
        "jurisdiction_and_amendments": "Synthetic test only",
        "width_mm": 500.0,
        "depth_mm": 350.0,
        "unsupported_height_mm": 3300.0,
        "effective_height_mm": 2475.0,
        "effective_height_basis": "Synthetic test only",
        "frame_classification": "BRACED",
        "top_restraint": "FIXED",
        "bottom_restraint": "FIXED",
        "concrete_specified_compressive_strength_mpa": 30.0,
        "reinforcement_specified_yield_strength_mpa": 460.0,
        "longitudinal_bar_diameter_mm": 20.0,
        "longitudinal_bar_coordinates": [
            {"x_mm": -180.0, "y_mm": -110.0},
            {"x_mm": -20.0, "y_mm": -110.0},
            {"x_mm": 160.0, "y_mm": -110.0},
            {"x_mm": -180.0, "y_mm": 20.0},
            {"x_mm": 160.0, "y_mm": 20.0},
            {"x_mm": -180.0, "y_mm": 100.0},
            {"x_mm": -20.0, "y_mm": 100.0},
            {"x_mm": 160.0, "y_mm": 100.0},
        ],
        "nominal_cover_to_link_outer_face_mm": 40.0,
        "link_diameter_mm": 8.0,
        "link_spacing_mm": 200.0,
        "link_arrangement": "Synthetic test tie arrangement",
        "all_longitudinal_bars_laterally_restrained": True,
        "load_combination_id": "TEST-ONLY",
        "actions_are_factored_uls": True,
        "axial_compression_uls_kN": 1200.0,
        "mx_uls_kNm": 90.0,
        "my_uls_kNm": 45.0,
        "vx_uls_kN": 45.0,
        "vy_uls_kN": 25.0,
        "mx_end_1_uls_kNm": 90.0,
        "mx_end_2_uls_kNm": 90.0,
        "my_end_1_uls_kNm": 45.0,
        "my_end_2_uls_kNm": 45.0,
        "assumptions_and_sources": ["Synthetic software-test inputs only"],
    }
    return RCColumnDesignInput.model_validate_json(json.dumps(payload))


def _parameters():
    return ACI318SectionParameters(
        alpha1=0.80,
        beta1=0.75,
        epsilon_cu=0.003,
        steel_modulus_mpa=200000.0,
        parameter_source="SYNTHETIC-NOT-ACI-CODE-VALUES",
        review_status="UNREVIEWED",
    )


@pytest.mark.parametrize("angle", [0.0, math.pi / 4.0, math.pi / 2.0])
def test_balanced_phi_inputs_match_independent_section_reference(angle):
    design = _design()
    params = _parameters()
    actual = derive_aci318_balanced_phi_inputs_candidate(
        design, parameters=params, compression_angle_rad=angle
    )

    nx, ny = math.cos(angle), math.sin(angle)
    norm = math.hypot(nx, ny)
    nx, ny = nx / norm, ny / norm
    corners = [
        (-design.width_mm / 2.0, -design.depth_mm / 2.0),
        ( design.width_mm / 2.0, -design.depth_mm / 2.0),
        ( design.width_mm / 2.0,  design.depth_mm / 2.0),
        (-design.width_mm / 2.0,  design.depth_mm / 2.0),
    ]
    support = max(nx * x + ny * y for x, y in corners)
    d_t = max(
        support - (nx * bar.x_mm + ny * bar.y_mm)
        for bar in design.longitudinal_bar_coordinates
    )
    eps_ty = design.reinforcement_specified_yield_strength_mpa / params.steel_modulus_mpa
    c_bal = params.epsilon_cu * d_t / (params.epsilon_cu + eps_ty)

    reference = independently_evaluate_aci_nominal_section(
        design,
        alpha1=params.alpha1,
        beta1=params.beta1,
        epsilon_cu=params.epsilon_cu,
        steel_modulus_mpa=params.steel_modulus_mpa,
        neutral_axis_depth_mm=c_bal,
        compression_angle_rad=angle,
    )

    assert actual.yield_strain_limit_candidate == pytest.approx(eps_ty)
    assert actual.extreme_tension_bar_distance_mm == pytest.approx(d_t)
    assert actual.balanced_neutral_axis_depth_mm == pytest.approx(c_bal)
    assert actual.balanced_nominal_axial_strength_kN_candidate == pytest.approx(
        reference["pn_kN"], abs=1e-9
    )
    assert reference["maximum_tensile_steel_strain"] == pytest.approx(eps_ty, abs=1e-12)
    assert actual.one_tenth_fc_ag_kN_candidate == pytest.approx(
        0.1 * design.concrete_specified_compressive_strength_mpa
        * design.width_mm * design.depth_mm / 1000.0
    )
    assert actual.gross_area_mm2 == pytest.approx(175000.0)
    assert actual.status == "MECHANICS_DERIVED_CANDIDATE_NOT_CODE_APPROVED"


def test_balanced_candidate_rejects_nonfinite_angle():
    with pytest.raises(ValueError, match="ANGLE_MUST_BE_FINITE"):
        derive_aci318_balanced_phi_inputs_candidate(
            _design(), parameters=_parameters(), compression_angle_rad=float("nan")
        )

def test_balanced_strength_is_direction_specific_for_asymmetric_column():
    design = _design()
    params = _parameters()
    angles = (0.0, math.pi / 4.0, math.pi / 2.0)
    results = [
        derive_aci318_balanced_phi_inputs_candidate(
            design, parameters=params, compression_angle_rad=angle
        )
        for angle in angles
    ]

    # An asymmetric section/reinforcement layout must not silently collapse
    # all biaxial directions to one shared balanced axial strength.
    strengths = [item.balanced_nominal_axial_strength_kN_candidate for item in results]
    assert max(strengths) - min(strengths) > 1e-6
