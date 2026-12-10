"""Fail-closed IFC structural inventory reader.

This first ingestion slice inventories explicit IFC structural entities and
relationships. It deliberately does not infer member axes, connectivity,
sections, materials, supports, or loads from architectural objects.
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
            else:
                # This IFC relationship connects elements; it uses generic endpoint names.
                relating = getattr(rel, "RelatingElement", None)
                related = getattr(rel, "RelatedElement", None)
                relationships.append({
                    "source_id": _entity_id(rel),
                    "ifc_type": relationship_type,
                    "relating_element": _entity_id(relating) if relating is not None else None,
                    "related_element": _entity_id(related) if related is not None else None,
                })
    relationships.sort(key=lambda item: item["source_id"])

    analysis_models = [item for item in entities if item["ifc_type"] == "IfcStructuralAnalysisModel"]
    curve_members = [item for item in entities if item["ifc_type"] == "IfcStructuralCurveMember"]
    surface_members = [item for item in entities if item["ifc_type"] == "IfcStructuralSurfaceMember"]

    issues: list[str] = []
    if not analysis_models:
        issues.append("NO_EXPLICIT_STRUCTURAL_ANALYSIS_MODEL")
    if not curve_members and not surface_members:
        issues.append("NO_EXPLICIT_STRUCTURAL_MEMBERS")
    if not relationships:
        issues.append("NO_EXPLICIT_STRUCTURAL_MEMBER_CONNECTION_RELATIONSHIPS")
    issues.extend([
        "GEOMETRY_NOT_NORMALIZED",
        "SECTION_AND_MATERIAL_ASSIGNMENTS_NOT_NORMALIZED",
        "SUPPORTS_AND_LOADS_NOT_NORMALIZED",
        "ENGINEERING_APPROVAL_NOT_ESTABLISHED",
    ])

    return {
        "inventory_schema": "TESSERA-IFC-INVENTORY-001",
        "source": {
            "format": "IFC",
            "ifc_schema": str(schema),
            "file_sha256": hashlib.sha256(source_bytes).hexdigest(),
            "byte_length": len(source_bytes),
        },
        "structural_entities": entities,
        "structural_relationships": relationships,
        "counts": {
            "analysis_models": len(analysis_models),
            "curve_members": len(curve_members),
            "surface_members": len(surface_members),
            "relationships": len(relationships),
        },
        "status": "INCOMPLETE" if inventory_incomplete else "INVENTORIED_NOT_NORMALIZED",
        "issues": issues,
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
