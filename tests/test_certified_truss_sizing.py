import math

import pytest

from tessera_core.certified_truss_sizing import (
    AREA_MAX_M2,
    BOTTOM_AREA_RATIO_MAX,
    DIAGONAL_AREA_RATIO_MAX,
    FIRST_DIAGONAL_CAP_DISPLACEMENT_M,
    MEMBER_FORCES_N,
    MIN_FEASIBLE_DISPLACEMENT_M,
    REFERENCE_DISPLACEMENT_M,
    REFERENCE_VOLUME_M3,
    STRESS_MINIMUM_AREAS_M2,
    certify_candidate,
    closed_form_optimum,
    displacement_area_sensitivities,
    displacement_from_areas,
)


def test_reference_truss_exact_stress_minimum_and_displacement():
    result = closed_form_optimum(0.003)
    assert result.areas_m2 == pytest.approx(STRESS_MINIMUM_AREAS_M2)
    assert result.volume_m3 == pytest.approx(17.0 / 3000.0)
    assert result.predicted_vertical_displacement_m == pytest.approx(17.0 / 6000.0)
    assert result.shadow_price_volume_per_m == 0.0
    assert result.optimality_gap_m3 == pytest.approx(0.0, abs=1e-15)


def test_active_serviceability_regime_has_exact_closed_form_solution():
    delta = 0.002
    result = closed_form_optimum(delta)
    scale = REFERENCE_DISPLACEMENT_M / delta
    assert result.active_scale == pytest.approx(scale)
    assert result.predicted_vertical_displacement_m == pytest.approx(delta)
    assert result.volume_m3 == pytest.approx(REFERENCE_VOLUME_M3 * scale)
    assert result.shadow_price_volume_per_m == pytest.approx(
        REFERENCE_VOLUME_M3 * REFERENCE_DISPLACEMENT_M / delta**2
    )
    assert result.optimality_gap_m3 == pytest.approx(0.0, abs=1e-14)


def test_value_function_is_nonincreasing_and_piecewise_exact():
    strict = closed_form_optimum(0.0015)
    active = closed_form_optimum(0.0020)
    inactive = closed_form_optimum(0.0040)
    assert strict.volume_m3 >= active.volume_m3 >= inactive.volume_m3
    assert inactive.volume_m3 == pytest.approx(REFERENCE_VOLUME_M3)
    assert active.volume_m3 == pytest.approx(
        REFERENCE_VOLUME_M3 * REFERENCE_DISPLACEMENT_M / 0.002
    )


def test_kink_reports_multiplier_interval_not_a_false_unique_price():
    result = closed_form_optimum(REFERENCE_DISPLACEMENT_M)
    assert result.shadow_price_status == "NONDIFFERENTIABLE_ACTIVE_SET_KINK"
    assert result.shadow_price_volume_per_m is None
    assert result.shadow_price_interval_volume_per_m == pytest.approx(
        (0.0, REFERENCE_VOLUME_M3 / REFERENCE_DISPLACEMENT_M)
    )


def test_area_upper_bound_defines_feasibility_boundary():
    result = closed_form_optimum(MIN_FEASIBLE_DISPLACEMENT_M)
    assert max(result.areas_m2) == pytest.approx(AREA_MAX_M2)
    with pytest.raises(ValueError, match="INFEASIBLE"):
        closed_form_optimum(MIN_FEASIBLE_DISPLACEMENT_M * 0.999)


def test_candidate_certificate_reports_zero_gap_for_analytic_optimum():
    optimum = closed_form_optimum(0.002)
    certificate = certify_candidate(optimum.areas_m2, 0.002)
    assert certificate.feasible
    assert certificate.optimality_gap_m3 == pytest.approx(0.0, abs=1e-14)
    assert certificate.global_lower_bound_volume_m3 == pytest.approx(
        optimum.volume_m3
    )


def test_candidate_certificate_rejects_stress_and_serviceability_violations():
    certificate = certify_candidate((0.0002, 0.0002, 0.0002), 0.001)
    assert not certificate.feasible
    assert "AXIAL_STRESS" in certificate.violations
    assert "SERVICEABILITY" in certificate.violations


def test_analytical_area_sensitivity_matches_central_difference():
    areas = (0.0005, 0.0008, 0.0008)
    exact = displacement_area_sensitivities(areas)
    for i in range(3):
        step = areas[i] * 1.0e-5
        plus = list(areas)
        minus = list(areas)
        plus[i] += step
        minus[i] -= step
        fd = (
            displacement_from_areas(tuple(plus))
            - displacement_from_areas(tuple(minus))
        ) / (2.0 * step)
        assert exact[i] == pytest.approx(fd, rel=1.0e-8)


def test_area_sensitivity_is_negative_for_every_member():
    assert all(value < 0.0 for value in displacement_area_sensitivities(
        STRESS_MINIMUM_AREAS_M2
    ))


def test_member_force_equilibrium_reference_is_finite():
    assert len(MEMBER_FORCES_N) == 3
    assert all(math.isfinite(force) for force in MEMBER_FORCES_N)
    assert MEMBER_FORCES_N[0] > 0
    assert MEMBER_FORCES_N[1] < 0
    assert MEMBER_FORCES_N[2] < 0



def test_diagonal_cap_threshold_is_not_the_true_feasibility_boundary():
    assert MIN_FEASIBLE_DISPLACEMENT_M < FIRST_DIAGONAL_CAP_DISPLACEMENT_M
    delta = (MIN_FEASIBLE_DISPLACEMENT_M + FIRST_DIAGONAL_CAP_DISPLACEMENT_M) / 2
    result = closed_form_optimum(delta)
    assert result.feasible
    assert result.areas_m2[1] == pytest.approx(AREA_MAX_M2)
    assert result.areas_m2[2] == pytest.approx(AREA_MAX_M2)
    assert STRESS_MINIMUM_AREAS_M2[0] < result.areas_m2[0] < AREA_MAX_M2
    assert result.predicted_vertical_displacement_m == pytest.approx(delta)
    assert result.optimality_gap_m3 == pytest.approx(0.0, abs=1e-14)
    assert result.shadow_price_status == "UNIQUE_ACTIVE_DIAGONAL_CAP_REGIME"


def test_active_scale_transition_is_continuous_at_first_diagonal_cap():
    delta = FIRST_DIAGONAL_CAP_DISPLACEMENT_M
    common_scale = closed_form_optimum(delta)
    just_below = closed_form_optimum(delta * (1 - 1.0e-8))
    assert common_scale.volume_m3 == pytest.approx(just_below.volume_m3, rel=1e-7)
    assert common_scale.predicted_vertical_displacement_m == pytest.approx(delta)
    assert just_below.areas_m2[1] == pytest.approx(AREA_MAX_M2)
    assert just_below.areas_m2[2] == pytest.approx(AREA_MAX_M2)


def test_true_feasibility_boundary_uses_all_member_area_caps():
    result = closed_form_optimum(MIN_FEASIBLE_DISPLACEMENT_M)
    assert result.areas_m2 == pytest.approx((AREA_MAX_M2,) * 3)
    assert result.predicted_vertical_displacement_m == pytest.approx(
        MIN_FEASIBLE_DISPLACEMENT_M
    )
    with pytest.raises(ValueError, match="INFEASIBLE"):
        closed_form_optimum(MIN_FEASIBLE_DISPLACEMENT_M * 0.999)


def test_bottom_chord_shadow_price_in_diagonal_cap_regime():
    delta = (MIN_FEASIBLE_DISPLACEMENT_M + FIRST_DIAGONAL_CAP_DISPLACEMENT_M) / 2
    result = closed_form_optimum(delta)
    bottom_scale = result.areas_m2[0] / STRESS_MINIMUM_AREAS_M2[0]
    assert result.shadow_price_volume_per_m == pytest.approx(
        2.0 * bottom_scale**2
    )


def test_capped_regime_candidate_gap_uses_capped_global_value():
    delta = (MIN_FEASIBLE_DISPLACEMENT_M + FIRST_DIAGONAL_CAP_DISPLACEMENT_M) / 2
    optimum = closed_form_optimum(delta)
    candidate_areas = (
        optimum.areas_m2[0] * 1.001,
        optimum.areas_m2[1],
        optimum.areas_m2[2],
    )
    certificate = certify_candidate(candidate_areas, delta)
    assert certificate.feasible
    assert certificate.global_lower_bound_volume_m3 == pytest.approx(
        optimum.volume_m3
    )
    assert certificate.optimality_gap_m3 > 0.0
