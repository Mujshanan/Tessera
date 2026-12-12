# M4.3 — IFC placement, geometry fingerprints, and SI units

**Status:** Implementation candidate; stacked on M4.2 pending review/merge.
**Input:** Immutable M4.1 IFC staging batch and M4.2 structural-column inventory.
**Output:** Source-unit metadata, SI-normalized object placement matrices, and deterministic mesh fingerprints where supported.
**Non-goal:** Geometry repair, semantic geometry matching, structural adequacy, code checks, or canonical-object promotion.

## Unit contract

- Resolve the project LENGTHUNIT through IfcOpenShell unit utilities.
- Retain the source unit label and the conversion factor to metres.
- Normalize placement translations to metres; rotations remain dimensionless. IfcOpenShell geometry output is already SI metres by default, so geometry conversion-back-units is explicitly disabled and the project scale is not applied a second time.
- If project length units cannot be resolved, do not publish values labelled as SI. Placement matrices and geometry fingerprints are marked WITHHELD_UNKNOWN_UNITS.
- A missing representation is distinct from failed tessellation.

## Placement contract

- Resolve ObjectPlacement through IfcOpenShell's placement utility, which composes the placement hierarchy into the object's resolved placement.
- Store a finite 4x4 matrix with translation in metres.
- Distinguish EXTRACTED, NOT_PRESENT, FAILED, and WITHHELD_UNKNOWN_UNITS.
- No placement is inferred from geometry, name, storey elevation, or Tag.

## Geometry fingerprint contract

- Tessellate with world coordinates enabled so object placement is reflected in the fingerprint.
- Consume IfcOpenShell's default SI-metre coordinates (with convert-back-units explicitly disabled) and round to 1e-9 m for stable serialization.
- Canonicalize vertices and triangle coordinate tuples, then SHA-256 hash canonical JSON.
- Fingerprints are tessellation-derived identifiers, not proof of geometric equivalence. Different tessellation settings or kernel versions may produce different fingerprints for equivalent boundary representations.
- Missing representation yields NO_REPRESENTATION. Tessellation/canonicalization failure yields FAILED and a warning; the staging object is retained.
- Unknown units withhold the fingerprint.

## Failure policy

Unit, placement, and geometry extraction are non-blocking staging warnings. The source object remains available for review, but absent/failed/withheld values are explicit and never silently replaced with assumed SI values. Geometry failures do not mean the IFC object is invalid.

## Operational boundary

IfcOpenShell parsing and geometry generation must run in a resource-constrained worker in deployed environments. Enforce wall-clock, memory, CPU, and output-size limits; do not process untrusted IFC payloads inside the API process.

## Tests

- Unit conversion and source unit label.
- Placement translation conversion to metres.
- Geometry fingerprint generation from a deterministic triangle mesh.
- Empty triangle meshes are rejected as failed tessellations and never fingerprinted.
- Tessellation failure preserves the staged object and emits a warning.
- Missing/invalid project units withhold SI placement and geometry output.
- Existing IFC staging and M4.2 inventory tests remain regression gates.

## Deferred

- Full placement-chain provenance and coordinate-reference-system metadata.
- Project/map conversion and georeferencing.
- Geometry quality/validity checks and solid volume/surface extraction.
- Shape matching, geometry diff, and physical-to-analytical reconciliation.
- Cross-kernel fingerprint stability guarantees.
- Geometry-derived engineering properties or design checks.
