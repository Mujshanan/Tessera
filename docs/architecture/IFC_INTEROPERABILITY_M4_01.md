# M4.1 — Canonical engineering identity and IFC staging import

**Status:** Initial implementation slice  
**Scope:** Read-only IFC STEP import, canonical identity contracts and staging records.  
**Non-goal:** Full BIM authoring, geometry conversion, physical-to-analytical matching, IFC export or Navisworks integration.

## Architectural boundary

Tessera's canonical engineering object is independent of any authoring or coordination application's native object. An IFC GlobalId is retained as a source representation identifier; it is not promoted automatically to a Tessera engineering-object ID.

The import adapter creates:
- An immutable source ModelSnapshot with SHA-256, schema, adapter version, source application and base project revision.
- One Representation per IFC IfcElement with a usable GlobalId.
- An ImportedIfcObject carrying IFC class, name, tag, predefined type, spatial container GlobalId and extracted property sets.
- Warnings for elements that cannot be represented safely.

The adapter does not create EngineeringObject or RepresentationLink records. Reconciliation is a separate operation requiring explicit matching policy and review of ambiguous mappings.

## Staging and revision safety

Every import is anchored to base_revision_id. It does not mutate the PEG, project snapshot or branch head. A later reconciliation/approval operation must create a change proposal and commit a new immutable project revision through the existing version store.

Re-imports create new source snapshots. The native IFC GlobalId can be compared across snapshots, while representation records retain the snapshot from which they were extracted. Their observed-against revision identifies the staging base; it does not imply that the representation has been committed into that project revision. A confirmed RepresentationLink receives its validity interval only when an approved project revision is committed.

## Initial contracts

- EngineeringObject: Tessera-owned identity and lifecycle.
- Representation: application/model/native-object identity.
- RepresentationLink: revision-bounded mapping with status and method.
- PropertyRecord: typed property value, unit, source and validation state.
- ModelSnapshot: immutable source artifact provenance.
- ImportedIfcObject: staging extraction record, not a canonical object.

Pydantic models are frozen and reject unknown fields. Property values must be finite JSON-compatible data. Source hashes must be lowercase SHA-256 hex.

## IFC adapter limitations

- IFC STEP .ifc only; IFCXML and IFCZIP are not accepted by this first slice.
- Reads IfcElement instances and their GlobalIds.
- Extracts basic identity fields, spatial containment and property sets.
- Does not import geometry, placements, units, materials, type-object mappings or analytical representations yet.
- Does not guarantee all exporters preserve GlobalIds.
- File parsing must run in an isolated, resource-constrained worker in deployment. This library function is not itself a sandbox.
- IFC information checks such as IDS, geometry checks and engineering validation are separate services.

## Verification

tests/fixtures/ifc/building_structural.ifc is a deliberately minimal IFC4 fixture containing one IfcColumn named/tagged C01. The IFC integration job installs the optional IfcOpenShell dependency and exercises the real parser.

The unit tests also verify immutable contracts, mapping review requirements, confidence bounds, JSON-safe properties and source hash validation.

## Promotion gate

Before extending this adapter:
1. Add a richer IFC4 fixture with project/site/building/storey containment, type/material relationships and property sets.
2. Add unit and coordinate-system extraction with explicit conversion tests.
3. Add geometry/placement extraction.
4. Implement snapshot-to-snapshot semantic diff.
5. Implement deterministic identity matching and ambiguous-match review.
6. Connect accepted reconciliation proposals to the existing project revision store.
7. Add IFC export only after round-trip identity and information-loss tests exist.
