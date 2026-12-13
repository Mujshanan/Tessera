import pytest

from tessera_core.steel_design import SteelMaterial, SteelSection, check_axial_member

from tessera_core.w_column_assurance import (
    AssuranceInputError,
    WColumnInput,
    enclose_axial_demand,
    independent_e3_reference,
    run_w_column_assurance,
)


def case(**overrides):
    values = dict(
        template_id="w_col_aisc360_braced",
        template_version="ghrs-scale.template.v0.1",
        member_id="C1",
        section_designation="W-test-section",
        section_family="W",
        section_source="reviewed-user-catalogue",
        section_record="record-001",
        fy_pa=345e6,
        elastic_modulus_pa=200e9,
        gross_area_m2=0.012,
        minimum_radius_of_gyration_m=0.075,
        effective_length_kl_m=4.0,
        effective_length_basis="K=1.0; L=4.0m; engineer-supplied",
        local_elements_confirmed_non_slender=True,
        design_method="LRFD",
        axial_demand_center_n=1.0e6,
        axial_demand_radius_n=0.0,
        run_mode="shadow",
    )
    values.update(overrides)
    return WColumnInput(**values)


def production_result(data):
    ref = independent_e3_reference(data)
    result = check_axial_member(
        member_id=data.member_id,
        section=SteelSection(
            data.section_designation, data.gross_area_m2,
            data.minimum_radius_of_gyration_m,
        ),
        material=SteelMaterial("TEST-STEEL", data.fy_pa, 1.3 * data.fy_pa,
                               data.elastic_modulus_pa),
        axial_force_n=-data.axial_demand_center_n,
        method=data.design_method,
        effective_length_m=data.effective_length_kl_m,
        local_elements_confirmed_non_slender=True,
    )
    return {
        "available_strength_n": result.available_strength_n,
        "nominal_strength_n": result.nominal_strength_n,
        "demand_capacity_ratio": result.demand_capacity_ratio,
        "limit_state": result.limit_state,
    }


def test_fixed_point_demand_passes_and_shadow_never_certifies():
    data = case()
    result = run_w_column_assurance(data, production_result(data))
    assert result.verdict == "PASS"
    assert result.artifact_status == "SHADOW_ONLY"
    assert result.enclosure.coverage_complete
    assert result.enclosure.lipschitz_constant_per_n == pytest.approx(
        1.0 / result.reference.available_strength_n
    )


def test_whole_interval_passes():
    data = case(axial_demand_center_n=100e3, axial_demand_radius_n=10e3)
    ref = independent_e3_reference(data)
    result = enclose_axial_demand(data, ref.available_strength_n)
    assert result.verdict == "PASS"
    assert result.dcr_upper_global <= 1.0


def test_whole_interval_fails_only_when_lower_bound_exceeds_capacity():
    data = case(axial_demand_center_n=10e6, axial_demand_radius_n=1e5)
    ref = independent_e3_reference(data)
    result = enclose_axial_demand(data, ref.available_strength_n)
    assert result.verdict == "FAIL"
    assert min(c.dcr_lower for c in result.cells) > 1.0


def test_crossing_interval_refines_then_abstains_without_false_pass():
    data = case(axial_demand_center_n=2.0e6, axial_demand_radius_n=2.0e6)
    ref = independent_e3_reference(data)
    result = enclose_axial_demand(data, ref.available_strength_n, max_splits=5)
    assert result.verdict == "ABSTAIN"
    assert result.splits_used <= 5
    assert result.coverage_complete


def test_missing_non_slender_confirmation_abstains_at_input_gate():
    data = case(local_elements_confirmed_non_slender=False)
    with pytest.raises(AssuranceInputError, match="LOCAL_SLENDERNESS"):
        independent_e3_reference(data)


def test_non_w_shape_is_rejected():
    with pytest.raises(AssuranceInputError, match="ONLY_W_SHAPES"):
        independent_e3_reference(case(section_family="HSS"))


def test_invalid_effective_length_is_rejected():
    with pytest.raises(AssuranceInputError, match="EFFECTIVE_LENGTH"):
        independent_e3_reference(case(effective_length_kl_m=0.0))


def test_nonfinite_demand_is_rejected():
    with pytest.raises(AssuranceInputError, match="AXIAL_DEMAND_CENTER"):
        independent_e3_reference(case(axial_demand_center_n=float("nan")))


def test_tampered_production_strength_abstains_and_is_not_certified():
    data = case(run_mode="certified_pilot")
    result = production_result(data)
    result["available_strength_n"] *= 1.01
    evidence = run_w_column_assurance(data, result)
    assert evidence.verdict == "ABSTAIN"
    assert evidence.artifact_status == "DRAFT_UNVERIFIED"
    assert evidence.reconciliation["all_checks_pass"] is False


def test_template_version_and_input_are_hash_bound():
    first = case()
    second = case(template_version="ghrs-scale.template.v0.2")
    a = run_w_column_assurance(first, production_result(first))
    b = run_w_column_assurance(second, production_result(second))
    assert a.input_sha256 != b.input_sha256
    assert a.evidence_sha256 != b.evidence_sha256


def test_asd_uses_safety_factor_not_lrfd_phi():
    data = case(design_method="ASD")
    ref = independent_e3_reference(data)
    assert ref.resistance_factor_or_safety_factor == 1.67
    assert ref.available_strength_n == pytest.approx(ref.nominal_strength_n / 1.67)


def test_negative_or_too_large_demand_radius_is_rejected():
    with pytest.raises(AssuranceInputError, match="RADIUS_INVALID"):
        independent_e3_reference(case(axial_demand_radius_n=-1.0))
    with pytest.raises(AssuranceInputError, match="NONNEGATIVE"):
        independent_e3_reference(case(axial_demand_center_n=10.0, axial_demand_radius_n=20.0))


def test_certified_status_requires_explicit_registry_approval():
    data = case(run_mode="certified_pilot", template_approved=True,
                axial_demand_center_n=100e3)
    result = run_w_column_assurance(data, production_result(data))
    assert result.verdict == "PASS"
    assert result.artifact_status == "CERTIFIED"


def test_certified_pilot_without_template_approval_remains_draft():
    data = case(run_mode="certified_pilot", template_approved=False,
                axial_demand_center_n=100e3)
    result = run_w_column_assurance(data, production_result(data))
    assert result.verdict == "PASS"
    assert result.artifact_status == "DRAFT_UNVERIFIED"
