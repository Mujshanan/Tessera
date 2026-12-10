import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from tessera_core.structural_ir import StructuralIR


FIXTURE = Path(__file__).parent / "fixtures" / "three_member_truss.ir.json"


def load_fixture():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_three_member_truss_fixture_validates():
    ir = StructuralIR.model_validate(load_fixture())
    assert len(ir.nodes) == 3
    assert len(ir.members) == 3
    # Numerical preflight is separate from engineer release approval.
    assert not any("APPROVAL" in issue for issue in ir.solver_admissibility_issues())
    assert "ENGINEER_APPROVAL_REQUIRED" in ir.release_admissibility_issues()


def test_hash_is_stable_for_same_ir():
    first = StructuralIR.model_validate(load_fixture())
    second = StructuralIR.model_validate(load_fixture())
    assert first.structural_ir_hash() == second.structural_ir_hash()


def test_hash_changes_when_engineering_input_changes():
    data = load_fixture()
    first = StructuralIR.model_validate(data)
    data["members"][0]["section_id"] = "SEC2"
    # The altered reference must not pass validation; add a real section instead.
    data["sections"].append({
        "id": "SEC2", "section_type": "GENERAL", "area_m2": 0.002,
        "provenance": {"state": "SOURCE_EXPLICIT", "source_entities": ["IFC-SEC2"]}
    })
    second = StructuralIR.model_validate(data)
    assert first.structural_ir_hash() != second.structural_ir_hash()


def test_unknown_member_endpoint_is_rejected():
    data = load_fixture()
    data["members"][0]["end_node"] = "NODE-MISSING"
    with pytest.raises(ValidationError, match="unknown node"):
        StructuralIR.model_validate(data)


def test_unknown_material_reference_is_rejected():
    data = load_fixture()
    data["members"][0]["material_id"] = "MAT-MISSING"
    with pytest.raises(ValidationError, match="unknown material"):
        StructuralIR.model_validate(data)


def test_duplicate_node_ids_are_rejected():
    data = load_fixture()
    data["nodes"][1]["id"] = data["nodes"][0]["id"]
    with pytest.raises(ValidationError, match="Duplicate node ID"):
        StructuralIR.model_validate(data)


def test_ai_proposal_blocks_solver_admissibility():
    data = load_fixture()
    data["members"][0]["provenance"] = {"state": "AI_PROPOSED", "source_entities": ["IFC-M1"]}
    ir = StructuralIR.model_validate(data)
    assert "UNREVIEWED_AI_PROPOSAL" in ir.solver_admissibility_issues()


def test_missing_engineering_approval_blocks_release_not_numerical_verification():
    data = load_fixture()
    data["assurance"]["engineering_approval"] = "NOT_APPROVED"
    ir = StructuralIR.model_validate(data)
    assert not any("APPROVAL" in issue for issue in ir.solver_admissibility_issues())
    assert "ENGINEER_APPROVAL_REQUIRED" in ir.release_admissibility_issues()


def test_unknown_fields_are_rejected():
    data = load_fixture()
    data["unexpected"] = True
    with pytest.raises(ValidationError):
        StructuralIR.model_validate(data)


def test_ir_approval_flag_cannot_authenticate_itself():
    data = load_fixture()
    data["assurance"]["engineering_approval"] = "APPROVED"
    for support in data["supports"]:
        support["provenance"] = {
            "state": "SOURCE_EXPLICIT", "source_entities": [support["id"]]
        }
    ir = StructuralIR.model_validate(data)
    assert "UNAUTHENTICATED_ENGINEER_APPROVAL_ASSERTION" in ir.release_admissibility_issues()
    assert "UNAUTHENTICATED_ENGINEER_APPROVAL_PROVENANCE" not in ir.solver_admissibility_issues()


def test_engineer_approved_provenance_requires_external_authentication():
    data = load_fixture()
    data["members"][0]["provenance"] = {
        "state": "ENGINEER_APPROVED",
        "source_entities": ["IFC-M1"],
        "approval_id": "APPROVAL-001",
    }
    ir = StructuralIR.model_validate(data)
    assert "UNAUTHENTICATED_ENGINEER_APPROVAL_ASSERTION" in ir.release_admissibility_issues()
    assert "UNAUTHENTICATED_ENGINEER_APPROVAL_PROVENANCE" in ir.solver_admissibility_issues()


def test_ai_proposals_in_load_cases_systems_and_assumptions_block_preflight():
    variants = []
    load_case_data = load_fixture()
    load_case_data["load_cases"][0]["provenance"] = {
        "state": "AI_PROPOSED", "source_entities": ["AI-LOAD-CASE"]
    }
    variants.append(load_case_data)

    system_data = load_fixture()
    system_data.setdefault("systems", []).append({
        "id": "SYS-AI", "system_type": "TRUSS",
        "member_ids": [item["id"] for item in system_data["members"]],
        "surface_ids": [],
        "provenance": {"state": "AI_PROPOSED", "source_entities": ["AI-SYSTEM"]},
    })
    variants.append(system_data)

    assumption_data = load_fixture()
    assumption_data["assumptions"].append({
        "id": "ASSUMPTION-AI", "statement": "AI-generated restraint assumption",
        "status": "ACCEPTED",
        "provenance": {"state": "AI_PROPOSED", "source_entities": ["AI-ASSUMPTION"]},
    })
    variants.append(assumption_data)

    for data in variants:
        ir = StructuralIR.model_validate(data)
        assert "UNREVIEWED_AI_PROPOSAL" in ir.solver_admissibility_issues()


def test_engineer_approved_load_case_and_assumption_provenance_blocks_release():
    data = load_fixture()
    data["load_cases"][0]["provenance"] = {
        "state": "ENGINEER_APPROVED", "source_entities": ["LOAD-CASE-1"],
        "approval_id": "ASSERTED-APPROVAL-LOAD-CASE",
    }
    data["assumptions"].append({
        "id": "ASSUMPTION-APPROVED", "statement": "Asserted approval assumption",
        "status": "ACCEPTED",
        "provenance": {
            "state": "ENGINEER_APPROVED", "source_entities": ["ASSUMPTION-APPROVED"],
            "approval_id": "ASSERTED-APPROVAL-ASSUMPTION",
        },
    })
    ir = StructuralIR.model_validate(data)
    assert "UNAUTHENTICATED_ENGINEER_APPROVAL_PROVENANCE" in ir.solver_admissibility_issues()
    assert "UNAUTHENTICATED_ENGINEER_APPROVAL_ASSERTION" in ir.release_admissibility_issues()
