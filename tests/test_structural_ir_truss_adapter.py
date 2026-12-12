import json
from pathlib import Path

import pytest

from tessera_adapters.opensees_truss import compare_solvers, direct_stiffness
from tessera_adapters.structural_ir_truss import to_solver_inputs
from tessera_core.structural_ir import StructuralModel2D


FIXTURE = (
    Path(__file__).parent
    / "fixtures"
    / "structural_ir"
    / "tsiAB01_three_member_truss.json"
)


@pytest.fixture
def canonical_truss():
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return StructuralModel2D.model_validate(payload)


def test_golden_vector_translates_to_existing_solver_contract(canonical_truss):
    solver_model, load_N, node_map, member_map = to_solver_inputs(canonical_truss)

    assert node_map == {"N1": 1, "N2": 2, "N3": 3}
    assert member_map == {"M1": 1, "M2": 2, "M3": 3}
    assert solver_model["nodes"] == {
        1: (0.0, 0.0),
        2: (4.0, 0.0),
        3: (2.0, 3.0),
    }
    assert solver_model["supports"] == {1: (1, 1), 2: (0, 1)}
    assert solver_model["load_node"] == 3
    assert load_N == 100_000.0
    assert solver_model["E"] == 200e9
    assert [member["area"] for member in solver_model["members"]] == [0.001] * 3


def test_golden_vector_matches_independent_direct_stiffness_reference(canonical_truss):
    solver_model, load_N, _, _ = to_solver_inputs(canonical_truss)
    result = direct_stiffness(solver_model, load_N)

    assert result["displacements"][3][1] < 0.0
    assert result["reactions"][1][1] > 0.0
    assert result["reactions"][2][1] > 0.0
    assert set(result["axial_forces"]) == {1, 2, 3}


def test_golden_vector_opensees_and_reference_are_reconciled(canonical_truss):
    solver_model, load_N, _, _ = to_solver_inputs(canonical_truss)
    comparison = compare_solvers(
        solver_model,
        load_N,
        displacement_tolerance=1e-10,
        force_tolerance=1e-5,
        reaction_tolerance=1e-5,
    )

    assert comparison["passed"], comparison


def test_adapter_refuses_multiple_material_moduli(canonical_truss):
    from tessera_core.structural_ir import StructuralMaterial

    changed = canonical_truss.model_copy(update={
        "materials": canonical_truss.materials + (
            StructuralMaterial(
                id="STEEL-ALT",
                elastic_modulus_pa=190e9,
                density_kg_m3=7850.0,
            ),
        )
    })
    with pytest.raises(ValueError, match="requires one E value"):
        to_solver_inputs(changed)


def test_adapter_refuses_unsupported_horizontal_or_upward_load(canonical_truss):
    from tessera_core.structural_ir import (
        StructuralLoadCase2D,
        StructuralNodalLoad2D,
    )

    changed = canonical_truss.model_copy(update={
        "load_cases": (
            StructuralLoadCase2D(
                id="LC-01",
                name="Unsupported horizontal load",
                nodal_loads=(
                    StructuralNodalLoad2D(node_id="N3", fx_n=100.0, fy_n=-100000.0),
                ),
            ),
        )
    })
    with pytest.raises(ValueError, match="negative Y only"):
        to_solver_inputs(changed)


def test_adapter_refuses_multiple_load_cases(canonical_truss):
    from tessera_core.structural_ir import StructuralLoadCase2D

    changed = canonical_truss.model_copy(update={
        "load_cases": canonical_truss.load_cases + (
            StructuralLoadCase2D(id="LC-02", name="Second case"),
        )
    })
    with pytest.raises(ValueError, match="exactly one load case"):
        to_solver_inputs(changed)
