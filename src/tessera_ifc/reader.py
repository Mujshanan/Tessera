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
    "IfcStructuralPointAction",
    "IfcStructuralLoadSingleForce",
    "IfcStructuralLoadGroup",
    "IfcStructuralLoadCase",
    "IfcBoundaryCondition",
)
RELATION_TYPES = (
    "IfcRelConnectsStructuralMember",
    "IfcRelConnectsWithRealizingElements",
    "IfcRelConnectsStructuralActivity",
    "IfcRelAssignsToGroup",
    "IfcRelAssignsToGroupByFactor",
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


def _enum_text(value: Any) -> str:
    """Normalize wrapped IFC enumeration values to their EXPRESS token."""
    return str(value).split(".")[-1].strip(".").upper()


def _entity_summary(entity: Any) -> dict[str, Any]:
    summary: dict[str, Any] = {
        "source_id": _entity_id(entity),
        "ifc_type": entity.is_a(),
    }
    for attr in ("Name", "ObjectType", "PredefinedType", "Tag", "ActionSource", "ActionType", "Coefficient", "SelfWeightCoefficients"):
        value = getattr(entity, attr, None)
        if value is None:
            continue
        if attr == "SelfWeightCoefficients":
            summary["selfWeightCoefficients"] = [
                _finite_number(component) for component in (value or ())
            ]
        elif attr == "Coefficient":
            # IfcRatioMeasure is an IFC simple type; retain its numeric value
            # rather than stringifying it, because the converter applies it to
            # load components and validates it as a finite positive scalar.
            if callable(getattr(value, "is_a", None)) and hasattr(value, "wrappedValue"):
                value = value.wrappedValue
            summary["coefficient"] = _finite_number(value)
        else:
            summary[attr[0].lower() + attr[1:]] = (
                _enum_text(value) if attr in {"PredefinedType", "ActionSource", "ActionType"}
                else str(value)
            )
    placement = getattr(entity, "ObjectPlacement", None)
    if placement is not None:
        summary["has_object_placement"] = True
    representation = getattr(entity, "Representation", None)
    shared_placement = getattr(entity, "SharedPlacement", None)
    if shared_placement is not None:
        summary["has_shared_placement"] = True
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



_BOUNDARY_DOF_ATTRIBUTES = (
    "TranslationalStiffnessX", "TranslationalStiffnessY", "TranslationalStiffnessZ",
    "RotationalStiffnessX", "RotationalStiffnessY", "RotationalStiffnessZ",
)
_LOAD_COMPONENT_ATTRIBUTES = ("ForceX", "ForceY", "ForceZ", "MomentX", "MomentY", "MomentZ")


def _finite_number(value: Any) -> float | None:
    if callable(getattr(value, "is_a", None)) and hasattr(value, "wrappedValue"):
        value = value.wrappedValue
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return number


def _support_condition(connection: Any) -> dict[str, Any] | None:
    condition = getattr(connection, "AppliedCondition", None)
    if condition is None:
        return None
    condition_type = condition.is_a()
    values: dict[str, Any] = {}
    for attribute in _BOUNDARY_DOF_ATTRIBUTES:
        raw = getattr(condition, attribute, None)
        if raw is not None and callable(getattr(raw, "is_a", None)):
            wrapped_type = raw.is_a()
            if wrapped_type in {"IfcBoolean", "IfcLinearStiffnessMeasure", "IfcRotationalStiffnessMeasure"}:
                raw = getattr(raw, "wrappedValue", raw)
        if isinstance(raw, bool):
            values[attribute] = {"kind": "BOOLEAN", "value": raw}
        elif raw is None:
            values[attribute] = {"kind": "UNKNOWN", "value": None}
        else:
            number = _finite_number(raw)
            values[attribute] = (
                {"kind": "NUMERIC", "value": number}
                if number is not None else {"kind": "UNSUPPORTED", "value": str(raw)}
            )
    condition_coordinate_system = getattr(connection, "ConditionCoordinateSystem", None)
    return {
        "source_connection": _entity_id(connection),
        "source_condition": _entity_id(condition),
        "source_condition_coordinate_system": (
            _entity_id(condition_coordinate_system)
            if condition_coordinate_system is not None else None
        ),
        # IFC4 defaults support axes to the analysis-model global axes when
        # ConditionCoordinateSystem is omitted. ObjectPlacement establishes
        # the reference/global frame; it is not itself the support DOF frame.
        "connection_axes_global": condition_coordinate_system is None,
        "condition_type": condition_type,
        "dofs": values,
    }


def _support_axes_are_global(connection: Any) -> bool:
    """Only accept the IFC4 default global support frame in this converter slice."""
    return getattr(connection, "ConditionCoordinateSystem", None) is None


def _structural_action(action: Any) -> dict[str, Any]:
    applied = getattr(action, "AppliedLoad", None)
    load_type = applied.is_a() if applied is not None else None
    components = {}
    destabilizing = getattr(action, "DestabilizingLoad", None)
    if callable(getattr(destabilizing, "is_a", None)) and hasattr(destabilizing, "wrappedValue"):
        destabilizing = destabilizing.wrappedValue
    if load_type == "IfcStructuralLoadSingleForce":
        for attribute in _LOAD_COMPONENT_ATTRIBUTES:
            raw = getattr(applied, attribute, None)
            number = _finite_number(raw)
            components[attribute] = number
    return {
        "source_action": _entity_id(action),
        "action_type": action.is_a(),
        "name": str(getattr(action, "Name", None) or _entity_id(action)),
        "global_or_local": _enum_text(getattr(action, "GlobalOrLocal", None)) if getattr(action, "GlobalOrLocal", None) is not None else "",
        "destabilizing_load": destabilizing,
        "applied_load_id": _entity_id(applied) if applied is not None else None,
        "applied_load_type": load_type,
        "components": components,
    }



_SI_PREFIX_SCALE = {
    None: 1.0, "ATTO": 1e-18, "FEMTO": 1e-15, "PICO": 1e-12,
    "NANO": 1e-9, "MICRO": 1e-6, "MILLI": 1e-3, "CENTI": 1e-2,
    "DECI": 1e-1, "DECA": 1e1, "HECTO": 1e2, "KILO": 1e3,
    "MEGA": 1e6, "GIGA": 1e9, "TERA": 1e12, "PETA": 1e15, "EXA": 1e18,
}


def _declared_si_unit_scale(unit: Any) -> float | None:
    """Convert only explicitly declared Newton/metre SI units and their products."""
    if unit is None:
        return None
    kind = unit.is_a()
    if kind == "IfcSIUnit":
        unit_type = str(getattr(unit, "UnitType", "") or "").split(".")[-1].strip(".").upper()
        name = str(getattr(unit, "Name", "") or "").strip(".").upper()
        prefix = getattr(unit, "Prefix", None)
        prefix = str(prefix).strip(".").upper() if prefix is not None else None
        if unit_type == "FORCEUNIT" and name == "NEWTON":
            return _SI_PREFIX_SCALE.get(prefix)
        if unit_type == "LENGTHUNIT" and name == "METRE":
            return _SI_PREFIX_SCALE.get(prefix)
        return None
    if kind == "IfcDerivedUnit":
        scale = 1.0
        for element in getattr(unit, "Elements", ()) or ():
            # IFC4 IfcDerivedUnitElement names this attribute `Unit`.
            # Keep the legacy spelling as a defensive fallback for test doubles.
            component = getattr(element, "Unit", None)
            if component is None:
                component = getattr(element, "UnitComponent", None)
            component_scale = _declared_si_unit_scale(component)
            exponent = getattr(element, "Exponent", None)
            if component_scale is None or not isinstance(exponent, int):
                return None
            scale *= component_scale ** exponent
        return scale
    return None


def inventory_model(model: Any, source_bytes: bytes) -> dict[str, Any]:
    """Create a deterministic source inventory from an opened IfcOpenShell model."""
    schema = getattr(model, "schema", None)
    if not schema:
        raise ValueError("IFC parser did not expose a schema identifier")

    entities: list[dict[str, Any]] = []
    seen_entity_ids: set[str] = set()
    for ifc_type in STRUCTURAL_TYPES:
        try:
            found = model.by_type(ifc_type)
        except (RuntimeError, TypeError):
            found = []
        for entity in found:
            summary = _entity_summary(entity)
            if summary["source_id"] not in seen_entity_ids:
                entities.append(summary)
                seen_entity_ids.add(summary["source_id"])
    entities.sort(key=lambda item: (item["ifc_type"], item["source_id"]))

    relationships: list[dict[str, Any]] = []
    group_assignments: list[dict[str, Any]] = []
    factor_group_assignments: list[dict[str, Any]] = []
    activity_relationships: list[dict[str, Any]] = []
    seen_relationship_ids: set[str] = set()
    for ifc_type in RELATION_TYPES:
        try:
            found = model.by_type(ifc_type)
        except (RuntimeError, TypeError):
            found = []
        for rel in found:
            relationship_id = _entity_id(rel)
            if relationship_id in seen_relationship_ids:
                continue
            seen_relationship_ids.add(relationship_id)
            relationship_type = rel.is_a()
            if relationship_type in {"IfcRelConnectsStructuralMember", "IfcRelConnectsWithEccentricity"}:
                relating = getattr(rel, "RelatingStructuralMember", None)
                related = getattr(rel, "RelatedStructuralConnection", None)
                applied_condition = getattr(rel, "AppliedCondition", None)
                additional_conditions = getattr(rel, "AdditionalConditions", None)
                condition_coordinate_system = getattr(rel, "ConditionCoordinateSystem", None)
                relationships.append({
                    "source_id": _entity_id(rel),
                    "ifc_type": relationship_type,
                    "relating_member": _entity_id(relating) if relating is not None else None,
                    "related_connection": _entity_id(related) if related is not None else None,
                    "has_eccentricity": relationship_type == "IfcRelConnectsWithEccentricity",
                    "applied_condition": _entity_id(applied_condition) if applied_condition is not None else None,
                    "has_additional_conditions": additional_conditions is not None,
                    "has_condition_coordinate_system": condition_coordinate_system is not None,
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
            elif relationship_type == "IfcRelConnectsStructuralActivity":
                relating = getattr(rel, "RelatingElement", None)
                activity = getattr(rel, "RelatedStructuralActivity", None)
                activity_relationships.append({
                    "source_id": _entity_id(rel),
                    "ifc_type": relationship_type,
                    "relating_element": _entity_id(relating) if relating is not None else None,
                    "related_activity": _entity_id(activity) if activity is not None else None,
                })
            elif relationship_type in {"IfcRelAssignsToGroup", "IfcRelAssignsToGroupByFactor"}:
                group = getattr(rel, "RelatingGroup", None)
                related_objects = getattr(rel, "RelatedObjects", ()) or ()
                assignment = {
                    "source_id": _entity_id(rel),
                    "ifc_type": relationship_type,
                    "relating_group": _entity_id(group) if group is not None else None,
                    "related_objects": sorted(_entity_id(obj) for obj in related_objects),
                }
                if relationship_type == "IfcRelAssignsToGroupByFactor":
                    factor = getattr(rel, "Factor", None)
                    if callable(getattr(factor, "is_a", None)) and hasattr(factor, "wrappedValue"):
                        factor = factor.wrappedValue
                    assignment["factor"] = _finite_number(factor)
                    factor_group_assignments.append(assignment)
                else:
                    group_assignments.append(assignment)
    relationships.sort(key=lambda item: (item["ifc_type"], item["source_id"]))
    group_assignments.sort(key=lambda item: item["source_id"])
    factor_group_assignments.sort(key=lambda item: item["source_id"])
    activity_relationships.sort(key=lambda item: item["source_id"])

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
    analysis_model_assignments = [
        item for item in group_assignments if item["relating_group"] in analysis_ids
    ]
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
        force_scale_to_n = None
        moment_scale_to_nm = None
        unit_assignment_id = None
        projects = model.by_type("IfcProject")
        if len(projects) == 1 and getattr(projects[0], "UnitsInContext", None) is not None:
            unit_assignment = projects[0].UnitsInContext
            unit_assignment_id = _entity_id(unit_assignment)
            declared_units = tuple(getattr(unit_assignment, "Units", ()) or ())
            declared_by_type: dict[str, list[Any]] = {}
            for unit in declared_units:
                unit_type = str(getattr(unit, "UnitType", "") or "").split(".")[-1].strip(".").upper()
                if unit_type:
                    declared_by_type.setdefault(unit_type, []).append(unit)
            force_units = declared_by_type.get("FORCEUNIT", [])
            torque_units = declared_by_type.get("TORQUEUNIT", [])
            if len(force_units) == 1:
                force_scale_to_n = _declared_si_unit_scale(force_units[0])
            if len(torque_units) == 1:
                moment_scale_to_nm = _declared_si_unit_scale(torque_units[0])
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


    # Preserve support boundary conditions and point-action loads as explicit
    # source records. Conversion performs stricter unit/frame/type checks.
    support_conditions: list[dict[str, Any]] = []
    support_issues: list[str] = []
    try:
        for connection in model.by_type("IfcStructuralPointConnection"):
            condition = _support_condition(connection)
            if condition is not None:
                condition["connection_axes_global"] = _support_axes_are_global(connection)
                support_conditions.append(condition)
    except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
        support_issues.append(f"SUPPORT_EXTRACTION_UNAVAILABLE:{type(exc).__name__}")

    structural_actions: list[dict[str, Any]] = []
    load_groups = [
        item for item in entities
        if item["ifc_type"] in {"IfcStructuralLoadGroup", "IfcStructuralLoadCase"}
    ]
    load_issues: list[str] = []
    try:
        for action in model.by_type("IfcStructuralPointAction"):
            structural_actions.append(_structural_action(action))
    except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
        load_issues.append(f"LOAD_EXTRACTION_UNAVAILABLE:{type(exc).__name__}")
    load_group_ids = {item["source_id"] for item in load_groups}
    load_group_assignments = [
        {
            "source_id": item["source_id"],
            "load_group": item["relating_group"],
            "actions": sorted(
                action_id for action_id in item["related_objects"]
                if any(action["source_action"] == action_id for action in structural_actions)
            ),
            "other_related_objects": sorted(
                object_id for object_id in item["related_objects"]
                if not any(action["source_action"] == object_id for action in structural_actions)
            ),
        }
        for item in group_assignments
        if item["relating_group"] in load_group_ids
    ]
    structural_actions.sort(key=lambda item: item["source_action"])
    support_conditions.sort(key=lambda item: item["source_connection"])
    load_group_assignments.sort(key=lambda item: item["source_id"])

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
            "unit_assignment_id": unit_assignment_id,
            "force_scale_to_n": force_scale_to_n,
            "moment_scale_to_nm": moment_scale_to_nm,
        },
        "structural_entities": entities,
        "structural_relationships": relationships,
        "analysis_model_assignments": analysis_model_assignments,
        "member_axes": member_axes,
        "connection_positions": connection_positions,
        "support_conditions": support_conditions,
        "structural_actions": structural_actions,
        "activity_relationships": activity_relationships,
        "load_group_assignments": load_group_assignments,
        "factor_group_assignments": factor_group_assignments,
        "support_issues": sorted(support_issues),
        "load_issues": sorted(load_issues),
        "counts": {
            "analysis_models": len(analysis_models),
            "curve_members": len(curve_members),
            "surface_members": len(surface_members),
            "connections": len(connections),
            "relationships": len(relationships),
            "analysis_model_assignments": len(analysis_model_assignments),
            "member_axes": len(member_axes),
            "support_conditions": len(support_conditions),
            "structural_point_actions": len(structural_actions),
            "load_groups": len(load_groups),
            "factor_group_assignments": len(factor_group_assignments),
            "activity_relationships": len(activity_relationships),
        },
        "status": "INCOMPLETE" if inventory_incomplete else "INVENTORIED_NOT_NORMALIZED",
        "issues": issues + normalization_issues + sorted(support_issues) + sorted(load_issues),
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
