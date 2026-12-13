import math

import pytest

from tessera_core.steel_design import (
    SteelMaterial, SteelSection, check_axial_member, select_lightest_section,
)


STEEL = SteelMaterial("A992-like test material", fy_pa=345e6, fu_pa=450e6)
SECTION = SteelSection("TEST-SECTION", 0.0020, 0.050, effective_net_area_m2=0.0018)


@pytest.mark.parametrize("method,expected", [("LRFD", 0.90), ("ASD", 1.0 / 1.67)])
def test_tension_gross_yielding_strength(method, expected):
    section = SteelSection("T", 0.0020, 0.05, effective_net_area_m2=0.0020)
    result = check_axial_member(
        member_id="T1", section=section, material=STEEL,
        axial_force_n=100e3, method=method,
    )
    assert result.limit_state == "GROSS_SECTION_YIELDING"
    assert result.available_strength_n == pytest.approx(expected * 345e6 * 0.0020)


def test_tension_net_rupture_can_govern_and_requires_connection_input():
    section = SteelSection("T-NET", 0.0020, 0.05)
    with pytest.raises(ValueError, match="EXPLICIT_EFFECTIVE_NET_AREA"):
        check_axial_member(
            member_id="T1", section=section, material=STEEL,
            axial_force_n=100e3, method="LRFD",
        )
    result = check_axial_member(
        member_id="T1", section=section, material=STEEL,
        axial_force_n=100e3, method="LRFD", effective_net_area_m2=0.0005,
    )
    assert result.limit_state == "NET_SECTION_RUPTURE"
    assert result.available_strength_n == pytest.approx(0.75 * 450e6 * 0.0005)


def test_compression_e3_elastic_branch_lrfd_and_asd():
    section = SteelSection("C", 0.003, 0.040)
    length = 8.0
    slenderness = length / section.minimum_radius_of_gyration_m
    fe = math.pi**2 * STEEL.elastic_modulus_pa / slenderness**2
    ratio = STEEL.fy_pa / fe
    assert ratio > 2.25
    fcr = 0.877 * fe
    pn = fcr * section.gross_area_m2
    for method, expected in (("LRFD", 0.90 * pn), ("ASD", pn / 1.67)):
        result = check_axial_member(
            member_id="C1", section=section, material=STEEL,
            axial_force_n=-100e3, method=method, effective_length_m=length,
            local_elements_confirmed_non_slender=True,
        )
        assert result.limit_state == "FLEXURAL_BUCKLING_E3"
        assert result.available_strength_n == pytest.approx(expected)


def test_compression_requires_local_slenderness_gate_and_effective_length():
    with pytest.raises(ValueError, match="NONSLENDER"):
        check_axial_member(
            member_id="C1", section=SECTION, material=STEEL,
            axial_force_n=-100e3, method="LRFD", effective_length_m=3.0,
        )
    with pytest.raises(ValueError, match="EFFECTIVE_LENGTH"):
        check_axial_member(
            member_id="C1", section=SECTION, material=STEEL,
            axial_force_n=-100e3, method="LRFD",
            local_elements_confirmed_non_slender=True,
        )


def test_axial_check_rejects_invalid_method_and_effective_net_area():
    with pytest.raises(ValueError, match="LRFD_OR_ASD"):
        check_axial_member(
            member_id="T1", section=SECTION, material=STEEL,
            axial_force_n=1.0, method="OTHER",
        )
    with pytest.raises(ValueError, match="EXCEEDS_GROSS"):
        check_axial_member(
            member_id="T1", section=SECTION, material=STEEL,
            axial_force_n=1.0, method="LRFD", effective_net_area_m2=0.003,
        )


def test_section_selector_returns_lightest_feasible_candidate():
    sections = (
        SteelSection("SMALL", 0.0005, 0.020, 0.0005),
        SteelSection("MEDIUM", 0.0010, 0.030, 0.0010),
        SteelSection("LARGE", 0.0020, 0.040, 0.0020),
    )
    result = select_lightest_section(
        member_id="T1", sections=sections, material=STEEL,
        axial_force_n=200e3, member_length_m=3.0, method="LRFD",
    )
    assert result.selected is not None
    assert result.selected.designation == "MEDIUM"
    assert result.check is not None and result.check.passes
    assert result.feasible_sections == ("MEDIUM", "LARGE")


def test_zero_force_is_zero_demand():
    result = check_axial_member(
        member_id="Z", section=SECTION, material=STEEL,
        axial_force_n=0.0, method="LRFD",
    )
    assert result.passes
    assert result.demand_capacity_ratio == 0.0

def test_compression_e3_inelastic_branch():
    section = SteelSection("C-INELASTIC", 0.003, 0.040)
    length = 2.0
    slenderness = length / section.minimum_radius_of_gyration_m
    fe = math.pi**2 * STEEL.elastic_modulus_pa / slenderness**2
    ratio = STEEL.fy_pa / fe
    assert ratio <= 2.25
    fcr = (0.658**ratio) * STEEL.fy_pa
    result = check_axial_member(
        member_id="C2", section=section, material=STEEL,
        axial_force_n=-100e3, method="LRFD", effective_length_m=length,
        local_elements_confirmed_non_slender=True,
    )
    assert result.calculation["critical_stress_fcr_pa"] == pytest.approx(fcr)
    assert result.nominal_strength_n == pytest.approx(fcr * section.gross_area_m2)



def test_compression_does_not_require_tensile_ultimate_strength():
    material = SteelMaterial(
        "compression-only material", fy_pa=345e6, fu_pa=None,
    )
    result = check_axial_member(
        member_id="C-NO-FU", section=SECTION, material=material,
        axial_force_n=-100e3, method="LRFD", effective_length_m=3.0,
        local_elements_confirmed_non_slender=True,
    )
    assert result.available_strength_n > 0.0


def test_tension_requires_tensile_ultimate_strength():
    material = SteelMaterial(
        "incomplete tensile material", fy_pa=345e6, fu_pa=None,
    )
    with pytest.raises(ValueError, match="ULTIMATE_STRENGTH_FU"):
        check_axial_member(
            member_id="T-NO-FU", section=SECTION, material=material,
            axial_force_n=100e3, method="LRFD",
        )
