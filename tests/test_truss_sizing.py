import pytest

from tessera_core.benchmarks import three_member_truss
from tessera_core.sizing import TrussSizingProblem, optimize_truss_areas


def test_slsqp_sizes_three_member_truss_and_independently_verifies_result():
    result = optimize_truss_areas(three_member_truss())

    assert result.success
    assert result.status == "VERIFIED_DEMONSTRATION_CANDIDATE"
    assert len(result.areas_m2) == 3
    assert all(2.0e-4 <= area <= 3.0e-3 for area in result.areas_m2)
    assert result.volume_m3 > 0.0
    assert abs(result.loaded_node_vertical_displacement_m) <= 3.0e-3
    assert max(result.member_axial_stresses_pa) <= 100.0e6 + 1.0e-3
    assert result.solver_comparison["passed"]
    assert result.candidate_count > 0
    assert len(result.model_fingerprint) == 64
    assert result.history


def test_sizing_rejects_initial_areas_outside_declared_bounds():
    with pytest.raises(ValueError, match="INITIAL_AREAS_OUTSIDE_BOUNDS"):
        optimize_truss_areas(
            three_member_truss(),
            initial_areas_m2=(0.0001, 0.001, 0.001),
        )


def test_sizing_problem_rejects_invalid_area_interval():
    with pytest.raises(ValueError, match="AREA_MIN_MUST_BE_LESS_THAN_AREA_MAX"):
        optimize_truss_areas(
            three_member_truss(),
            problem=TrussSizingProblem(area_min_m2=0.001, area_max_m2=0.001),
        )


def test_result_marks_infeasible_stress_limit_as_not_successful():
    result = optimize_truss_areas(
        three_member_truss(),
        problem=TrussSizingProblem(
            area_min_m2=2.0e-4,
            area_max_m2=3.0e-3,
            max_absolute_axial_stress_pa=1.0e6,
        ),
    )
    assert not result.success
    assert result.status in {
        "OPTIMIZER_FAILED",
        "CONSTRAINTS_NOT_SATISFIED",
        "INDEPENDENT_VERIFICATION_FAILED",
    }
