# M4.2 — Deterministic IFC structural-column inventory

**Status:** Implementation candidate; pending CI and review.  
**Input:** An immutable, read-only IFC staging batch produced by M4.1/M4.1.1.  
**Output:** A deterministic, reviewable schedule of IFC structural-column candidates.  
**Non-goal:** Structural design checks, capacity assessment, reinforcement inference, physical-to-analytical reconciliation, or canonical-object creation.

## Classification policy

- Classification uses IfcOpenShell's schema-aware `element.is_a("IfcColumn")` predicate.
- IFC subtypes recognized by the schema inheritance relationship are included.
- Beams, members, proxies, and other element types are excluded from the confirmed column schedule.
- Names, Tags, vertical geometry, and PredefinedType are not classification evidence.
- A failed subtype query is UNKNOWN and prevents inventory acceptance.
- Tag is descriptive only and is never treated as a unique identifier.

## Inventory record

Each column row contains:

- `engineering_candidate_id`: deterministic UUID derived from source SHA-256 and IFC GlobalId; it is a staging reference, not a canonical EngineeringObject ID.
- `source_snapshot_id`: exact imported snapshot.
- `ifc_global_id`: persistent IFC identity.
- `step_entity_id`: file-local diagnostic identifier only.
- `ifc_entity_type`, `name`, `tag`, and `predefined_type`.
- `storey_global_id`: populated only when the extracted spatial container is an IfcBuildingStorey.
- `property_extraction_status`.
- `classification_method=IFC_SCHEMA_IS_A`.
- `review_status=UNREVIEWED` until a separate review operation is implemented.

## Determinism and acceptance

Rows are sorted by IFC GlobalId. Candidate IDs remain stable when identical source bytes are re-imported, even though each import creates a distinct ModelSnapshot ID. Each row still points to its exact source snapshot.

The summary accounts for every IfcElement candidate as a column, non-column, unknown classification, or excluded source record. Inventory acceptance requires successful source extraction, zero excluded records, and zero unknown classifications. Acceptance means only that the inventory is complete under this extraction policy; it is not engineering approval.

## Fixture and tests

`tests/fixtures/ifc/building_structural_inventory.ifc` contains two IfcColumn instances, one IfcBeam, and two IfcBuildingStorey instances with containment relationships. Tests verify schema-aware classification, beam exclusion, storey assignment, stable candidate identity across re-imports, and fail-closed behavior for excluded or unknown candidates.

## Explicitly deferred

- IFC GlobalId compressed-format validation policy.
- Geometry, placement, coordinate systems, and unit normalization.
- Type/material relationship extraction.
- Analytical-model extraction and physical-to-analytical matching.
- Human review workflow and canonical EngineeringObject promotion.
- Structural adequacy or code compliance.
