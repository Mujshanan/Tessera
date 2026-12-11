# M4.1 — Canonical engineering identity and IFC staging import

**Status:** Initial implementation slice with staging-integrity hardening  
**Scope:** Read-only IFC STEP import, canonical identity contracts and staging records.  
**Non-goal:** Full BIM authoring, geometry conversion, physical-to-analytical matching, IFC export or Navisworks integration.

## Architectural boundary

Tessera's canonical engineering object is independent of any authoring or coordination application's native object. An IFC GlobalId is retained as a source representation identifier; it is not promoted automatically to a Tessera engineering-object ID.

The import adapter creates:
- An immutable source ModelSnapshot with SHA-256, schema, adapter version, source application and base project revision.
- One Representation per IFC IfcElement with a unique, usable GlobalId.
- An ImportedIfcObject carrying IFC class, name, tag, predefined type, spatial containment and property-set extraction status.
- Structured ExtractionException records for source elements that cannot be represented safely.
- An ExtractionSummary that separates candidate accounting from inventory acceptance.

The adapter does not create EngineeringObject or RepresentationLink records. Reconciliation is a separate operation requiring explicit matching policy and review of ambiguous mappings.

## Source integrity

The adapter reads a bounded byte snapshot from the source path, writes those exact bytes to a private temporary staging file, hashes the staged content, and asks IfcOpenShell to parse that staged file. The staging file is checked against the recorded digest before and after parsing. The original source path is not re-read to calculate the snapshot hash after parsing.

This ensures that the recorded SHA-256 identifies the bytes supplied to the parser, even if the original source path changes after staging. The temporary staging artifact is retained only for the duration of the import; durable source-artifact retention is a separate storage responsibility.

## Staging and revision safety

Every import is anchored to base_revision_id. It does not mutate the PEG, project snapshot or branch head. A later reconciliation/approval operation must create a change proposal and commit a new immutable project revision through the existing version store.

Re-imports create new source snapshots. The native IFC GlobalId can be compared across snapshots, while representation records retain the snapshot from which they were extracted. Their observed-against revision identifies the staging base; it does not imply that the representation has been committed into that project revision. A confirmed RepresentationLink receives its validity interval only when an approved project revision is committed.

## Extraction accounting and acceptance

The general staging importer enumerates IfcElement candidates. Every candidate must be either:
- extracted into a staging ImportedIfcObject; or
- explicitly excluded with a structured extraction exception.

The summary distinguishes:
- **candidate_count:** all IfcElement instances examined.
- **extracted_count:** instances represented in the staging batch.
- **excluded_count:** candidates excluded from staging.
- **accounting_complete:** every candidate is accounted for as extracted or excluded.
- **inventory_accepted:** accounting is complete and no blocking extraction exception exists.

A file can parse successfully while its inventory is not accepted. Missing GlobalIds and duplicate GlobalIds are blocking exceptions. For duplicate GlobalIds, all conflicting instances are excluded rather than arbitrarily selecting one. The importer does not invent replacement identities.

Property extraction has a separate status:
- SUCCEEDED_WITH_PROPERTIES
- SUCCEEDED_EMPTY
- PARTIAL
- FAILED

A successful empty property-set result is not the same as a failed extraction. Property extraction failures are retained as warnings with their exception type; the current importer does not claim partial extraction when IfcOpenShell's property-set call fails as a whole.

These statuses are extraction outcomes, not engineering approval or design adequacy. Inventory acceptance does not certify geometry, section properties, materials, analytical correspondence or code compliance.

## Initial contracts

- EngineeringObject: Tessera-owned identity and lifecycle.
- Representation: application/model/native-object identity.
- RepresentationLink: revision-bounded mapping with status and method.
- PropertyRecord: typed property value, unit, source and validation state.
- ModelSnapshot: immutable source artifact provenance.
- ImportedIfcObject: staging extraction record, not a canonical object.
- ExtractionException: typed record of an excluded or incomplete extraction.
- ExtractionSummary: candidate accounting and inventory acceptance.

Pydantic models are frozen and reject unknown fields. Property values must be finite JSON-compatible data. Source hashes must be lowercase SHA-256 hex.

## IFC adapter limitations

- IFC STEP .ifc only; IFCXML and IFCZIP are not accepted by this first slice.
- Reads IfcElement instances; structural subtype-specific inventory classification belongs to a later skill.
- Extracts basic identity fields, spatial containment and property sets.
- Does not import geometry, placements, units, materials, type-object mappings or analytical representations yet.
- Does not guarantee all exporters preserve GlobalIds.
- File parsing must run in an isolated, resource-constrained worker in deployment. This library function is not itself a sandbox.
- IFC information checks such as IDS, geometry checks and engineering validation are separate services.

## Verification

The IFC integration job installs the optional IfcOpenShell dependency and exercises the real parser. Tests cover:
- IFC4 C01 staging import and project-revision anchoring.
- Hash identity between the staged source bytes and bytes supplied to IfcOpenShell.
- Source-path mutation after staging.
- Missing and duplicate GlobalIds.
- Candidate accounting and blocking acceptance behavior.
- Distinguishing failed property extraction from a successful empty result.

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
