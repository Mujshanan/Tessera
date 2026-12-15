import json

import pytest
from pydantic import ValidationError

from tessera_core.rc_column import RCColumnDesignInput, reinforcement_geometry_summary


def validate(payload):
    return RCColumnDesignInput.model_validate_json(json.dumps(payload))


def valid_column_payload():
    return {
        "schema_id": "TESSERA-RC-COLUMN-INPUT-0.2",
        "project_id": "CC-001",
        "revision_id": "R1",
        "design_code": "ACI318-25",
        "design_code_edition": "2025",
        "jurisdiction_and_amendments": "To be confirmed by project engineer",
        "width_mm": 400.0,
        "depth_mm": 400.0,
        "unsupported_height_mm": 3300.0,
        "effective_height_mm": 2475.0,
        "effective_height_basis": "Proposed 0.75 effective-length factor; subject to ACI 318-25 and restraint review",
        "frame_classification": "BRACED",
        "top_restraint": "FIXED",
        "bottom_restraint": "FIXED",
        "concrete_specified_compressive_strength_mpa": 30.0,
        "reinforcement_specified_yield_strength_mpa": 460.0,
        "longitudinal_bar_diameter_mm": 20.0,
        "longitudinal_bar_coordinates": [
            {"x_mm": -142.0, "y_mm": -142.0},
            {"x_mm": 0.0, "y_mm": -142.0},
            {"x_mm": 142.0, "y_mm": -142.0},
            {"x_mm": -142.0, "y_mm": 0.0},
            {"x_mm": 142.0, "y_mm": 0.0},
            {"x_mm": -142.0, "y_mm": 142.0},
            {"x_mm": 0.0, "y_mm": 142.0},
            {"x_mm": 142.0, "y_mm": 142.0},
        ],
        "nominal_cover_to_link_outer_face_mm": 40.0,
        "link_diameter_mm": 8.0,
        "link_spacing_mm": 200.0,
        "link_arrangement": "Closed links with crossties to restrain all intermediate bars; detail to be reviewed",
        "all_longitudinal_bars_laterally_restrained": True,
        "load_combination_id": "ULS-001",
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
        "assumptions_and_sources": [
            "Benchmark f'c = 30 MPa is a synthetic fixture, not approved project data; project specified strength must be confirmed",
            "End moments and reinforcement coordinates are provisional test values",
        ],
    }


def test_column_input_contract_is_strict_and_fingerprinted():
    payload = valid_column_payload()
    a = validate(payload)
    b = validate(payload)
    assert a.fingerprint() == b.fingerprint()
    assert len(a.fingerprint()) == 64


def test_changed_action_changes_input_fingerprint():
    payload = valid_column_payload()
    first = validate(payload)
    payload["mx_uls_kNm"] = 91.0
    second = validate(payload)
    assert first.fingerprint() != second.fingerprint()


def test_missing_end_moment_is_not_silently_defaulted():
    payload = valid_column_payload()
    del payload["mx_end_2_uls_kNm"]
    with pytest.raises(ValidationError):
        validate(payload)


def test_unknown_input_field_is_rejected():
    payload = valid_column_payload()
    payload["assume_effective_height_factor"] = 0.75
    with pytest.raises(ValidationError):
        validate(payload)


def test_duplicate_bar_coordinates_are_rejected():
    payload = valid_column_payload()
    payload["longitudinal_bar_coordinates"][1] = payload["longitudinal_bar_coordinates"][0]
    with pytest.raises(ValidationError, match="BAR_COORDINATES_DUPLICATE"):
        validate(payload)


def test_bar_outside_cover_geometry_is_rejected():
    payload = valid_column_payload()
    payload["longitudinal_bar_coordinates"][0] = {"x_mm": 190.0, "y_mm": 190.0}
    with pytest.raises(ValidationError, match="BAR_OUTSIDE_COVERED_SECTION"):
        validate(payload)


def test_unrestrained_longitudinal_bars_are_rejected():
    payload = valid_column_payload()
    payload["all_longitudinal_bars_laterally_restrained"] = False
    with pytest.raises(ValidationError, match="LATERAL_RESTRAINT_NOT_ESTABLISHED"):
        validate(payload)


def test_boolean_cannot_be_used_as_numeric_action():
    payload = valid_column_payload()
    payload["axial_compression_uls_kN"] = True
    with pytest.raises(ValidationError):
        validate(payload)


def test_reinforcement_geometry_summary_matches_analytic_symmetric_layout():
    design = validate(valid_column_payload())
    result = reinforcement_geometry_summary(design)

    import math

    bar_area = math.pi * 20.0**2 / 4.0
    assert result["bar_count"] == 8
    assert result["bar_area_mm2"] == pytest.approx(bar_area)
    assert result["longitudinal_steel_area_mm2"] == pytest.approx(8.0 * bar_area)
    assert result["gross_concrete_section_area_mm2"] == pytest.approx(160000.0)
    assert result["longitudinal_reinforcement_ratio_percent"] == pytest.approx(
        100.0 * 8.0 * bar_area / 160000.0
    )
    assert result["bar_group_centroid_x_mm"] == pytest.approx(0.0, abs=1e-12)
    assert result["bar_group_centroid_y_mm"] == pytest.approx(0.0, abs=1e-12)
    expected_bar_second_moment = bar_area * 6.0 * 142.0**2
    assert result["steel_area_second_moment_x_mm4"] == pytest.approx(expected_bar_second_moment)
    assert result["steel_area_second_moment_y_mm4"] == pytest.approx(expected_bar_second_moment)


def test_reinforcement_geometry_summary_responds_to_bar_layout_change():
    payload = valid_column_payload()
    payload["longitudinal_bar_coordinates"][0] = {"x_mm": -130.0, "y_mm": -142.0}
    design = validate(payload)
    result = reinforcement_geometry_summary(design)
    assert result["bar_group_centroid_x_mm"] != pytest.approx(0.0)


def test_generic_section_response_uniform_compression_equilibrium():
    from tessera_core.rc_section_response import (
        PiecewiseLinearCurve,
        evaluate_section_response,
    )

    design = validate(valid_column_payload())
    concrete = PiecewiseLinearCurve(((-0.001, 10.0), (0.001, 10.0)))
    steel = PiecewiseLinearCurve(((-0.001, 200.0), (0.001, 200.0)))
    response = evaluate_section_response(
        design,
        concrete_curve=concrete,
        steel_curve=steel,
        axial_strain=0.0,
        curvature_x_per_mm=0.0,
        curvature_y_per_mm=0.0,
        fibres_x=40,
        fibres_y=40,
    )

    import math

    steel_area = 8.0 * math.pi * 20.0**2 / 4.0
    gross_area = 400.0 * 400.0
    expected_n = (10.0 * (gross_area - steel_area) + 200.0 * steel_area) / 1000.0
    assert response.axial_kN == pytest.approx(expected_n, rel=1e-10)
    assert response.mx_kNm == pytest.approx(0.0, abs=1e-10)
    assert response.my_kNm == pytest.approx(0.0, abs=1e-10)
    assert response.concrete_axial_kN + response.steel_axial_kN == pytest.approx(
        response.axial_kN
    )


def test_generic_section_response_rejects_strain_outside_declared_curve():
    from tessera_core.rc_section_response import (
        PiecewiseLinearCurve,
        evaluate_section_response,
    )

    design = validate(valid_column_payload())
    curve = PiecewiseLinearCurve(((-0.001, 0.0), (0.001, 30.0)))
    steel = PiecewiseLinearCurve(((-0.01, -460.0), (0.01, 460.0)))
    with pytest.raises(ValueError, match="SECTION_STRAIN_OUTSIDE_MATERIAL_CURVE"):
        evaluate_section_response(
            design,
            concrete_curve=curve,
            steel_curve=steel,
            axial_strain=0.002,
            curvature_x_per_mm=0.0,
            curvature_y_per_mm=0.0,
            fibres_x=10,
            fibres_y=10,
        )


def test_piecewise_material_curve_requires_strictly_increasing_strain():
    from tessera_core.rc_section_response import PiecewiseLinearCurve

    with pytest.raises(ValueError, match="MATERIAL_CURVE_STRAIN_MUST_INCREASE"):
        PiecewiseLinearCurve(((0.0, 0.0), (0.0, 10.0)))


@pytest.mark.parametrize(
    "state",
    [
        (0.0002, 0.0, 0.0),
        (0.0001, 1.0e-6, 0.0),
        (0.0001, 0.0, -1.0e-6),
        (0.00015, 5.0e-7, -3.0e-7),
    ],
)
def test_independent_section_verifier_matches_production(state):
    from tessera_core.rc_section_response import (
        PiecewiseLinearCurve,
        evaluate_section_response,
    )
    from tessera_core.rc_section_verifier import (
        compare_section_responses,
        independently_evaluate_section,
    )

    design = validate(valid_column_payload())
    concrete_points = ((-0.001, -30.0), (0.001, 30.0))
    steel_points = ((-0.01, -460.0), (0.01, 460.0))
    concrete = PiecewiseLinearCurve(concrete_points)
    steel = PiecewiseLinearCurve(steel_points)
    eps0, kx, ky = state
    production = evaluate_section_response(
        design,
        concrete_curve=concrete,
        steel_curve=steel,
        axial_strain=eps0,
        curvature_x_per_mm=kx,
        curvature_y_per_mm=ky,
        fibres_x=36,
        fibres_y=36,
    )
    independent = independently_evaluate_section(
        design,
        concrete_points=concrete_points,
        steel_points=steel_points,
        axial_strain=eps0,
        curvature_x_per_mm=kx,
        curvature_y_per_mm=ky,
        fibres_x=36,
        fibres_y=36,
    )
    comparison = compare_section_responses(production, independent)
    assert comparison["passed"] is True


def test_independent_section_verifier_rejects_corrupted_result():
    from types import SimpleNamespace
    from tessera_core.rc_section_verifier import compare_section_responses

    production = SimpleNamespace(
        axial_kN=100.0,
        mx_kNm=10.0,
        my_kNm=5.0,
        concrete_axial_kN=80.0,
        steel_axial_kN=20.0,
    )
    independent = {
        "axial_kN": 100.0,
        "mx_kNm": 10.0,
        "my_kNm": 5.0,
        "concrete_axial_kN": 80.0,
        "steel_axial_kN": 20.0,
    }
    independent["mx_kNm"] = 10.5
    assert compare_section_responses(production, independent)["passed"] is False


def test_gauss_reference_matches_midpoint_solver_for_asymmetric_biaxial_case():
    from tessera_core.rc_section_response import (
        PiecewiseLinearCurve,
        evaluate_section_response,
    )
    from tessera_core.rc_section_verifier import (
        gauss_legendre_section_reference,
        compare_section_responses,
    )

    payload = valid_column_payload()
    payload["longitudinal_bar_coordinates"][0] = {"x_mm": -130.0, "y_mm": -142.0}
    payload["longitudinal_bar_coordinates"][3] = {"x_mm": -142.0, "y_mm": 12.0}
    design = validate(payload)
    concrete_points = ((-0.002, -24.0), (0.002, 24.0))
    steel_points = ((-0.02, -460.0), (0.02, 460.0))
    concrete = PiecewiseLinearCurve(concrete_points)
    steel = PiecewiseLinearCurve(steel_points)
    state = (0.0002, 1.1e-6, -0.8e-6)

    midpoint = evaluate_section_response(
        design,
        concrete_curve=concrete,
        steel_curve=steel,
        axial_strain=state[0],
        curvature_x_per_mm=state[1],
        curvature_y_per_mm=state[2],
        fibres_x=80,
        fibres_y=80,
    )
    gauss = gauss_legendre_section_reference(
        design,
        concrete_points=concrete_points,
        steel_points=steel_points,
        axial_strain=state[0],
        curvature_x_per_mm=state[1],
        curvature_y_per_mm=state[2],
    )
    assert compare_section_responses(
        midpoint, gauss, absolute_tolerance=5e-3, relative_tolerance=2e-9
    )["passed"] is True
    assert abs(gauss["mx_kNm"]) > 0.0
    assert abs(gauss["my_kNm"]) > 0.0


def test_midpoint_mesh_refinement_converges_to_gauss_reference_for_smooth_curve():
    from tessera_core.rc_section_response import (
        PiecewiseLinearCurve,
        evaluate_section_response,
    )
    from tessera_core.rc_section_verifier import gauss_legendre_section_reference

    design = validate(valid_column_payload())
    concrete_points = ((-0.002, -24.0), (0.002, 24.0))
    steel_points = ((-0.02, -460.0), (0.02, 460.0))
    concrete = PiecewiseLinearCurve(concrete_points)
    steel = PiecewiseLinearCurve(steel_points)
    state = (0.00015, 1.3e-6, -0.7e-6)
    reference = gauss_legendre_section_reference(
        design,
        concrete_points=concrete_points,
        steel_points=steel_points,
        axial_strain=state[0],
        curvature_x_per_mm=state[1],
        curvature_y_per_mm=state[2],
    )
    errors = []
    for n in (8, 16, 32):
        result = evaluate_section_response(
            design,
            concrete_curve=concrete,
            steel_curve=steel,
            axial_strain=state[0],
            curvature_x_per_mm=state[1],
            curvature_y_per_mm=state[2],
            fibres_x=n,
            fibres_y=n,
        )
        errors.append(
            abs(result.axial_kN - reference["axial_kN"])
            + abs(result.mx_kNm - reference["mx_kNm"])
            + abs(result.my_kNm - reference["my_kNm"])
        )
    assert errors[2] <= errors[1] + 1e-10
    assert errors[1] <= errors[0] + 1e-10
    assert errors[2] < 0.051


def test_nonlinear_material_response_and_equilibrium_solver_recovers_state():
    from tessera_core.rc_section_response import (
        PiecewiseLinearCurve,
        evaluate_section_response,
    )
    from tessera_core.rc_section_equilibrium import solve_section_equilibrium

    design = validate(valid_column_payload())
    concrete = PiecewiseLinearCurve((
        (-0.002, -20.0), (0.0, 0.0), (0.001, 20.0), (0.002, 25.0)
    ))
    steel = PiecewiseLinearCurve((
        (-0.02, -460.0), (-0.002, -460.0), (0.0, 0.0),
        (0.002, 460.0), (0.02, 460.0)
    ))
    expected_state = (0.00035, 7.0e-7, -4.0e-7)
    target = evaluate_section_response(
        design,
        concrete_curve=concrete,
        steel_curve=steel,
        axial_strain=expected_state[0],
        curvature_x_per_mm=expected_state[1],
        curvature_y_per_mm=expected_state[2],
        fibres_x=60,
        fibres_y=60,
    )
    solved = solve_section_equilibrium(
        design,
        concrete_curve=concrete,
        steel_curve=steel,
        target_axial_kN=target.axial_kN,
        target_mx_kNm=target.mx_kNm,
        target_my_kNm=target.my_kNm,
        initial_state=(0.00030, 5.0e-7, -2.0e-7),
        fibres_x=60,
        fibres_y=60,
    )
    assert solved.residual_axial_kN == pytest.approx(0.0, abs=0.05)
    assert solved.residual_mx_kNm == pytest.approx(0.0, abs=0.01)
    assert solved.residual_my_kNm == pytest.approx(0.0, abs=0.01)
    assert solved.iterations <= 40


def test_equilibrium_solver_fails_closed_on_nonconvergence():
    from tessera_core.rc_section_response import PiecewiseLinearCurve
    from tessera_core.rc_section_equilibrium import (
        SectionEquilibriumError,
        solve_section_equilibrium,
    )

    design = validate(valid_column_payload())
    concrete = PiecewiseLinearCurve(((-0.001, -20.0), (0.001, 20.0)))
    steel = PiecewiseLinearCurve(((-0.01, -460.0), (0.01, 460.0)))
    with pytest.raises(SectionEquilibriumError):
        solve_section_equilibrium(
            design,
            concrete_curve=concrete,
            steel_curve=steel,
            target_axial_kN=1.0e9,
            target_mx_kNm=1.0e9,
            target_my_kNm=-1.0e9,
            initial_state=(0.0001, 0.0, 0.0),
            max_iterations=2,
            fibres_x=12,
            fibres_y=12,
        )
