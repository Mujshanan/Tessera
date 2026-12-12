# M4.1 — Canonical engineering identity and IFC staging import

**Status:** M4.1.1 hardening implementation  
**Scope:** Read-only IFC STEP import, canonical identity contracts, immutable source staging and extraction accounting.  
**Non-goal:** Full BIM authoring, geometry conversion, physical-to-analytical matching, IFC export or Navisworks integration.

## Architectural boundary

Tessera's canonical engineering object is independent of any authoring or coordination application's native object. An IFC GlobalId is retained as a source representation identifier; it is not promoted automatically to a Tessera engineering-object ID.

The import adapter creates:
- An immutable source ModelSnapshot with SHA-256, schema, adapter version, source application and base project revision.
- One Representation per uniquely identified IFC IfcElement.
- An ImportedIfcObject carrying IFC class, name, tag, predefined type, spatial container GlobalId and extracted property sets.
- Structured ExtractionException records for source entities or property extraction conditions.
- An ExtractionSummary accounting for every IfcElement candidate examined.

The adapter does not create EngineeringObject or RepresentationLink records. Reconciliation is a separate operation requiring explicit matching policy and review of ambiguous mappings.

## Source integrity

The importer reads the source file once into an immutable in-memory byte string, enforces the file-size limit during that read, and computes SHA-256 over those bytes. It writes those exact bytes to a temporary staged .ifc artifact and asks IfcOpenShell to parse that artifact. The mutable original path is not reopened for parsing or hashing.

Consequently, ModelSnapshot.source_file_sha256 identifies the bytes consumed by the parser, even if the original path is replaced after staging. The temporary artifact is removed after parsing; deployed workflows must retain the original immutable source artifact in project object storage under its content hash when long-term reproducibility is required.

## Extraction accounting and acceptance

The adapter enumerates IfcElement candidates and accounts for each as either extracted or excluded. ExtractionSummary records candidate_count, extracted_count, excluded_count, blocking_exception_count, warning_count and inventory_complete.

The count invariant is candidate_count == extracted_count + excluded_count. inventory_complete means every enumerated candidate was accounted for; it does not mean the source model is engineering-approved or that a structural-column inventory is complete.

A missing GlobalId is a blocking exception. Every occurrence of a duplicate GlobalId is excluded and reported as a blocking exception; the importer does not select an arbitrary winner. Neither condition creates a Representation.

Property-set extraction has a separate status:
- SUCCEEDED_WITH_PROPERTIES
- SUCCEEDED_EMPTY
- PARTIAL
- FAILED

The current adapter can produce the first, second and fourth states. PARTIAL is reserved for a future extractor that can identify and preserve partial property-set results. A failed extraction is not represented as a successful empty property set and is a blocking exception for staging acceptance.

inventory_accepted is a convenience result that is true only when extraction accounting is complete and no blocking exceptions exist. It is not an engineering approval.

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
- ExtractionException: typed, severity-bearing extraction issue.
- ExtractionSummary: candidate accounting and staging acceptance inputs.

Pydantic models are frozen and reject unknown fields. Property values must be finite JSON-compatible data. Source hashes must be lowercase SHA-256 hex.

## IFC adapter limitations

- IFC STEP .ifc only; IFCXML and IFCZIP are not accepted by this first slice.
- Reads IfcElement instances and preserves concrete IFC entity type.
- Extracts basic identity fields, spatial containment and property sets.
- Does not import geometry, placements, units, materials, type-object mappings or analytical representations yet.
- Does not yet define structural-column classification; that belongs to M4.2 and must use schema-aware IFC subtype relationships.
- Does not guarantee all exporters preserve GlobalIds.
- File parsing must run in an isolated, resource-constrained worker in deployment. This library function is not itself a sandbox.
- IFC information checks such as IDS, geometry checks and engineering validation are separate services.

## Verification

The fixture tests/fixtures/ifc/building_structural.ifc is a deliberately minimal IFC4 fixture containing one IfcColumn named/tagged C01. The IFC integration job installs the optional IfcOpenShell dependency and exercises the real parser.

The IFC adapter tests additionally cover missing and duplicate GlobalIds, extraction accounting, empty versus failed property extraction, and verification that the parser consumes the exact bytes represented by the source hash. Unit tests verify immutable contracts, mapping review requirements, confidence bounds, JSON-safe properties and source hash validation.

## Promotion gate

Before extending this adapter:
1. Add a richer IFC4 fixture with project/site/building/storey containment, multiple structural objects, type/material relationships and property sets.
2. Add unit and coordinate-system extraction with explicit conversion tests.
3. Add geometry/placement extraction.
4. Implement snapshot-to-snapshot semantic diff.
5. Implement deterministic identity matching and ambiguous-match review.
6. Connect accepted reconciliation proposals to the existing project revision store.
7. Add IFC export only after round-trip identity and information-loss tests exist.
