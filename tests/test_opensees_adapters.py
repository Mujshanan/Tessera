import math

import pytest

from tessera_adapters.opensees_cantilever import run_cantilever
from tessera_adapters.opensees_truss import compare_solvers, run_opensees


def test_cantilever_matches_euler_bernoulli_reference():
    E, I, L, P = 200e9, 8.1e-6, 3.0, 10_000.0
    result = run_cantilever(
        E_pa=E, I_m4=I, A_m2=0.01,
        length_m=L, tip_load_n=P, n_elements=2,
    )
    expected_v = -(P * L**3) / (3 * E * I)
    expected_theta = -(P * L**2) / (2 * E * I)
    assert math.isclose(result["output"]["tip_vertical_m"], expected_v, abs_tol=1e-9)
    assert math.isclose(result["output"]["tip_rotation_rad"], expected_theta, abs_tol=1e-9)
    assert math.isclose(result["output"]["support_vertical_N"], P, abs_tol=1e-6)


def truss_model():
    return {
        "nodes": {1: (0.0, 0.0), 2: (4.0, 0.0), 3: (2.0, 3.0)},
        "members": [
            {"id": 1, "i": 1, "j": 2, "area": 0.001},
            {"id": 2, "i": 1, "j": 3, "area": 0.001},
            {"id": 3, "i": 2, "j": 3, "area": 0.001},
        ],
        "E": 200e9,
        "supports": {1: (1, 1), 2: (0, 1)},
        "load_node": 3,
    }


def test_truss_opensees_matches_independent_direct_stiffness():
    result = compare_solvers(truss_model(), 100_000.0)
    assert result["passed"]
    assert result["max_displacement_error_m"] <= 1e-10
    assert result["max_reaction_error_N"] <= 1e-5
    assert result["max_member_force_error_N"] <= 1e-5


def test_truss_rejects_zero_area_before_analysis():
    model = truss_model()
    model["members"][0]["area"] = 0.0
    with pytest.raises(ValueError, match="SECTION_INVALID"):
        run_opensees(model, 100_000.0)
