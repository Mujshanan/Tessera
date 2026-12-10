"""Fail-closed conversion from explicit IFC inventory to Structural IR.

This adapter supports straight two-point IfcPolyline Axis representations for
IfcStructuralCurveMember, explicit point-connection placements, and exactly two
IfcRelConnectsStructuralMember endpoints per member. Section/material semantics
and member classifications must be supplied explicitly by an engineer or a
separately verified mapping; they are never inferred here.
"""
from __future__ import annotations

from math import dist, isclose, isfinite
from typing import Any

from tessera_core.structural_ir import (
    Assurance,
    Material,
    Member,
    Node,
    Project,
    Provenance,
    Section,
    Source,
    Support,
    LoadCase,
    NodalLoad,
    StructuralIR,
)


def _valid_xyz(value: Any) -> bool:
    """Accept only finite numeric 3-vectors from untrusted inventory data."""
    return (
        isinstance(value, (list, tuple))
        and len(value) == 3
        and all(
            isinstance(component, (int, float))
            and not isinstance(component, bool)
            and isfinite(float(component))
            for component in value
        )
    )


class IFCToIRBlocked(ValueError):
    """Raised when source evidence is insufficient for deterministic IR creation."""

    def __init__(self, issues: list[str]):
        self.issues = issues
        super().__init__("IFC-to-IR conversion blocked: " + "; ".join(issues))


def convert_inventory_to_ir(
    inventory: dict[str, Any],
    *,
    project: dict[str, Any],
    source_revision: str,
    section_by_member: dict[str, dict[str, Any]],
    material_by_member: dict[str, dict[str, Any]],
    member_type_by_guid: dict[str, str],
    coordinate_tolerance_m: float = 1e-6,
    load_unit_scales: dict[str, Any] | None = None,
    support_unit_scales: dict[str, Any] | None = None,
) -> StructuralIR:
    """Build a proposed IR only when explicit topology and engineering mappings exist.

    The resulting IR is intentionally NOT_VALIDATED and NOT_APPROVED. This
    function performs data conversion and geometric consistency checks only;
    it is not a design check, CAL admission, or engineering approval.
    """
    blockers: list[str] = []
    blockers.extend(f"SOURCE_SUPPORT_EXTRACTION:{issue}" for issue in inventory.get("support_issues", []))
    blockers.extend(f"SOURCE_LOAD_EXTRACTION:{issue}" for issue in inventory.get("load_issues", []))
    tolerance_valid = (
        isinstance(coordinate_tolerance_m, (int, float))
        and not isinstance(coordinate_tolerance_m, bool)
        and isfinite(float(coordinate_tolerance_m))
        and coordinate_tolerance_m > 0
    )
    if not tolerance_valid:
        blockers.append("COORDINATE_TOLERANCE_MUST_BE_FINITE_AND_POSITIVE")
        coordinate_tolerance_m = 0.0
    if inventory.get("status") == "INCOMPLETE":
        blockers.append("SOURCE_STRUCTURAL_INVENTORY_INCOMPLETE")

    source = inventory.get("source", {})
    if not source.get("file_sha256") or not source.get("ifc_schema"):
        blockers.append("SOURCE_IDENTITY_OR_SCHEMA_MISSING")
    if not isinstance(source_revision, str) or not source_revision.strip():
        blockers.append("SOURCE_REVISION_MISSING")
    if project.get("length_unit") != "m":
        blockers.append("IR_COORDINATE_UNIT_MUST_BE_METRES")
    if project.get("coordinate_system") != "local_cartesian":
        blockers.append("IFC_COORDINATES_REQUIRE_LOCAL_CARTESIAN_PROJECT_FRAME")

    entities = inventory.get("structural_entities", [])
    members = {
        item["source_id"]: item
        for item in entities
        if item.get("ifc_type") == "IfcStructuralCurveMember"
    }
    connections = {
        item["source_id"]: item
        for item in entities
        if item.get("ifc_type") == "IfcStructuralPointConnection"
    }
    axes = {
        item["source_member"]: item
        for item in inventory.get("member_axes", [])
    }
    positions = {
        item["source_connection"]: item["coordinates_m"]
        for item in inventory.get("connection_positions", [])
    }
    relationships = [
        item for item in inventory.get("structural_relationships", [])
        if item.get("ifc_type") in {"IfcRelConnectsStructuralMember", "IfcRelConnectsWithEccentricity"}
    ]
    for relationship in relationships:
        if relationship.get("has_eccentricity"):
            blockers.append(f"MEMBER_ECCENTRICITY_UNSUPPORTED:{relationship.get('source_id')}")
        if relationship.get("applied_condition") is not None or relationship.get("has_additional_conditions"):
            blockers.append(f"MEMBER_CONNECTION_RELEASE_CONDITIONS_UNSUPPORTED:{relationship.get('source_id')}")
        if relationship.get("has_condition_coordinate_system"):
            blockers.append(f"MEMBER_CONNECTION_CONDITION_COORDINATE_SYSTEM_UNSUPPORTED:{relationship.get('source_id')}")

    if not members:
        blockers.append("NO_EXPLICIT_CURVE_MEMBERS")
    if set(axes) != set(members):
        blockers.append("NOT_ALL_CURVE_MEMBER_AXES_EXTRACTED")
    if set(positions) != set(connections):
        blockers.append("NOT_ALL_POINT_CONNECTION_POSITIONS_EXTRACTED")

    member_nodes: dict[str, tuple[str, str]] = {}
    node_coordinates: dict[str, list[float]] = {}
    for guid, member in sorted(members.items()):
        if guid not in axes:
            continue
        axis = axes[guid]
        points = axis.get("points_m", [])
        if axis.get("curve_type") != "IfcPolyline" or not isinstance(points, (list, tuple)) or len(points) != 2:
            blockers.append(f"UNSUPPORTED_MEMBER_AXIS_GEOMETRY:{guid}")
            continue
        if not all(_valid_xyz(point) for point in points):
            blockers.append(f"INVALID_MEMBER_AXIS_COORDINATES:{guid}")
            continue

        links = [
            rel for rel in relationships
            if rel.get("relating_member") == guid
        ]
        endpoint_ids = [rel.get("related_connection") for rel in links]
        if len(endpoint_ids) != 2 or len(set(endpoint_ids)) != 2:
            blockers.append(f"MEMBER_REQUIRES_TWO_DISTINCT_CONNECTIONS:{guid}")
            continue
        if any(endpoint not in connections or endpoint not in positions for endpoint in endpoint_ids):
            blockers.append(f"MEMBER_CONNECTION_REFERENCE_UNRESOLVED:{guid}")
            continue
        if any(not _valid_xyz(positions[endpoint]) for endpoint in endpoint_ids):
            blockers.append(f"INVALID_POINT_CONNECTION_COORDINATES:{guid}")
            continue

        start_xyz, end_xyz = points[0], points[1]
        endpoint_a, endpoint_b = endpoint_ids
        xyz_a, xyz_b = positions[endpoint_a], positions[endpoint_b]
        direct = dist(start_xyz, xyz_a) <= coordinate_tolerance_m and dist(end_xyz, xyz_b) <= coordinate_tolerance_m
        reverse = dist(start_xyz, xyz_b) <= coordinate_tolerance_m and dist(end_xyz, xyz_a) <= coordinate_tolerance_m
        if not (direct or reverse):
            blockers.append(f"MEMBER_AXIS_CONNECTION_COORDINATES_MISMATCH:{guid}")
            continue
        start_connection, end_connection = (endpoint_a, endpoint_b) if direct else (endpoint_b, endpoint_a)
        start_node = f"IFC-NODE:{start_connection}"
        end_node = f"IFC-NODE:{end_connection}"
        member_nodes[guid] = (start_node, end_node)
        node_coordinates[start_node] = list(positions[start_connection])
        node_coordinates[end_node] = list(positions[end_connection])

        if guid not in section_by_member:
            blockers.append(f"SECTION_MAPPING_MISSING:{guid}")
        if guid not in material_by_member:
            blockers.append(f"MATERIAL_MAPPING_MISSING:{guid}")
        if guid not in member_type_by_guid:
            blockers.append(f"MEMBER_TYPE_MAPPING_MISSING:{guid}")


    # AppliedCondition is optional in IFC. An absent condition means no
    # additional support at that connection; only present conditions are
    # converted. Never synthesize a restraint or spring for an absent value.
    support_records = inventory.get("support_conditions", [])
    support_connection_ids = [record.get("source_connection") for record in support_records]
    if len(support_connection_ids) != len(set(support_connection_ids)):
        blockers.append("DUPLICATE_SUPPORT_CONDITION_FOR_POINT_CONNECTION")

    # Point supports: only explicit IFC4 Boolean fixed/free conditions are
    # normalized without an external stiffness-unit mapping.
    ir_supports: list[Support] = []
    for record in support_records:
        support_blocker_start = len(blockers)
        connection_id = record.get("source_connection")
        condition_id = record.get("source_condition")
        if record.get("condition_type") != "IfcBoundaryNodeCondition":
            blockers.append(f"UNSUPPORTED_BOUNDARY_CONDITION_TYPE:{connection_id}")
            continue
        if record.get("connection_axes_global") is not True:
            blockers.append(f"SUPPORT_CONNECTION_AXES_NOT_GLOBAL:{connection_id}")
            continue
        dofs = record.get("dofs", {})
        ordered_names = (
            "TranslationalStiffnessX", "TranslationalStiffnessY", "TranslationalStiffnessZ",
            "RotationalStiffnessX", "RotationalStiffnessY", "RotationalStiffnessZ",
        )
        restrained: list[bool] = []
        stiffness: list[float | None] = []
        spring_scale_used = False
        for name in ordered_names:
            item = dofs.get(name, {})
            kind, value = item.get("kind"), item.get("value")
            if kind == "BOOLEAN" and isinstance(value, bool):
                restrained.append(value)
                stiffness.append(None)
            elif (kind == "NUMERIC" and isinstance(value, (int, float))
                  and not isinstance(value, bool) and isfinite(float(value))):
                if value < 0:
                    blockers.append(f"NEGATIVE_SUPPORT_STIFFNESS_REQUIRES_STABILITY_REVIEW:{connection_id}:{name}")
                    restrained.append(False)
                    stiffness.append(None)
                    continue
                scale_key = "translation_to_n_per_m" if name.startswith("Translational") else "rotation_to_nm_per_rad"
                scale = (support_unit_scales or {}).get(scale_key)
                mapping_id = (support_unit_scales or {}).get("mapping_id")
                if (not isinstance(scale, (int, float)) or isinstance(scale, bool)
                    or not isfinite(float(scale)) or scale <= 0
                    or not isinstance(mapping_id, str) or not mapping_id.strip()):
                    blockers.append(f"ELASTIC_SUPPORT_STIFFNESS_REQUIRES_UNIT_MAPPING:{connection_id}:{name}")
                    restrained.append(False)
                    stiffness.append(None)
                else:
                    spring_scale_used = True
                    restrained.append(False)
                    stiffness.append(float(value) * float(scale))
            else:
                blockers.append(f"SUPPORT_DOF_UNSPECIFIED_OR_UNSUPPORTED:{connection_id}:{name}")
                restrained.append(False)
                stiffness.append(None)
        if connection_id not in connections or f"IFC-NODE:{connection_id}" not in node_coordinates:
            blockers.append(f"SUPPORT_TARGET_NOT_NORMALIZED_NODE:{connection_id}")
        if len(blockers) == support_blocker_start:
            ir_supports.append(Support(
                id=f"IFC-SUPPORT:{connection_id}",
                node_id=f"IFC-NODE:{connection_id}",
                restrained_dofs=restrained,
                stiffness=stiffness,
                provenance=Provenance(
                    state="EXTERNALLY_MAPPED" if spring_scale_used else "SOURCE_EXPLICIT",
                    source_entities=[connection_id, condition_id],
                    rule_id=str((support_unit_scales or {}).get("mapping_id")) if spring_scale_used else None,
                    note=(
                        "Explicit IfcBoundaryNodeCondition; spring stiffness scaled using an external unit mapping."
                        if spring_scale_used else
                        "Explicit IfcBoundaryNodeCondition; Boolean TRUE means fixed and FALSE means free."
                    ),
                ),
            ))

    # Nodal point actions: only GLOBAL_COORDS point forces are normalized.
    # Unit scales are explicit external mappings; no unit convention is guessed.
    load_group_ids = {
        item["source_id"] for item in entities
        if item.get("ifc_type") in {"IfcStructuralLoadGroup", "IfcStructuralLoadCase"}
    }
    for assignment in inventory.get("factor_group_assignments", []):
        if set(assignment.get("related_objects", [])) & load_group_ids:
            blockers.append(
                f"LOAD_COMBINATION_FACTOR_ASSIGNMENT_UNSUPPORTED:{assignment.get('source_id')}"
            )
    ir_load_cases: dict[str, LoadCase] = {}
    ir_nodal_loads: list[NodalLoad] = []
    actions = inventory.get("structural_actions", [])
    group_by_id = {
        item["source_id"]: item for item in entities
        if item.get("ifc_type") in {"IfcStructuralLoadGroup", "IfcStructuralLoadCase"}
    }
    # Reject unsupported hierarchy/combinations even if no point-action record
    # is present in this narrow conversion slice.
    for assignment in inventory.get("factor_group_assignments", []):
        if set(assignment.get("related_objects", [])) & set(group_by_id):
            blockers.append(f"LOAD_COMBINATION_FACTORS_UNSUPPORTED:{assignment.get('source_id')}")
    for assignment in inventory.get("load_group_assignments", []):
        if assignment.get("other_related_objects"):
            blockers.append(f"NESTED_LOAD_GROUP_CONTENT_UNSUPPORTED:{assignment.get('load_group')}")
    if actions:
        scales = load_unit_scales or {}
        scale_is_external = load_unit_scales is not None
        force_scale = scales.get("force_to_n", source.get("force_scale_to_n"))
        moment_scale = scales.get("moment_to_nm", source.get("moment_scale_to_nm"))
        force_unit_label = scales.get("force_unit") if scale_is_external else "IFC declared force unit"
        moment_unit_label = scales.get("moment_unit") if scale_is_external else "IFC declared torque unit"
        mapping_id = (
            scales.get("mapping_id") if scale_is_external else
            (f"IFC-UNIT-ASSIGNMENT:{source.get('unit_assignment_id')}"
             if source.get("unit_assignment_id") else None)
        )
        units_valid = (
            isinstance(force_scale, (int, float)) and not isinstance(force_scale, bool)
            and isfinite(float(force_scale)) and force_scale > 0
            and isinstance(moment_scale, (int, float)) and not isinstance(moment_scale, bool)
            and isfinite(float(moment_scale)) and moment_scale > 0
            and isinstance(force_unit_label, str) and bool(force_unit_label.strip())
            and isinstance(moment_unit_label, str) and bool(moment_unit_label.strip())
            and isinstance(mapping_id, str) and bool(mapping_id.strip())
        )
        if not units_valid:
            blockers.append("LOAD_FORCE_AND_MOMENT_UNIT_MAPPING_REQUIRED")
        if load_unit_scales is not None and units_valid:
            source_force_scale = source.get("force_scale_to_n")
            source_moment_scale = source.get("moment_scale_to_nm")
            if source_force_scale is not None and not isclose(float(force_scale), float(source_force_scale), rel_tol=1e-12, abs_tol=0.0):
                blockers.append("EXTERNAL_FORCE_UNIT_MAPPING_CONFLICTS_WITH_IFC_ASSIGNMENT")
            if source_moment_scale is not None and not isclose(float(moment_scale), float(source_moment_scale), rel_tol=1e-12, abs_tol=0.0):
                blockers.append("EXTERNAL_MOMENT_UNIT_MAPPING_CONFLICTS_WITH_IFC_ASSIGNMENT")
        analysis_models = [
            item for item in entities if item.get("ifc_type") == "IfcStructuralAnalysisModel"
        ]
        if any(item.get("has_shared_placement") for item in analysis_models):
            blockers.append("ANALYSIS_MODEL_SHARED_PLACEMENT_UNSUPPORTED_FOR_GLOBAL_LOADS")
        group_by_id = {
            item["source_id"]: item for item in entities
            if item.get("ifc_type") in {"IfcStructuralLoadGroup", "IfcStructuralLoadCase"}
        }
        activity_links: dict[str, list[dict[str, Any]]] = {}
        for link in inventory.get("activity_relationships", []):
            activity_links.setdefault(link.get("related_activity"), []).append(link)
        action_groups: dict[str, list[str]] = {}
        for assignment in inventory.get("load_group_assignments", []):
            for action_id in assignment.get("actions", []):
                action_groups.setdefault(action_id, []).append(assignment.get("load_group"))
        category_by_source = {
            "DEAD_LOAD_G": "DEAD",
            "LIVE_LOAD_Q": "LIVE",
            "WIND_W": "WIND",
            "EARTHQUAKE_E": "SEISMIC",
        }
        for action in actions:
            action_id = action.get("source_action")
            if action.get("action_type") != "IfcStructuralPointAction":
                blockers.append(f"UNSUPPORTED_STRUCTURAL_ACTION_TYPE:{action_id}")
                continue
            links = activity_links.get(action_id, [])
            if len(links) != 1:
                blockers.append(f"POINT_ACTION_REQUIRES_ONE_STRUCTURAL_TARGET:{action_id}")
                continue
            target_id = links[0].get("relating_element")
            if target_id not in connections:
                blockers.append(f"POINT_ACTION_TARGET_NOT_POINT_CONNECTION:{action_id}")
                continue
            if f"IFC-NODE:{target_id}" not in node_coordinates:
                blockers.append(f"POINT_ACTION_TARGET_NOT_NORMALIZED_NODE:{action_id}")
                continue
            if action.get("global_or_local") != "GLOBAL_COORDS":
                blockers.append(f"POINT_ACTION_REQUIRES_GLOBAL_COORDINATES:{action_id}")
                continue
            if action.get("destabilizing_load") is not False:
                blockers.append(f"POINT_ACTION_DESTABILIZING_STATUS_NOT_EXPLICITLY_FALSE:{action_id}")
                continue
            if action.get("applied_load_type") != "IfcStructuralLoadSingleForce":
                blockers.append(f"UNSUPPORTED_APPLIED_LOAD_TYPE:{action_id}")
                continue
            components = action.get("components", {})
            raw_values = [components.get(name) for name in (
                "ForceX", "ForceY", "ForceZ", "MomentX", "MomentY", "MomentZ"
            )]
            if any(
                not isinstance(value, (int, float)) or isinstance(value, bool) or not isfinite(float(value))
                for value in raw_values
            ):
                blockers.append(f"POINT_ACTION_COMPONENTS_MISSING_OR_INVALID:{action_id}")
                continue
            groups = sorted(set(action_groups.get(action_id, [])))
            if len(groups) != 1 or groups[0] not in group_by_id:
                blockers.append(f"POINT_ACTION_REQUIRES_ONE_LOAD_GROUP:{action_id}")
                continue
            group_id = groups[0]
            group = group_by_id[group_id]
            # A load group is not itself a load case. This converter only
            # emits IR LoadCase objects for explicit IFC4 IfcStructuralLoadCase
            # instances; nested load groups and combinations need their own
            # hierarchy/factor mapping and must not be flattened here.
            if (
                group.get("ifc_type") != "IfcStructuralLoadCase"
                or str(group.get("predefinedType", "")).strip(".").upper() != "LOAD_CASE"
            ):
                blockers.append(f"POINT_ACTION_REQUIRES_EXPLICIT_IFC_LOAD_CASE:{action_id}:{group_id}")
                continue
            action_source = group.get("actionSource")
            if not action_source:
                blockers.append(f"LOAD_GROUP_ACTION_SOURCE_MISSING:{group_id}")
                continue
            self_weight = group.get("selfWeightCoefficients")
            if self_weight is not None and (
                not isinstance(self_weight, (list, tuple)) or len(self_weight) != 3
                or any(
                    not isinstance(value, (int, float)) or isinstance(value, bool)
                    or not isfinite(float(value)) or float(value) != 0.0
                    for value in self_weight
                )
            ):
                blockers.append(f"LOAD_CASE_SELF_WEIGHT_COEFFICIENTS_UNSUPPORTED:{group_id}")
                continue
            action_type = group.get("actionType")
            if not action_type:
                blockers.append(f"LOAD_GROUP_ACTION_TYPE_MISSING:{group_id}")
                continue
            coefficient = group.get("coefficient")
            if (not isinstance(coefficient, (int, float)) or isinstance(coefficient, bool)
                or not isfinite(float(coefficient)) or coefficient <= 0):
                blockers.append(f"LOAD_GROUP_COEFFICIENT_MISSING_OR_INVALID:{group_id}")
                continue
            load_case_id = f"IFC-LOADCASE:{group_id}"
            if load_case_id not in ir_load_cases:
                ir_load_cases[load_case_id] = LoadCase(
                    id=load_case_id,
                    name=group.get("name") or group_id,
                    category=category_by_source.get(action_source, "OTHER"),
                    provenance=Provenance(
                        state="SOURCE_EXPLICIT",
                        source_entities=[group_id],
                        note=(
                            f"ActionSource={action_source}; ActionType={action_type}; "
                            f"Coefficient={coefficient}."
                        ),
                    ),
                )
            if units_valid:
                load_provenance = Provenance(
                    state="EXTERNALLY_MAPPED" if scale_is_external else "SOURCE_EXPLICIT",
                    source_entities=[
                        action_id, action.get("applied_load_id"), group_id, links[0].get("source_id"),
                        *([source["unit_assignment_id"]] if source.get("unit_assignment_id") else []),
                    ],
                    rule_id=mapping_id if scale_is_external else None,
                    note=(
                        ("Load components normalized using explicit external unit mapping "
                         f"{mapping_id}: force scale {force_scale} ({force_unit_label}) to N; "
                         f"moment scale {moment_scale} ({moment_unit_label}) to N.m; "
                         f"load-case coefficient {coefficient} applied.")
                        if scale_is_external else
                        ("Load component scales extracted from IFC unit assignment "
                         f"{mapping_id}: force scale {force_scale} to N; "
                         f"moment scale {moment_scale} to N.m; "
                         f"load-case coefficient {coefficient} applied.")
                    ),
                )
                ir_nodal_loads.append(NodalLoad(
                    id=f"IFC-NODAL-LOAD:{action_id}",
                    load_case_id=load_case_id,
                    node_id=f"IFC-NODE:{target_id}",
                    force_n=[float(value) * float(force_scale) * float(coefficient) for value in raw_values[:3]],
                    moment_nm=[float(value) * float(moment_scale) * float(coefficient) for value in raw_values[3:]],
                    provenance=load_provenance,
                ))

    if blockers:
        raise IFCToIRBlocked(sorted(set(blockers)))

    section_models: dict[str, Section] = {}
    material_models: dict[str, Material] = {}
    ir_members: list[Member] = []
    for guid in sorted(members):
        section_data = dict(section_by_member[guid])
        material_data = dict(material_by_member[guid])
        # These are externally supplied mappings, not values extracted from IFC.
        # Preserve their source references while recording the mapping operation.
        for mapped_data in (section_data, material_data):
            prior = mapped_data.get("provenance", {})
            prior_sources = prior.get("source_entities", []) if isinstance(prior, dict) else []
            mapped_data["provenance"] = {
                "state": "EXTERNALLY_MAPPED",
                "source_entities": sorted(set(prior_sources)),
                "rule_id": "TESSERA-IFC-MAPPING-001",
                "note": "Engineering properties supplied through explicit external mapping; not inferred from IFC.",
            }
        section = Section.model_validate(section_data)
        material = Material.model_validate(material_data)
        for target, item, label in (
            (section_models, section, "section"),
            (material_models, material, "material"),
        ):
            existing = target.get(item.id)
            if existing is not None and existing.model_dump() != item.model_dump():
                raise IFCToIRBlocked([f"CONFLICTING_SHARED_{label.upper()}_DEFINITION:{item.id}"])
            target[item.id] = item
        start_node, end_node = member_nodes[guid]
        ir_members.append(Member(
            id=f"IFC-MEMBER:{guid}",
            ifc_guid=guid,
            member_type=member_type_by_guid[guid],
            start_node=start_node,
            end_node=end_node,
            section_id=section.id,
            material_id=material.id,
            provenance=Provenance(
                state="EXTERNALLY_MAPPED",
                source_entities=[guid],
                rule_id="TESSERA-IFC-MAPPING-001",
                note="Member classification supplied through member_type_by_guid; not inferred from IFC.",
            ),
        ))

    ir_nodes = [
        Node(
            id=node_id,
            ifc_guid=node_id.removeprefix("IFC-NODE:"),
            coordinates=coordinates,
            provenance=Provenance(
                state="SOURCE_EXPLICIT",
                source_entities=[node_id.removeprefix("IFC-NODE:")],
            ),
        )
        for node_id, coordinates in sorted(node_coordinates.items())
    ]

    return StructuralIR(
        project=Project.model_validate(project),
        source=Source.model_validate({
            "format": "IFC",
            "schema": source["ifc_schema"],
            "file_sha256": source["file_sha256"],
            "source_revision": source_revision,
        }),
        nodes=ir_nodes,
        members=ir_members,
        sections=list(section_models.values()),
        materials=list(material_models.values()),
        supports=ir_supports,
        load_cases=list(ir_load_cases.values()),
        nodal_loads=ir_nodal_loads,
        assurance=Assurance(
            interpretation_status="PROPOSED",
            validation_status="NOT_VALIDATED",
            engineering_approval="NOT_APPROVED",
        ),
    )
