import pytest
from types import SimpleNamespace

from tessera_core.benchmarks import three_member_truss
from tessera_core.sizing import TrussSizingProblem, optimize_truss_areas


def test_slsqp_sizes_three_member_truss_and_independently_verifies_result():
    model = three_member_truss()
    result = optimize_truss_areas(model)
    assert result.success, (
        result.status,
        result.message,
        result.areas_m2,
        result.constraint_margins,
    )
    assert result.status == "VERIFIED_DEMONSTRATION_CANDIDATE"
    assert len(result.areas_m2) == 3
    assert all(2.0e-4 <= area <= 3.0e-3 for area in result.areas_m2)
    assert result.volume_m3 > 0.0
    assert abs(result.loaded_node_vertical_displacement_m) <= 3.0e-3
    assert max(result.member_axial_stresses_pa) <= 100.0e6 + 2.0e-2
    assert result.solver_comparison["passed"]
    assert result.candidate_count > 0
    assert len(result.model_fingerprint) == 64
    assert len(result.candidate_model_fingerprint) == 64
    assert result.candidate_model_fingerprint != result.model_fingerprint
    margins = result.constraint_margins
    assert margins is not None
    assert margins["loaded_node_displacement_margin_m"] >= -1.0e-9
    assert min(margins["member_absolute_stress_margins_pa"]) >= -2.0e-2
    assert min(margins["area_lower_margins_m2"]) >= 0.0
    assert min(margins["area_upper_margins_m2"]) >= 0.0
    assert result.history


def test_sizing_rejects_initial_areas_outside_declared_bounds():
    with pytest.raises(ValueError, match="INITIAL_AREAS_OUTSIDE_BOUNDS"):
        optimize_truss_areas(three_member_truss(), initial_areas_m2=(0.0001, 0.001, 0.001))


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
        "OPTIMIZER_RETURNED_INVALID_CANDIDATE",
        "CONSTRAINTS_NOT_SATISFIED",
        "INDEPENDENT_VERIFICATION_FAILED",
    }


def test_unexpected_candidate_programming_errors_are_not_silently_swallowed(monkeypatch):
    import tessera_core.sizing as sizing_module

    def unexpected_failure(*args, **kwargs):
        raise KeyError("unexpected programming defect")

    monkeypatch.setattr(sizing_module, "run_opensees", unexpected_failure)
    with pytest.raises(KeyError, match="unexpected programming defect"):
        optimize_truss_areas(three_member_truss())


def test_optimizer_returning_nonfinite_areas_is_not_reported_as_success(monkeypatch):
    import numpy as np
    import tessera_core.sizing as sizing_module

    def invalid_optimizer_result(*args, **kwargs):
        return SimpleNamespace(
            success=True,
            x=np.array([float("nan"), 0.001, 0.001]),
            message="synthetic invalid result",
            nit=1,
            nfev=1,
        )

    monkeypatch.setattr(sizing_module, "minimize", invalid_optimizer_result)
    result = optimize_truss_areas(three_member_truss())
    assert not result.success
    assert result.status == "OPTIMIZER_RETURNED_INVALID_CANDIDATE"
    assert result.candidate_model_fingerprint is None
    assert result.constraint_margins is None


def test_optimizer_constraint_buffer_must_be_between_zero_and_one():
    with pytest.raises(ValueError, match="OPTIMIZER_CONSTRAINT_BUFFER_FRACTION_INVALID"):
        optimize_truss_areas(
            three_member_truss(),
            problem=TrussSizingProblem(optimizer_constraint_buffer_fraction=1.0),
        )
