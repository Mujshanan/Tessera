import json
from pathlib import Path

from tessera_core.structural_ir import StructuralIR
from tessera_core.structural_dependencies import AcceptanceSpec, extract_two_layer_contract
from tessera_core.dependency_graph import DepState, Disposition


FIXTURE = Path(__file__).parent / "fixtures" / "three_member_truss.ir.json"


def test_extracted_contract_separates_analysis_and_acceptance_dependencies():
    ir = StructuralIR.model_validate(json.loads(FIXTURE.read_text(encoding="utf-8")))
    graph, values = extract_two_layer_contract(
        ir, AcceptanceSpec(allowable_disp_m=0.003, code_clause_id="TEST-CLAUSE")
    )
    l1 = graph.effective_deps("L1_SOLVE_CERT", values)
    l2 = graph.effective_deps("L2_ACCEPT_CERT", values)
    assert "loads" in l1
    assert "material_E" in l1
    assert "allowable_disp" not in l1
    assert "code_clause_id" not in l1
    assert "L1_SOLVE_CERT" in l2
    assert "allowable_disp" in l2
    assert "code_clause_id" in l2


def test_acceptance_change_does_not_invalidate_analysis_contract():
    ir = StructuralIR.model_validate(json.loads(FIXTURE.read_text(encoding="utf-8")))
    graph, old = extract_two_layer_contract(
        ir, AcceptanceSpec(0.003, "CLAUSE-A")
    )
    _, new = extract_two_layer_contract(
        ir, AcceptanceSpec(0.002, "CLAUSE-A")
    )
    l1deps = graph.effective_deps("L1_SOLVE_CERT", old)
    l2deps = graph.effective_deps("L2_ACCEPT_CERT", old)
    statuses = {d: DepState.RESOLVED for d in l1deps | l2deps}
    assert graph.inheritance_disposition(
        "L1_SOLVE_CERT", old, new, statuses, statuses
    ) == Disposition.INHERITED
    assert graph.inheritance_disposition(
        "L2_ACCEPT_CERT", old, new, statuses, statuses
    ) == Disposition.REVALIDATE
