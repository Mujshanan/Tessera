import json
import math

import pytest

from tessera_core.aci318_balanced import derive_aci318_balanced_phi_inputs_candidate
from tessera_core.aci318_phi_evidence import verify_pointwise_phi_candidate
from tessera_core.aci318_design_phi import (
    ACI318PointDesignPhiInput,
    evaluate_aci318_25_cloud_phi_candidate,
)
from tessera_core.aci318_interaction import (
    ACI318NominalInteractionGrid,
    generate_nominal_interaction_cloud,
)
from tessera_core.aci318_section import ACI318SectionParameters
from tessera_core.rc_column import RCColumnDesignInput


def _design():
    payload = {
        "schema_id": "TESSERA-RC-COLUMN-INPUT-0.2",
        "project_id": "CC-001",
        "revision_id": "PHI-CLOUD-TEST",
        "design_code": "ACI318-25",
        "design_code_edition": "2025",
        "jurisdiction_and_amendments": "Synthetic test only",
        "width_mm": 400.0,
        "depth_mm": 400.0,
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


def _cloud():
    params = ACI318SectionParameters(
        alpha1=0.80,
        beta1=0.75,
        epsilon_cu=0.003,
        steel_modulus_mpa=200000.0,
        parameter_source="SYNTHETIC-NOT-ACI-CODE-VALUES",
        review_status="UNREVIEWED",
    )
    grid = ACI318NominalInteractionGrid(
        neutral_axis_depths_mm=(30.0, 50.0, 100.0, 200.0, 400.0, 800.0),
        compression_angles_rad=(0.0, math.pi / 4, math.pi / 2),
    )
    return generate_nominal_interaction_cloud(_design(), parameters=params, grid=grid)


def _assumptions(**overrides):
    values = {
        "yield_strain_limit": 0.0023,
        "transverse_reinforcement": "OTHER",
        "use_compression_controlled_phi_in_transition": False,
        "balanced_nominal_axial_strength_kN": 1800.0,
        "one_tenth_fc_ag_kN": 480.0,
        "nonprestressed_member": True,
    }
    values.update(overrides)
    return ACI318PointDesignPhiInput(**values)


def _independent_phi(eps_t, eps_ty, phi_cc, pn, pn_bal, threshold, is_nonprestressed):
    # Deliberately separate scalar reference implementation for differential testing.
    if eps_t <= eps_ty:
        phi_table = phi_cc
    elif eps_t >= eps_ty + 0.003:
        phi_table = 0.90
    else:
        phi_table = phi_cc + (0.90 - phi_cc) * ((eps_t - eps_ty) / 0.003)

    if not is_nonprestressed or pn <= 0 or pn_bal <= threshold:
        return phi_table
    if pn < threshold or pn > pn_bal:
        return phi_table
    phi_cap = 0.90 + (phi_cc - 0.90) * (
        (pn - threshold) / (pn_bal - threshold)
    )
    return min(phi_table, phi_cap)


def test_composed_phi_is_independently_reconciled_for_every_cloud_point():
    cloud = _cloud()
    assumptions = _assumptions()
    result = evaluate_aci318_25_cloud_phi_candidate(
        cloud, assumptions=assumptions
    )

    assert result.point_count == len(cloud.points) == 18
    assert result.status == "POINTWISE_PHI_CANDIDATE_NOT_DESIGN_ENVELOPE"

    for index, (point, actual) in enumerate(zip(cloud.points, result.points, strict=True)):
        expected = _independent_phi(
            point.result.maximum_tensile_steel_strain,
            assumptions.yield_strain_limit,
            0.65,
            point.result.pn_kN,
            assumptions.balanced_nominal_axial_strength_kN,
            assumptions.one_tenth_fc_ag_kN,
            assumptions.nonprestressed_member,
        )
        assert actual.point_index == index
        assert actual.nominal_axial_strength_kN == pytest.approx(point.result.pn_kN)
        assert actual.phi_applied_candidate == pytest.approx(expected, abs=1e-12)
        assert actual.phi_applied_candidate <= actual.table_phi.phi_applied + 1e-12
        assert actual.status == "CANDIDATE_NOT_CODE_APPROVED"


@pytest.mark.parametrize(
    ("reinforcement", "phi_cc"),
    [("OTHER", 0.65), ("SPIRAL_25_7_3", 0.75)],
)
def test_cloud_phi_preserves_transverse_reinforcement_category(reinforcement, phi_cc):
    result = evaluate_aci318_25_cloud_phi_candidate(
        _cloud(),
        assumptions=_assumptions(transverse_reinforcement=reinforcement),
    )
    assert all(
        row.table_phi.compression_controlled_phi == pytest.approx(phi_cc)
        for row in result.points
    )


def test_nonprestressed_scope_flag_controls_axial_cap_on_whole_cloud():
    cloud = _cloud()
    enabled = evaluate_aci318_25_cloud_phi_candidate(
        cloud, assumptions=_assumptions(nonprestressed_member=True)
    )
    disabled = evaluate_aci318_25_cloud_phi_candidate(
        cloud, assumptions=_assumptions(nonprestressed_member=False)
    )
    assert all(row.axial_cap.applicability != "NOT_NONPRESTRESSED" or
               row.axial_cap.phi_applied == row.table_phi.phi_applied
               for row in enabled.points)
    assert all(row.axial_cap.applicability == "NOT_NONPRESTRESSED"
               for row in disabled.points)


def test_empty_cloud_is_rejected():
    from tessera_core.aci318_interaction import ACI318NominalInteractionCloud

    empty = ACI318NominalInteractionCloud(
        parameter_review_status="UNREVIEWED",
        parameter_source="SYNTHETIC",
        points=(),
    )
    with pytest.raises(ValueError, match="MUST_NOT_BE_EMPTY"):
        evaluate_aci318_25_cloud_phi_candidate(empty, assumptions=_assumptions())

def test_directional_balanced_inputs_are_used_for_each_cloud_angle():
    design = _design()
    params = ACI318SectionParameters(
        alpha1=0.80,
        beta1=0.75,
        epsilon_cu=0.003,
        steel_modulus_mpa=200000.0,
        parameter_source="SYNTHETIC-NOT-ACI-CODE-VALUES",
        review_status="UNREVIEWED",
    )
    angles = (0.0, math.pi / 4, math.pi / 2)
    directional = tuple(
        derive_aci318_balanced_phi_inputs_candidate(
            design, parameters=params, compression_angle_rad=angle
        )
        for angle in angles
    )
    cloud = _cloud()
    result = evaluate_aci318_25_cloud_phi_candidate(
        cloud,
        assumptions=_assumptions(directional_balanced_inputs=directional),
    )
    by_angle = {item.compression_angle_rad: item for item in directional}

    for point, actual in zip(cloud.points, result.points, strict=True):
        expected = by_angle[point.compression_angle_rad]
        assert actual.table_phi.yield_strain_limit == pytest.approx(
            expected.yield_strain_limit_candidate
        )
        if actual.axial_cap.phi_axial_cap is not None:
            pn = actual.nominal_axial_strength_kN
            threshold = expected.one_tenth_fc_ag_kN_candidate
            balanced_pn = expected.balanced_nominal_axial_strength_kN_candidate
            phi_cc = actual.table_phi.compression_controlled_phi
            expected_cap = 0.90 + (phi_cc - 0.90) * (
                (pn - threshold) / (balanced_pn - threshold)
            )
            assert actual.axial_cap.phi_axial_cap == pytest.approx(expected_cap)

def test_directional_balanced_inputs_must_cover_every_cloud_angle():
    design = _design()
    params = ACI318SectionParameters(
        alpha1=0.80,
        beta1=0.75,
        epsilon_cu=0.003,
        steel_modulus_mpa=200000.0,
        parameter_source="SYNTHETIC-NOT-ACI-CODE-VALUES",
        review_status="UNREVIEWED",
    )
    partial = (
        derive_aci318_balanced_phi_inputs_candidate(
            design, parameters=params, compression_angle_rad=0.0
        ),
    )
    with pytest.raises(ValueError, match="MISSING_DIRECTIONAL_BALANCED_INPUT"):
        evaluate_aci318_25_cloud_phi_candidate(
            _cloud(),
            assumptions=_assumptions(directional_balanced_inputs=partial),
        )


def test_duplicate_directional_balanced_angles_are_rejected():
    design = _design()
    params = ACI318SectionParameters(
        alpha1=0.80,
        beta1=0.75,
        epsilon_cu=0.003,
        steel_modulus_mpa=200000.0,
        parameter_source="SYNTHETIC-NOT-ACI-CODE-VALUES",
        review_status="UNREVIEWED",
    )
    item = derive_aci318_balanced_phi_inputs_candidate(
        design, parameters=params, compression_angle_rad=0.0
    )
    with pytest.raises(ValueError, match="DUPLICATE_DIRECTIONAL_BALANCED"):
        evaluate_aci318_25_cloud_phi_candidate(
            _cloud(),
            assumptions=_assumptions(directional_balanced_inputs=(item, item)),
        )

def test_pointwise_phi_evidence_independently_reconciles_and_hashes_directional_inputs():
    design = _design()
    params = ACI318SectionParameters(
        alpha1=0.80, beta1=0.75, epsilon_cu=0.003,
        steel_modulus_mpa=200000.0,
        parameter_source="SYNTHETIC-NOT-ACI-CODE-VALUES",
        review_status="UNREVIEWED",
    )
    cloud = _cloud()
    angles = tuple(sorted({point.compression_angle_rad for point in cloud.points}))
    directional = tuple(
        derive_aci318_balanced_phi_inputs_candidate(
            design, parameters=params, compression_angle_rad=angle
        )
        for angle in angles
    )
    assumptions = _assumptions(directional_balanced_inputs=directional)
    production = evaluate_aci318_25_cloud_phi_candidate(cloud, assumptions=assumptions)

    evidence = verify_pointwise_phi_candidate(
        design, parameters=params, cloud=cloud,
        assumptions=assumptions, production=production,
    )
    assert evidence.verification_status == "PASS"
    assert evidence.point_count == 18
    assert evidence.balanced_direction_count == 3
    assert evidence.calculation_status == "CANDIDATE_NOT_CODE_APPROVED"
    assert evidence.source_review_status == "LICENSED_ACI_REVIEW_REQUIRED"
    assert all(len(getattr(evidence, field)) == 64 for field in (
        "design_input_sha256", "section_parameters_sha256", "nominal_cloud_sha256",
        "phi_assumptions_sha256", "balanced_inputs_sha256",
        "production_phi_sha256", "independent_phi_sha256", "evidence_sha256",
    ))


def test_pointwise_phi_evidence_fails_on_tampered_production_phi():
    design = _design()
    params = ACI318SectionParameters(
        alpha1=0.80, beta1=0.75, epsilon_cu=0.003,
        steel_modulus_mpa=200000.0,
        parameter_source="SYNTHETIC-NOT-ACI-CODE-VALUES",
        review_status="UNREVIEWED",
    )
    cloud = _cloud()
    assumptions = _assumptions()
    production = evaluate_aci318_25_cloud_phi_candidate(cloud, assumptions=assumptions)
    first = production.points[0]
    tampered_first = first.model_copy(update={
        "phi_applied_candidate": min(1.0, first.phi_applied_candidate + 0.01)
    })
    tampered = production.model_copy(update={
        "points": (tampered_first,) + production.points[1:]
    })
    evidence = verify_pointwise_phi_candidate(
        design, parameters=params, cloud=cloud,
        assumptions=assumptions, production=tampered,
    )
    assert evidence.verification_status == "FAIL"
