"""Fail-closed conversion from explicit IFC inventory to Structural IR.

This adapter supports straight two-point IfcPolyline Axis representations for
IfcStructuralCurveMember, explicit point-connection placements, and exactly two
IfcRelConnectsStructuralMember endpoints per member. Section/material semantics
and member classifications must be supplied explicitly by an engineer or a
separately verified mapping; they are never inferred here.
"""
from __future__ import annotations

from math import dist, isfinite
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
) -> StructuralIR:
    """Build a proposed IR only when explicit topology and engineering mappings exist.

    The resulting IR is intentionally NOT_VALIDATED and NOT_APPROVED. This
    function performs data conversion and geometric consistency checks only;
    it is not a design check, CAL admission, or engineering approval.
    """
    blockers: list[str] = []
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
        if item.get("ifc_type") == "IfcRelConnectsStructuralMember"
    ]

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
                "source_entities": sorted(set([guid, *prior_sources])),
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
        assurance=Assurance(
            interpretation_status="PROPOSED",
            validation_status="NOT_VALIDATED",
            engineering_approval="NOT_APPROVED",
        ),
    )
