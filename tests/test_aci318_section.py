import json
import math

import pytest
from pydantic import ValidationError

from tessera_core.aci318_section import (
    ACI318SectionParameters,
    evaluate_aci318_nominal_section,
)
from tessera_core.rc_column import RCColumnDesignInput


def _design():
    payload = {
        "schema_id": "TESSERA-RC-COLUMN-INPUT-0.2",
        "project_id": "CC-001",
        "revision_id": "ACI-SECTION-TEST",
        "design_code": "ACI318-25",
        "design_code_edition": "2025",
        "jurisdiction_and_amendments": "Test-only; not adopted project basis",
        "width_mm": 400.0,
        "depth_mm": 400.0,
        "unsupported_height_mm": 3300.0,
        "effective_height_mm": 2475.0,
        "effective_height_basis": "Test fixture only",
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
        "link_arrangement": "Test-only tie arrangement",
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
        "assumptions_and_sources": ["All data are synthetic software-test inputs"],
    }
    return RCColumnDesignInput.model_validate_json(json.dumps(payload))


def _parameters():
    # Deliberately synthetic values; not asserted to be ACI CODE-318-25 values.
    return ACI318SectionParameters(
        alpha1=0.80,
        beta1=0.75,
        epsilon_cu=0.003,
        steel_modulus_mpa=200000.0,
        parameter_source="SYNTHETIC-TEST-PARAMETERS-NOT-CODE-VALUES",
        review_status="UNREVIEWED",
    )


def test_axis_aligned_rectangular_block_geometry_is_analytic():
    result = evaluate_aci318_nominal_section(
        _design(),
        parameters=_parameters(),
        neutral_axis_depth_mm=200.0,
        compression_angle_rad=0.0,
    )
    assert result.compression_block_area_mm2 == pytest.approx(60000.0)
    assert result.compression_block_centroid_x_mm == pytest.approx(125.0)
    assert result.compression_block_centroid_y_mm == pytest.approx(0.0, abs=1e-10)
    assert result.status == "NOMINAL_ONLY_NOT_CODE_APPROVED"
    assert result.parameter_review_status == "UNREVIEWED"


def test_rotating_compression_normal_rotates_block_geometry():
    result_x = evaluate_aci318_nominal_section(
        _design(), parameters=_parameters(),
        neutral_axis_depth_mm=200.0, compression_angle_rad=0.0,
    )
    result_y = evaluate_aci318_nominal_section(
        _design(), parameters=_parameters(),
        neutral_axis_depth_mm=200.0, compression_angle_rad=math.pi / 2,
    )
    assert result_y.compression_block_area_mm2 == pytest.approx(
        result_x.compression_block_area_mm2
    )
    assert result_y.compression_block_centroid_y_mm == pytest.approx(
        result_x.compression_block_centroid_x_mm
    )
    assert result_y.compression_block_centroid_x_mm == pytest.approx(0.0, abs=1e-9)
    assert result_y.mnx_kNm == pytest.approx(-result_x.mny_kNm, rel=1e-9, abs=1e-9)


@pytest.mark.parametrize("angle", [0.0, math.pi / 6, math.pi / 4, math.pi / 2, 2.2])
def test_independent_nominal_section_verifier_matches_production(angle):
    from tessera_core.aci318_section_verifier import (
        compare_aci_nominal_section,
        independently_evaluate_aci_nominal_section,
    )

    design = _design()
    params = _parameters()
    c = 210.0
    production = evaluate_aci318_nominal_section(
        design,
        parameters=params,
        neutral_axis_depth_mm=c,
        compression_angle_rad=angle,
    )
    independent = independently_evaluate_aci_nominal_section(
        design,
        alpha1=params.alpha1,
        beta1=params.beta1,
        epsilon_cu=params.epsilon_cu,
        steel_modulus_mpa=params.steel_modulus_mpa,
        neutral_axis_depth_mm=c,
        compression_angle_rad=angle,
    )
    assert compare_aci_nominal_section(production, independent)["passed"] is True


def test_unreviewed_parameters_are_not_misrepresented_as_approved():
    result = evaluate_aci318_nominal_section(
        _design(), parameters=_parameters(),
        neutral_axis_depth_mm=200.0, compression_angle_rad=0.4,
    )
    assert result.parameter_source == "SYNTHETIC-TEST-PARAMETERS-NOT-CODE-VALUES"
    assert result.status == "NOMINAL_ONLY_NOT_CODE_APPROVED"
    assert not hasattr(result, "phi_pn_kN")


@pytest.mark.parametrize(
    "overrides",
    [
        {"alpha1": 0.0},
        {"beta1": 1.1},
        {"epsilon_cu": 0.0},
        {"steel_modulus_mpa": -1.0},
        {"parameter_source": ""},
    ],
)
def test_section_parameter_contract_rejects_invalid_or_missing_values(overrides):
    values = {
        "alpha1": 0.8,
        "beta1": 0.75,
        "epsilon_cu": 0.003,
        "steel_modulus_mpa": 200000.0,
        "parameter_source": "SYNTHETIC",
        "review_status": "UNREVIEWED",
    }
    values.update(overrides)
    with pytest.raises(ValidationError):
        ACI318SectionParameters(**values)


@pytest.mark.parametrize(
    "depth,angle",
    [(0.0, 0.0), (-1.0, 0.0), (200.0, math.inf)],
)
def test_invalid_neutral_axis_state_fails_closed(depth, angle):
    with pytest.raises(ValueError):
        evaluate_aci318_nominal_section(
            _design(), parameters=_parameters(),
            neutral_axis_depth_mm=depth, compression_angle_rad=angle,
        )



def test_nominal_interaction_cloud_matches_independent_grid_reference():
    from tessera_core.aci318_interaction import (
        ACI318NominalInteractionGrid,
        generate_nominal_interaction_cloud,
    )
    from tessera_core.aci318_section_verifier import (
        independently_sample_nominal_interaction_cloud,
    )

    design = _design()
    params = _parameters()
    depths = (50.0, 200.0, 500.0)
    angles = (0.0, math.pi / 4, math.pi / 2)
    grid = ACI318NominalInteractionGrid(
        neutral_axis_depths_mm=depths,
        compression_angles_rad=angles,
    )
    cloud = generate_nominal_interaction_cloud(
        design, parameters=params, grid=grid
    )
    reference = independently_sample_nominal_interaction_cloud(
        design,
        alpha1=params.alpha1,
        beta1=params.beta1,
        epsilon_cu=params.epsilon_cu,
        steel_modulus_mpa=params.steel_modulus_mpa,
        neutral_axis_depths_mm=depths,
        compression_angles_rad=angles,
    )

    assert cloud.status == "NOMINAL_POINT_CLOUD_NOT_DESIGN_ENVELOPE"
    assert cloud.parameter_review_status == "UNREVIEWED"
    assert len(cloud.points) == len(depths) * len(angles)
    for actual, expected in zip(cloud.points, reference, strict=True):
        assert actual.neutral_axis_depth_mm == expected["neutral_axis_depth_mm"]
        assert actual.compression_angle_rad == expected["compression_angle_rad"]
        for field in (
            "pn_kN", "mnx_kNm", "mny_kNm", "concrete_pn_kN",
            "steel_pn_kN", "compression_block_area_mm2",
            "compression_block_centroid_x_mm",
            "compression_block_centroid_y_mm",
            "maximum_steel_strain", "minimum_steel_strain",
            "maximum_tensile_steel_strain",
        ):
            assert getattr(actual.result, field) == pytest.approx(
                expected[field], rel=1e-9, abs=1e-8
            )


def test_nominal_interaction_grid_rejects_duplicate_and_nonfinite_coordinates():
    from pydantic import ValidationError

    from tessera_core.aci318_interaction import ACI318NominalInteractionGrid

    with pytest.raises(ValidationError):
        ACI318NominalInteractionGrid(
            neutral_axis_depths_mm=(100.0, 100.0),
            compression_angles_rad=(0.0,),
        )
    with pytest.raises(ValidationError):
        ACI318NominalInteractionGrid(
            neutral_axis_depths_mm=(100.0,),
            compression_angles_rad=(math.nan,),
        )


def test_nominal_interaction_grid_rejects_excessive_point_count():
    from pydantic import ValidationError

    from tessera_core.aci318_interaction import ACI318NominalInteractionGrid

    with pytest.raises(ValidationError):
        ACI318NominalInteractionGrid(
            neutral_axis_depths_mm=tuple(float(i + 1) for i in range(101)),
            compression_angles_rad=tuple(float(i) for i in range(100)),
        )



def test_nominal_cloud_evidence_is_hash_bound_and_deterministic():
    from tessera_core.aci318_evidence import verify_nominal_interaction_cloud
    from tessera_core.aci318_interaction import ACI318NominalInteractionGrid

    design = _design()
    params = _parameters()
    grid = ACI318NominalInteractionGrid(
        neutral_axis_depths_mm=(50.0, 200.0, 500.0),
        compression_angles_rad=(0.0, math.pi / 4, math.pi / 2),
    )
    _, evidence_a = verify_nominal_interaction_cloud(
        design, parameters=params, grid=grid
    )
    _, evidence_b = verify_nominal_interaction_cloud(
        design, parameters=params, grid=grid
    )

    assert evidence_a == evidence_b
    assert evidence_a.verification_status == "PASS"
    assert evidence_a.point_count == 9
    assert evidence_a.design_input_sha256 == design.fingerprint()
    assert evidence_a.parameter_review_status == "UNREVIEWED"
    assert evidence_a.calculation_status == "NOMINAL_ONLY_NOT_CODE_APPROVED"
    assert len(evidence_a.evidence_sha256) == 64
    assert all(len(value) == 64 for value in (
        evidence_a.parameter_sha256,
        evidence_a.grid_sha256,
        evidence_a.production_output_sha256,
        evidence_a.independent_output_sha256,
    ))


def test_nominal_cloud_evidence_invalidates_when_input_parameters_or_grid_change():
    from tessera_core.aci318_evidence import verify_nominal_interaction_cloud
    from tessera_core.aci318_interaction import ACI318NominalInteractionGrid

    design = _design()
    params = _parameters()
    grid = ACI318NominalInteractionGrid(
        neutral_axis_depths_mm=(100.0, 300.0),
        compression_angles_rad=(0.0, math.pi / 2),
    )
    _, baseline = verify_nominal_interaction_cloud(
        design, parameters=params, grid=grid
    )

    changed_design = design.model_copy(update={"revision_id": "CC-001-REV-B"})
    _, changed_input_evidence = verify_nominal_interaction_cloud(
        changed_design, parameters=params, grid=grid
    )
    changed_params = params.model_copy(update={"steel_modulus_mpa": 199000.0})
    _, changed_parameter_evidence = verify_nominal_interaction_cloud(
        design, parameters=changed_params, grid=grid
    )
    changed_grid = ACI318NominalInteractionGrid(
        neutral_axis_depths_mm=(100.0, 301.0),
        compression_angles_rad=(0.0, math.pi / 2),
    )
    _, changed_grid_evidence = verify_nominal_interaction_cloud(
        design, parameters=params, grid=changed_grid
    )

    assert changed_input_evidence.design_input_sha256 != baseline.design_input_sha256
    assert changed_input_evidence.evidence_sha256 != baseline.evidence_sha256
    assert changed_parameter_evidence.parameter_sha256 != baseline.parameter_sha256
    assert changed_parameter_evidence.evidence_sha256 != baseline.evidence_sha256
    assert changed_grid_evidence.grid_sha256 != baseline.grid_sha256
    assert changed_grid_evidence.evidence_sha256 != baseline.evidence_sha256


def test_nominal_cloud_evidence_rejects_invalid_tolerances():
    from tessera_core.aci318_evidence import verify_nominal_interaction_cloud
    from tessera_core.aci318_interaction import ACI318NominalInteractionGrid

    grid = ACI318NominalInteractionGrid(
        neutral_axis_depths_mm=(100.0,),
        compression_angles_rad=(0.0,),
    )
    with pytest.raises(ValueError, match="EVIDENCE_TOLERANCES"):
        verify_nominal_interaction_cloud(
            _design(), parameters=_parameters(), grid=grid,
            absolute_tolerance=-1.0,
        )


def test_engineer_reviewed_parameters_require_traceable_source_provenance():
    values = {
        "alpha1": 0.8,
        "beta1": 0.75,
        "epsilon_cu": 0.003,
        "steel_modulus_mpa": 200000.0,
        "parameter_source": "ACI CODE-318-25 SI licensed excerpt",
        "review_status": "ENGINEER_REVIEWED",
    }
    with pytest.raises(ValidationError, match="ACI_ENGINEER_REVIEW_REQUIRES_TRACEABLE_SOURCE_METADATA"):
        ACI318SectionParameters(**values)


def test_engineer_reviewed_parameters_accept_complete_source_provenance():
    values = {
        "alpha1": 0.8,
        "beta1": 0.75,
        "epsilon_cu": 0.003,
        "steel_modulus_mpa": 200000.0,
        "parameter_source": "Licensed ACI CODE-318-25 SI source reviewed by engineer",
        "review_status": "ENGINEER_REVIEWED",
        "source_document_id": "ACI-318-25-SI-LICENSED-COPY",
        "source_edition": "ACI CODE-318-25 SI",
        "source_clause_ids": ("22.2.2", "22.2.2.4"),
        "source_page_refs": ("p. 000",),
        "source_sha256": "a" * 64,
        "reviewed_by": "Qualified structural engineer",
        "reviewed_on": "2026-12-12",
    }
    params = ACI318SectionParameters(**values)
    assert params.review_status == "ENGINEER_REVIEWED"
    assert params.source_clause_ids == ("22.2.2", "22.2.2.4")


def test_engineer_reviewed_parameters_reject_malformed_source_digest():
    values = {
        "alpha1": 0.8,
        "beta1": 0.75,
        "epsilon_cu": 0.003,
        "steel_modulus_mpa": 200000.0,
        "parameter_source": "Licensed code source",
        "review_status": "ENGINEER_REVIEWED",
        "source_document_id": "DOC-1",
        "source_edition": "ACI CODE-318-25 SI",
        "source_clause_ids": ("22.2",),
        "source_page_refs": ("p. 100",),
        "source_sha256": "not-a-sha256",
        "reviewed_by": "Reviewer",
        "reviewed_on": "2026-12-12",
    }
    with pytest.raises(ValidationError, match="ACI_SOURCE_SHA256_MUST_BE_LOWERCASE_HEX"):
        ACI318SectionParameters(**values)
