"""Dependency contracts for the bounded Tessera three-member truss IR.

The extractor operates on the typed StructuralIR object plus a separate
acceptance specification. It does not claim arbitrary Python/IFC semantic
completeness; unsupported or absent inputs remain unresolved and block use.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from tessera_core.dependency_graph import (
    DepEdge, DepKind, DependencyGraph,
)
from tessera_core.structural_ir import StructuralIR


@dataclass(frozen=True)
class AcceptanceSpec:
    allowable_disp_m: float
    code_clause_id: str
    schema_version: str = "CAL-ACCEPT-001"


def extract_two_layer_contract(
    ir: StructuralIR,
    acceptance: AcceptanceSpec,
) -> tuple[DependencyGraph, dict[str, Any]]:
    """Extract explicit value nodes and certificate edges from supported IR fields."""
    graph = DependencyGraph()
    values: dict[str, Any] = {}
    l1 = "L1_SOLVE_CERT"
    l2 = "L2_ACCEPT_CERT"

    def node(key: str, value: Any, kind: DepKind = DepKind.DIRECT) -> None:
        values[key] = value
        graph.add(DepEdge(l1, key, kind))

    # Geometry and topology are separate identities and values.
    node("geometry", tuple(
        (n.id, tuple(n.coordinates)) for n in sorted(ir.nodes, key=lambda x: x.id)
    ))
    node("connectivity", tuple(
        (m.id, m.start_node, m.end_node) for m in sorted(ir.members, key=lambda x: x.id)
    ))
    node("material_E", tuple(
        (m.id, ir_material.elastic_modulus_pa)
        for m in sorted(ir.members, key=lambda x: x.id)
        for ir_material in [next(x for x in ir.materials if x.id == m.material_id)]
    ))
    node("section_area", tuple(
        (m.id, next(x.area_m2 for x in ir.sections if x.id == m.section_id))
        for m in sorted(ir.members, key=lambda x: x.id)
    ))
    node("supports", tuple(
        (s.id, s.node_id, tuple(s.restrained_dofs), tuple(s.stiffness or ()))
        for s in sorted(ir.supports, key=lambda x: x.id)
    ))
    node("loads", tuple(
        (x.id, x.load_case_id, x.node_id, tuple(x.force_n), tuple(x.moment_nm))
        for x in sorted(ir.nodal_loads, key=lambda x: x.id)
    ))
    node("solver_config", {
        "analysis": "linear_static",
        "algorithm": "Linear",
        "system": "BandGeneral",
        "constraints": "Transformation",
        "tolerance": 1e-12,
        "max_iterations": 20,
    }, DepKind.CONFIG)
    node("analysis_assumptions", (
        "2D_PIN_JOINTED_TRUSS", "LINEAR_ELASTIC", "SMALL_DISPLACEMENT",
        "GLOBAL_XY", "SI_M_N",
    ), DepKind.EXTERNAL_REQ)
    node("mesh_or_element_formulation", "OpenSees_truss_2D_and_DSM_bar_element", DepKind.CONFIG)
    node("dsm_result", "REQUIRES_CURRENT_RUN_EVIDENCE")
    node("opensees_result", "REQUIRES_CURRENT_RUN_EVIDENCE")
    node("cross_solver_tolerance", (1e-10, 1e-5, 1e-5), DepKind.CONFIG)

    # The L1 certificate identity is a value-bearing dependency of L2.
    # This digest changes when any canonical StructuralIR input changes.
    values[l1] = ir.structural_ir_hash()
    # L2 depends on the L1 certificate, not directly on every L1 input.
    graph.add(DepEdge(l2, l1))
    values["allowable_disp"] = acceptance.allowable_disp_m
    values["code_clause_id"] = acceptance.code_clause_id
    values["acceptance_schema"] = acceptance.schema_version
    graph.add(DepEdge(l2, "allowable_disp"))
    graph.add(DepEdge(l2, "code_clause_id", DepKind.EXTERNAL_REQ))
    graph.add(DepEdge(l2, "acceptance_schema", DepKind.CONFIG))
    return graph, values
