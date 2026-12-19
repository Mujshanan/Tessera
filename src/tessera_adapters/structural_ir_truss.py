"""Explicit adapter from the narrow Structural IR to the existing 2D truss solver.

The adapter rejects unsupported semantics instead of silently dropping them.
It currently supports one material modulus and one downward vertical nodal load.
"""
from __future__ import annotations

import math

from tessera_core.structural_ir import StructuralModel2D


def to_solver_model(model: StructuralModel2D) -> tuple[dict, dict, dict]:
    """Return (solver_model, node_id_map, member_id_map).

    Native IR identifiers are mapped deterministically to positive integer IDs
    required by the current OpenSeesPy/direct-stiffness adapter. The maps are
    returned so results can be translated back without losing identity.
    """
    if not isinstance(model, StructuralModel2D):
        raise TypeError("model must be a validated StructuralModel2D instance")

    material_moduli = {item.elastic_modulus_pa for item in model.materials}
    if len(material_moduli) != 1:
        raise ValueError("SOLVER_ADAPTER_UNSUPPORTED: solver vertical slice requires one E value")

    node_ids = sorted(item.id for item in model.nodes)
    member_ids = sorted(item.id for item in model.members)
    node_id_map = {native_id: index for index, native_id in enumerate(node_ids, start=1)}
    member_id_map = {native_id: index for index, native_id in enumerate(member_ids, start=1)}

    nodes_by_id = {item.id: item for item in model.nodes}
    materials_by_id = {item.id: item for item in model.materials}
    sections_by_id = {item.id: item for item in model.sections}

    solver_nodes = {
        node_id_map[native_id]: (nodes_by_id[native_id].x_m, nodes_by_id[native_id].y_m)
        for native_id in node_ids
    }
    solver_members = []
    for member in sorted(model.members, key=lambda item: item.id):
        solver_members.append({
            "id": member_id_map[member.id],
            "i": node_id_map[member.node_i],
            "j": node_id_map[member.node_j],
            "area": sections_by_id[member.section_id].area_m2,
        })

    solver_supports = {
        node_id_map[support.node_id]: (int(support.fix_x), int(support.fix_y))
        for support in model.supports
    }
    solver_model = {
        "nodes": solver_nodes,
        "members": solver_members,
        "E": next(iter(material_moduli)),
        "supports": solver_supports,
        "load_node": None,
    }
    return solver_model, node_id_map, member_id_map


def to_solver_load(model: StructuralModel2D, node_id_map: dict[str, int]) -> tuple[int, float]:
    """Translate the single supported negative-global-Y nodal load."""
    if len(model.load_cases) != 1:
        raise ValueError("SOLVER_ADAPTER_UNSUPPORTED: exactly one load case is supported")
    loads = model.load_cases[0].nodal_loads
    if len(loads) != 1:
        raise ValueError("SOLVER_ADAPTER_UNSUPPORTED: exactly one nodal load is supported")
    load = loads[0]
    if load.fx_n != 0.0 or load.fy_n >= 0.0:
        raise ValueError("SOLVER_ADAPTER_UNSUPPORTED: load must act in global negative Y only")
    if not math.isfinite(load.fy_n):
        raise ValueError("SOLVER_ADAPTER_INVALID: load must be finite")
    if load.node_id not in node_id_map:
        raise ValueError("SOLVER_ADAPTER_INVALID: load node is unmapped")
    return node_id_map[load.node_id], abs(load.fy_n)


def to_solver_inputs(model: StructuralModel2D) -> tuple[dict, float, dict, dict]:
    """Translate a validated IR model to the current solver's input contract."""
    solver_model, node_id_map, member_id_map = to_solver_model(model)
    load_node, load_N = to_solver_load(model, node_id_map)
    solver_model["load_node"] = load_node
    return solver_model, load_N, node_id_map, member_id_map
