"""Fail-closed IFC structural inventory reader.

Inventories explicit structural entities, analysis-model group membership,
member/connection links, and narrowly supported explicit Axis representations.
No architectural element is silently promoted to a structural member.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

STRUCTURAL_TYPES = (
    "IfcStructuralAnalysisModel",
    "IfcStructuralCurveMember",
    "IfcStructuralSurfaceMember",
    "IfcStructuralPointConnection",
    "IfcStructuralCurveConnection",
    "IfcStructuralSurfaceConnection",
    "IfcStructuralActivity",
    "IfcStructuralAction",
    "IfcStructuralLoadGroup",
    "IfcBoundaryCondition",
)
RELATION_TYPES = (
    "IfcRelConnectsStructuralMember",
    "IfcRelConnectsWithRealizingElements",
    "IfcRelAssignsToGroup",
)


def _entity_id(entity: Any) -> str:
    """Return a stable source identifier; never synthesize an IFC GUID."""
    guid = getattr(entity, "GlobalId", None)
    if guid:
        return str(guid)
    step_id = getattr(entity, "id", None)
    if callable(step_id):
        return f"STEP:{step_id()}"
    raise ValueError("IFC entity has neither GlobalId nor STEP id")


def _entity_summary(entity: Any) -> dict[str, Any]:
    summary: dict[str, Any] = {
        "source_id": _entity_id(entity),
        "ifc_type": entity.is_a(),
    }
    for attr in ("Name", "ObjectType", "PredefinedType", "Tag"):
        value = getattr(entity, attr, None)
        if value is not None:
            summary[attr[0].lower() + attr[1:]] = str(value)
    placement = getattr(entity, "ObjectPlacement", None)
    if placement is not None:
        summary["has_object_placement"] = True
    representation = getattr(entity, "Representation", None)
    if representation is not None:
        reps = getattr(representation, "Representations", ()) or ()
        summary["representation_identifiers"] = sorted({
            str(getattr(rep, "RepresentationIdentifier", None) or "UNSPECIFIED")
            for rep in reps
        })
    return summary


def _point_coordinates(point: Any) -> tuple[float, float, float]:
    coords = tuple(float(value) for value in point.Coordinates)
    if len(coords) == 2:
        coords = (coords[0], coords[1], 0.0)
    if len(coords) != 3:
        raise ValueError("Only 2D/3D Cartesian points are supported in Axis polylines")
    return coords


def _member_axis(member: Any, length_scale: float, placement_util: Any) -> dict[str, Any] | None:
    """Extract only a single explicit IfcPolyline in an Axis representation."""
    product_rep = getattr(member, "Representation", None)
    reps = getattr(product_rep, "Representations", ()) if product_rep is not None else ()
    axis_reps = [
        rep for rep in (reps or ())
        if getattr(rep, "RepresentationIdentifier", None) == "Axis"
    ]
    if len(axis_reps) != 1:
        return None
    items = tuple(getattr(axis_reps[0], "Items", ()) or ())
    if len(items) != 1 or items[0].is_a() != "IfcPolyline":
        return None
    points = tuple(getattr(items[0], "Points", ()) or ())
    if len(points) < 2:
        return None

    local_points = [_point_coordinates(point) for point in points]
    object_placement = getattr(member, "ObjectPlacement", None)
    if object_placement is None:
        transform = None
    else:
        transform = placement_util.get_local_placement(object_placement)

    # IfcOpenShell's placement utility returns a 4x4 transform in project units.
    world_points: list[list[float]] = []
    for x, y, z in local_points:
        if transform is None:
            wx, wy, wz = x, y, z
        else:
            result = transform @ (x, y, z, 1.0)
            wx, wy, wz = float(result[0]), float(result[1]), float(result[2])
        world_points.append([
            wx * length_scale,
            wy * length_scale,
            wz * length_scale,
        ])
    return {
        "source_member": _entity_id(member),
        "representation_identifier": "Axis",
        "curve_type": "IfcPolyline",
        "points_m": world_points,
        "start_m": world_points[0],
        "end_m": world_points[-1],
        "length_unit": "m",
        "point_count": len(world_points),
    }


def inventory_model(model: Any, source_bytes: bytes) -> dict[str, Any]:
    """Create a deterministic source inventory from an opened IfcOpenShell model."""
    schema = getattr(model, "schema", None)
    if not schema:
        raise ValueError("IFC parser did not expose a schema identifier")

    entities: list[dict[str, Any]] = []
    for ifc_type in STRUCTURAL_TYPES:
        try:
            found = model.by_type(ifc_type)
        except (RuntimeError, TypeError):
            found = []
        entities.extend(_entity_summary(entity) for entity in found)
    entities.sort(key=lambda item: (item["ifc_type"], item["source_id"]))

    relationships: list[dict[str, Any]] = []
    group_assignments: list[dict[str, Any]] = []
    for ifc_type in RELATION_TYPES:
        try:
            found = model.by_type(ifc_type)
        except (RuntimeError, TypeError):
            found = []
        for rel in found:
            relationship_type = rel.is_a()
            if relationship_type == "IfcRelConnectsStructuralMember":
                relating = getattr(rel, "RelatingStructuralMember", None)
                related = getattr(rel, "RelatedStructuralConnection", None)
                relationships.append({
                    "source_id": _entity_id(rel),
                    "ifc_type": relationship_type,
                    "relating_member": _entity_id(relating) if relating is not None else None,
                    "related_connection": _entity_id(related) if related is not None else None,
                })
            elif relationship_type == "IfcRelConnectsWithRealizingElements":
                relating = getattr(rel, "RelatingElement", None)
                related = getattr(rel, "RelatedElement", None)
                relationships.append({
                    "source_id": _entity_id(rel),
                    "ifc_type": relationship_type,
                    "relating_element": _entity_id(relating) if relating is not None else None,
                    "related_element": _entity_id(related) if related is not None else None,
                })
            elif relationship_type == "IfcRelAssignsToGroup":
                group = getattr(rel, "RelatingGroup", None)
                related_objects = getattr(rel, "RelatedObjects", ()) or ()
                assignment = {
                    "source_id": _entity_id(rel),
                    "ifc_type": relationship_type,
                    "relating_group": _entity_id(group) if group is not None else None,
                    "related_objects": sorted(_entity_id(obj) for obj in related_objects),
                }
                group_assignments.append(assignment)
    relationships.sort(key=lambda item: (item["ifc_type"], item["source_id"]))
    group_assignments.sort(key=lambda item: item["source_id"])

    analysis_models = [item for item in entities if item["ifc_type"] == "IfcStructuralAnalysisModel"]
    curve_members = [item for item in entities if item["ifc_type"] == "IfcStructuralCurveMember"]
    surface_members = [item for item in entities if item["ifc_type"] == "IfcStructuralSurfaceMember"]
    connections = [
        item for item in entities
        if item["ifc_type"] in {
            "IfcStructuralPointConnection",
            "IfcStructuralCurveConnection",
            "IfcStructuralSurfaceConnection",
        }
    ]

    issues: list[str] = []
    if not analysis_models:
        issues.append("NO_EXPLICIT_STRUCTURAL_ANALYSIS_MODEL")
    if not curve_members and not surface_members:
        issues.append("NO_EXPLICIT_STRUCTURAL_MEMBERS")
    if not relationships:
        issues.append("NO_EXPLICIT_STRUCTURAL_MEMBER_CONNECTION_RELATIONSHIPS")
    analysis_ids = {item["source_id"] for item in analysis_models}
    grouped_objects = {
        obj_id
        for assignment in group_assignments
        if assignment["relating_group"] in analysis_ids
        for obj_id in assignment["related_objects"]
    }
    ungrouped = sorted(
        item["source_id"] for item in curve_members + surface_members + connections
        if item["source_id"] not in grouped_objects
    )
    if ungrouped:
        issues.append("STRUCTURAL_ITEMS_NOT_ASSIGNED_TO_ANALYSIS_MODEL")

    # Geometry is optional for inventory completeness, but missing/unsupported
    # explicit member axes are reported as normalization blockers.
    member_axes: list[dict[str, Any]] = []
    connection_positions: list[dict[str, Any]] = []
    axis_issues: list[str] = []
    try:
        import ifcopenshell.util.placement as placement_util
        import ifcopenshell.util.unit as unit_util
        length_scale = float(unit_util.calculate_unit_scale(model))
        if not (length_scale > 0):
            raise ValueError("IFC project length unit scale is not positive")
        for member in model.by_type("IfcStructuralCurveMember"):
            axis = _member_axis(member, length_scale, placement_util)
            if axis is None:
                axis_issues.append(f"MEMBER_AXIS_NOT_EXTRACTED:{_entity_id(member)}")
            else:
                member_axes.append(axis)
        for connection in model.by_type("IfcStructuralPointConnection"):
            placement = getattr(connection, "ObjectPlacement", None)
            if placement is None:
                axis_issues.append(f"POINT_CONNECTION_POSITION_NOT_EXTRACTED:{_entity_id(connection)}")
                continue
            transform = placement_util.get_local_placement(placement)
            position = transform @ (0.0, 0.0, 0.0, 1.0)
            connection_positions.append({
                "source_connection": _entity_id(connection),
                "coordinates_m": [
                    float(position[0]) * length_scale,
                    float(position[1]) * length_scale,
                    float(position[2]) * length_scale,
                ],
            })
    except (ImportError, AttributeError, RuntimeError, TypeError, ValueError) as exc:
        length_scale = None
        axis_issues.append(f"AXIS_EXTRACTION_UNAVAILABLE:{type(exc).__name__}")

    member_axes.sort(key=lambda item: item["source_member"])
    connection_positions.sort(key=lambda item: item["source_connection"])
    inventory_incomplete = bool(issues)
    normalization_issues = [
        "GEOMETRY_NOT_FULLY_NORMALIZED",
        "SECTION_AND_MATERIAL_ASSIGNMENTS_NOT_NORMALIZED",
        "SUPPORTS_AND_LOADS_NOT_NORMALIZED",
        "ENGINEERING_APPROVAL_NOT_ESTABLISHED",
        *axis_issues,
    ]
    return {
        "inventory_schema": "TESSERA-IFC-INVENTORY-001",
        "source": {
            "format": "IFC",
            "ifc_schema": str(schema),
            "file_sha256": hashlib.sha256(source_bytes).hexdigest(),
            "byte_length": len(source_bytes),
            "length_scale_to_m": length_scale,
        },
        "structural_entities": entities,
        "structural_relationships": relationships,
        "analysis_model_assignments": group_assignments,
        "member_axes": member_axes,
        "connection_positions": connection_positions,
        "counts": {
            "analysis_models": len(analysis_models),
            "curve_members": len(curve_members),
            "surface_members": len(surface_members),
            "connections": len(connections),
            "relationships": len(relationships),
            "analysis_model_assignments": len(group_assignments),
            "member_axes": len(member_axes),
        },
        "status": "INCOMPLETE" if inventory_incomplete else "INVENTORIED_NOT_NORMALIZED",
        "issues": issues + normalization_issues,
    }


def read_ifc(path: str | Path) -> dict[str, Any]:
    """Read an IFC file using the optional IfcOpenShell dependency."""
    source_path = Path(path)
    source_bytes = source_path.read_bytes()
    try:
        import ifcopenshell
    except ImportError as exc:
        raise RuntimeError(
            "IFC ingestion requires the optional dependency; install tessera-engineering[ifc]"
        ) from exc
    model = ifcopenshell.open(str(source_path))
    return inventory_model(model, source_bytes)
