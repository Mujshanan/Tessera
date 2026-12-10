import json
from pathlib import Path

import pytest

from tessera_core.structural_ir import StructuralIR
from tessera_ifc.opensees_truss import IRToOpenSeesBlocked, to_opensees_2d_truss
from tessera_adapters.opensees_truss import compare_solvers


FIXTURE = Path(__file__).parent / "fixtures" / "three_member_truss.ir.json"


def valid_planar_ir():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    # This adapter test uses a controlled 2D idealization: all out-of-plane
    # translations are explicitly restrained and all omitted rotations free.
    for support in data["supports"]:
        support["restrained_dofs"][2] = True
        support["restrained_dofs"][3:] = [False, False, False]
        support["provenance"] = {
            "state": "SOURCE_EXPLICIT",
            "source_entities": [support["id"]],
        }
    data["supports"].append({
        "id": "SUP3",
        "node_id": "N3",
        "restrained_dofs": [False, False, True, False, False, False],
        "provenance": {"state": "SOURCE_EXPLICIT", "source_entities": ["SUP3"]},
    })
    data["assurance"] = {
        "interpretation_status": "PROPOSED",
        "validation_status": "NOT_VALIDATED",
        "engineering_approval": "NOT_APPROVED",
    }
    return StructuralIR.model_validate(data)


def test_ir_to_m3_mapping_reconciles_with_independent_reference():
    ir = valid_planar_ir()
    translated = to_opensees_2d_truss(ir)
    assert translated["execution_authorized"] is False
    assert translated["structural_ir_hash"] == ir.structural_ir_hash()
    assert translated["load_N"] == pytest.approx(100000.0)
    assert len(translated["model"]["nodes"]) == 3
    assert len(translated["model"]["members"]) == 3

    result = compare_solvers(translated["model"], translated["load_N"])
    assert result["passed"] is True


def test_adapter_blocks_missing_out_of_plane_restraint():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    data["assurance"] = {
        "interpretation_status": "PROPOSED",
        "validation_status": "NOT_VALIDATED",
        "engineering_approval": "NOT_APPROVED",
    }
    ir = StructuralIR.model_validate(data)
    with pytest.raises(IRToOpenSeesBlocked, match="OUT_OF_PLANE_TRANSLATION_MUST_BE_RESTRAINED"):
        to_opensees_2d_truss(ir)


def test_adapter_blocks_non_planar_geometry():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    data["nodes"][2]["coordinates"][2] = 0.2
    ir = StructuralIR.model_validate(data)
    with pytest.raises(IRToOpenSeesBlocked, match="NON_PLANAR_GEOMETRY_OUTSIDE_XY_PLANE"):
        to_opensees_2d_truss(ir)


def test_adapter_blocks_rigid_rotation_restraint_and_moments():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    data["supports"][0]["restrained_dofs"][2] = True
    data["supports"][0]["restrained_dofs"][3] = True
    data["supports"][1]["restrained_dofs"][2] = True
    data["supports"].append({
        "id": "SUP3", "node_id": "N3",
        "restrained_dofs": [False, False, True, False, False, False],
        "provenance": {"state": "SOURCE_EXPLICIT", "source_entities": ["SUP3"]},
    })
    data["nodal_loads"][0]["moment_nm"] = [0.0, 0.0, 1.0]
    ir = StructuralIR.model_validate(data)
    with pytest.raises(IRToOpenSeesBlocked) as error:
        to_opensees_2d_truss(ir)
    assert any(item.startswith("ROTATIONAL_RESTRAINTS_UNSUPPORTED") for item in error.value.issues)
    assert any(item.startswith("APPLIED_MOMENT_UNSUPPORTED") for item in error.value.issues)


def test_adapter_does_not_treat_ir_approval_fields_as_execution_authority():
    ir = valid_planar_ir()
    translated = to_opensees_2d_truss(ir)
    assert ir.solver_admissibility_issues()
    assert translated["execution_authorized"] is False


def test_adapter_rejects_multiple_material_moduli():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    data["materials"].append({
        "id": "MAT2", "material_type": "STEEL",
        "elastic_modulus_pa": 190e9,
        "provenance": {"state": "SOURCE_EXPLICIT", "source_entities": ["MAT2"]},
    })
    data["members"][0]["material_id"] = "MAT2"
    data["supports"][0]["restrained_dofs"][2] = True
    data["supports"][1]["restrained_dofs"][2] = True
    data["supports"].append({
        "id": "SUP3", "node_id": "N3",
        "restrained_dofs": [False, False, True, False, False, False],
        "provenance": {"state": "SOURCE_EXPLICIT", "source_entities": ["SUP3"]},
    })
    ir = StructuralIR.model_validate(data)
    with pytest.raises(IRToOpenSeesBlocked, match="MULTIPLE_ELASTIC_MODULI_UNSUPPORTED"):
        to_opensees_2d_truss(ir)
