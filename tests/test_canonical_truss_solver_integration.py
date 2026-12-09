"""End-to-end numerical check from canonical model to both solvers."""
from tessera_adapters.opensees_truss import compare_solvers
from tessera_core.benchmarks import three_member_truss


def test_canonical_model_preserves_three_member_solver_response():
    canonical = three_member_truss()
    adapter_input = canonical.to_opensees_truss_adapter_dict()
    result = compare_solvers(adapter_input, adapter_input["load_N"])

    assert result["passed"]
    assert result["max_displacement_error_m"] <= 1e-10
    assert result["max_reaction_error_N"] <= 1e-5
    assert result["max_member_force_error_N"] <= 1e-5

    # Reference-level engineering checks for this symmetric fixture.
    ref = result["reference"]
    assert abs(ref["reactions"][1][1] - 50_000.0) <= 1e-5
    assert abs(ref["reactions"][2][1] - 50_000.0) <= 1e-5
    assert abs(ref["axial_forces"][1] - 33_333.3333333333) <= 1e-5
    assert abs(ref["axial_forces"][2] + 60_092.5212577332) <= 1e-5
    assert abs(ref["axial_forces"][3] + 60_092.5212577332) <= 1e-5


def test_canonical_adapter_input_is_rebuilt_for_each_load_case():
    baseline = three_member_truss(100_000.0)
    scaled = three_member_truss(125_000.0)

    first = baseline.to_opensees_truss_adapter_dict()
    second = scaled.to_opensees_truss_adapter_dict()

    a = compare_solvers(first, first["load_N"])
    b = compare_solvers(second, second["load_N"])

    assert a["passed"] and b["passed"]
    assert abs(b["reference"]["reactions"][1][1] / a["reference"]["reactions"][1][1] - 1.25) < 1e-12
    assert abs(b["reference"]["axial_forces"][2] / a["reference"]["axial_forces"][2] - 1.25) < 1e-12
