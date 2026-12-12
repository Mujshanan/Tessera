# M4.4 — IFC Geometry Metadata

## Purpose

Extend the read-only IFC staging adapter with bounded, SI-normalized geometry metadata that supports inspection, comparison, and downstream review. M4.4 does not infer structural meaning or certify geometry.

## Scope

For each staged IFC element, extract:

1. **Global-axis bounds** in metres: minimum and maximum X/Y/Z coordinates, plus axis-aligned extents `dx_m`, `dy_m`, and `dz_m`.
2. **Representation provenance**: source `IfcShapeRepresentation.RepresentationIdentifier` values, retained as source labels rather than interpreted engineering classifications.
3. **Mesh diagnostics**: vertex and triangle counts; degenerate-triangle count; finite-coordinate and index-range validation outcomes.
4. **Explicit states**: each extraction channel distinguishes `EXTRACTED`, `NOT_PRESENT`, `FAILED`, and `WITHHELD_UNKNOWN_UNITS` where applicable.
5. **Traceability**: every metadata record remains attached to the imported representation and therefore to its immutable source snapshot and existing geometry fingerprint.

## Contract rules

- Bounds are computed from the world-coordinate tessellation emitted by IfcOpenShell with `USE_WORLD_COORDS=True` and `CONVERT_BACK_UNITS=False`; these coordinates are already SI metres.
- Do not multiply tessellated coordinates by the project unit scale a second time. The project scale remains applicable to placement translations only.
- Bounds are axis-aligned in the global Cartesian frame. They are not oriented bounding boxes and do not imply member local axes.
- Representation identifiers are source metadata. Values such as `Body`, `Axis`, or `FootPrint` must not be treated as proof of physical/analytical role.
- A zero-extent axis is permitted; negative extents are impossible by construction. Non-finite coordinates, malformed vertex arrays, malformed face arrays, and out-of-range indices fail the mesh extraction channel.
- Degenerate triangles are counted and reported, not silently removed. Their presence does not by itself establish whether a model is acceptable for engineering use.
- If the project length unit cannot be resolved, do not publish SI bounds or SI dimensions. Return `WITHHELD_UNKNOWN_UNITS`.
- A failed optional geometry channel must not discard an otherwise valid staged IFC object. Emit a structured warning and preserve the source snapshot.
- Geometry fingerprint remains a tessellation-derived identifier, not proof of geometric equivalence across kernels or settings.

## Proposed staging fields

- `geometry_bounds_m`: nullable object with `min_x_m`, `min_y_m`, `min_z_m`, `max_x_m`, `max_y_m`, `max_z_m`, `dx_m`, `dy_m`, `dz_m`.
- `geometry_bounds_status`: `EXTRACTED | NO_REPRESENTATION | FAILED | WITHHELD_UNKNOWN_UNITS`.
- `representation_identifiers`: ordered tuple of source representation identifiers.
- `representation_provenance_status`: `EXTRACTED | NOT_PRESENT | FAILED`.
- `mesh_vertex_count`, `mesh_triangle_count`, `mesh_degenerate_triangle_count`: nullable non-negative integers.
- `mesh_validation_status`: `VALID | VALID_WITH_DEGENERATE_TRIANGLES | FAILED | NOT_PRESENT | WITHHELD_UNKNOWN_UNITS`.

Names and exact schema shape may be adjusted during implementation to remain consistent with existing Pydantic contracts, but semantics and state distinctions must be preserved.

## Acceptance tests

1. Bounds are correct for a known translated world-coordinate mesh and are expressed in metres.
2. Unit scaling is not applied twice to tessellated coordinates.
3. Empty/no representation is distinct from tessellation failure.
4. Missing/invalid project units withhold SI bounds.
5. Representation identifiers are preserved without semantic interpretation.
6. Vertex/face counts are correct; degenerate triangles are counted.
7. Non-finite coordinates, malformed arrays, and invalid indices produce explicit failure states and warnings.
8. A geometry-channel failure retains the imported object and source snapshot.
9. Existing M4.1–M4.3 behavior and tests remain unchanged.

## Explicit exclusions

- Structural section or member classification.
- Physical-to-analytical identity matching.
- Section properties, capacity, stiffness, mass, or load inference.
- Structural adequacy, code checks, or design certification.
- Geometry repair, simplification, or healing.
- CRS/georeferencing and coordinate transformation.
- Oriented bounding boxes or inferred local member axes.
- Automatic acceptance of a mesh based on quality metrics.

## Delivery gate

M4.4 is complete only when the schema, adapter, documentation, and adversarial tests are committed together; CI passes with the IFC integration environment; and the PR description states that the metadata is descriptive only and is not an engineering validation.
