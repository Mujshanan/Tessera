"""Narrow Structural IR to M3/OpenSeesPy planar-truss mapping.

This is a deterministic model translator only. It does not authenticate
engineering approval, admit a CAL_REQUIRED run, or authorize solver dispatch.
The caller must complete CAL admission and approval checks separately.
"""
from __future__ import annotations

from math import isclose, isfinite
from typing import Any

from tessera_core.structural_ir import StructuralIR


class IRToOpenSeesBlocked(ValueError):
    """Raised when the IR is outside the supported M3 planar-truss subset."""

    def __init__(self, issues: list[str]):
        self.issues = issues
        super().__init__("IR-to-OpenSees conversion blocked: " + "; ".join(issues))


def to_opensees_2d_truss(
    ir: StructuralIR,
    *,
    load_case_id: str | None = None,
    planar_tolerance_m: float = 1e-9,
) -> dict[str, Any]:
    """Translate a narrow, explicitly supported IR subset into the M3 model shape.

    The returned object is solver input, not a CAL admission or release token.
    The caller remains responsible for authoritative admission before execution.
    """
    if not isinstance(ir, StructuralIR):
        raise TypeError("ir must be a validated StructuralIR instance")

    issues: list[str] = []
    if ir.project.length_unit != "m" or ir.project.force_unit != "N":
        issues.append("SI_METRE_NEWTON_UNITS_REQUIRED")
    if ir.project.coordinate_system != "local_cartesian":
        issues.append("LOCAL_CARTESIAN_COORDINATES_REQUIRED")
    if not isinstance(planar_tolerance_m, (int, float)) or isinstance(planar_tolerance_m, bool) or not isfinite(float(planar_tolerance_m)) or planar_tolerance_m <= 0:
        issues.append("PLANAR_TOLERANCE_MUST_BE_FINITE_AND_POSITIVE")

    if ir.surfaces:
        issues.append("SURFACE_ELEMENTS_UNSUPPORTED")
    if ir.connections:
        issues.append("EXPLICIT_CONNECTION_SEMANTICS_UNSUPPORTED")
    if ir.load_combinations:
        issues.append("LOAD_COMBINATIONS_UNSUPPORTED")
    if not ir.members:
        issues.append("NO_MEMBERS")

    node_ids = sorted(node.id for node in ir.nodes)
    node_by_id = {node.id: node for node in ir.nodes}
    z_values = [float(node.coordinates[2]) for node in ir.nodes]
    if z_values and any(
        not isclose(value, z_values[0], rel_tol=0.0, abs_tol=float(planar_tolerance_m))
        for value in z_values[1:]
    ):
        issues.append("NON_PLANAR_GEOMETRY_OUTSIDE_XY_PLANE")

    materials = {item.id: item for item in ir.materials}
    sections = {item.id: item for item in ir.sections}
    elastic_moduli: list[float] = []
    for member in ir.members:
        if member.member_type != "TRUSS":
            issues.append(f"NON_TRUSS_MEMBER_UNSUPPORTED:{member.id}")
        material = materials.get(member.material_id)
        section = sections.get(member.section_id)
        if material is None or material.elastic_modulus_pa is None:
            issues.append(f"MEMBER_ELASTIC_MODULUS_MISSING:{member.id}")
        else:
            elastic_moduli.append(float(material.elastic_modulus_pa))
        if section is None:
            issues.append(f"MEMBER_SECTION_MISSING:{member.id}")
        elif not isfinite(float(section.area_m2)) or section.area_m2 <= 0:
            issues.append(f"MEMBER_AREA_INVALID:{member.id}")

    if elastic_moduli and any(
        not isclose(value, elastic_moduli[0], rel_tol=1e-12, abs_tol=0.0)
        for value in elastic_moduli[1:]
    ):
        issues.append("MULTIPLE_ELASTIC_MODULI_UNSUPPORTED")

    supports_by_node: dict[str, Any] = {}
    for support in ir.supports:
        if support.node_id in supports_by_node:
            issues.append(f"DUPLICATE_SUPPORT_FOR_NODE:{support.node_id}")
        supports_by_node[support.node_id] = support
        if any(value is not None for value in (support.stiffness or [])):
            issues.append(f"ELASTIC_SUPPORTS_UNSUPPORTED:{support.id}")
        dofs = support.restrained_dofs
        # This 2D model has no out-of-plane translation or rotational DOFs.
        # Require Z translation fixed and all rotations free, so the omitted
        # degrees of freedom cannot silently change the represented system.
        if len(dofs) != 6 or dofs[2] is not True:
            issues.append(f"OUT_OF_PLANE_TRANSLATION_MUST_BE_RESTRAINED:{support.id}")
        if len(dofs) == 6 and any(dofs[3:]):
            issues.append(f"ROTATIONAL_RESTRAINTS_UNSUPPORTED:{support.id}")

    if set(supports_by_node) != set(node_ids):
        issues.append("EXPLICIT_SUPPORT_CONDITION_REQUIRED_FOR_EVERY_NODE")

    if load_case_id is None:
        if len(ir.load_cases) == 1:
            selected_case_id = ir.load_cases[0].id
        else:
            selected_case_id = None
            issues.append("EXPLICIT_SINGLE_LOAD_CASE_REQUIRED")
    else:
        selected_case_id = load_case_id
        if selected_case_id not in {item.id for item in ir.load_cases}:
            issues.append("UNKNOWN_LOAD_CASE")

    selected_loads = [
        load for load in ir.nodal_loads
        if load.load_case_id == selected_case_id
    ] if selected_case_id is not None else []
    force_by_node: dict[str, list[float]] = {}
    for load in selected_loads:
        force = [float(value) for value in load.force_n]
        moment = [float(value) for value in load.moment_nm]
        if not isclose(force[2], 0.0, abs_tol=1e-12):
            issues.append(f"OUT_OF_PLANE_LOAD_UNSUPPORTED:{load.id}")
        if any(not isclose(value, 0.0, abs_tol=1e-12) for value in moment):
            issues.append(f"APPLIED_MOMENT_UNSUPPORTED:{load.id}")
        total = force_by_node.setdefault(load.node_id, [0.0, 0.0, 0.0])
        for index in range(3):
            total[index] += force[index]

    active_loads = {
        node_id: force for node_id, force in force_by_node.items()
        if any(not isclose(value, 0.0, abs_tol=1e-12) for value in force)
    }
    if len(active_loads) != 1:
        issues.append("EXACTLY_ONE_NONZERO_LOADED_NODE_REQUIRED")
    load_node_id = next(iter(active_loads), None)
    load_force = active_loads.get(load_node_id, [0.0, 0.0, 0.0])
    if not isclose(load_force[0], 0.0, abs_tol=1e-12):
        issues.append("HORIZONTAL_LOAD_UNSUPPORTED")
    if not isclose(load_force[1], 0.0, abs_tol=1e-12) and load_force[1] >= 0:
        issues.append("ONLY_DOWNWARD_GLOBAL_Y_LOAD_SUPPORTED")
    if isclose(load_force[1], 0.0, abs_tol=1e-12):
        issues.append("NONZERO_DOWNWARD_GLOBAL_Y_LOAD_REQUIRED")

    if issues:
        raise IRToOpenSeesBlocked(sorted(set(issues)))

    node_map = {source_id: index + 1 for index, source_id in enumerate(node_ids)}
    member_ids = sorted(member.id for member in ir.members)
    member_map = {source_id: index + 1 for index, source_id in enumerate(member_ids)}
    model = {
        "nodes": {
            node_map[node_id]: (
                float(node_by_id[node_id].coordinates[0]),
                float(node_by_id[node_id].coordinates[1]),
            )
            for node_id in node_ids
        },
        "members": [
            {
                "id": member_map[member.id],
                "i": node_map[member.start_node],
                "j": node_map[member.end_node],
                "area": float(sections[member.section_id].area_m2),
                "role": member.member_type,
            }
            for member in sorted(ir.members, key=lambda item: item.id)
        ],
        "E": elastic_moduli[0],
        "supports": {
            node_map[node_id]: tuple(supports_by_node[node_id].restrained_dofs[:2])
            for node_id in node_ids
        },
        "load_node": node_map[load_node_id],
    }
    return {
        "model": model,
        "load_N": -float(load_force[1]),
        "load_case_id": selected_case_id,
        "node_id_map": node_map,
        "member_id_map": member_map,
        "structural_ir_hash": ir.structural_ir_hash(),
        "execution_authorized": False,
    }
