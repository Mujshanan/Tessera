# M4.4 — Physical-to-analytical mapping contract

## Purpose

M4.4 introduces a revision-aware mapping group between physical BIM representations and canonical analytical objects. It does not perform automatic IFC-to-FEM conversion and does not certify geometric or engineering equivalence.

## Identity domains

- Physical endpoint: Tessera representation ID, IFC native object ID/type, immutable IFC source snapshot.
- Analytical endpoint: analytical object ID/type (node or member), analytical model ID and model revision.
- Mapping group: project, source and target endpoint sets, method, confidence, evidence references, review state and revision validity.

The mapping references representation and analytical identities; it does not duplicate IFC geometry or solver properties.

## Cardinality

Cardinality is derived from endpoint counts, never supplied as a user-editable assertion:

| Physical endpoints | Analytical endpoints | Cardinality |
|---:|---:|---|
| 1 | 1 | one-to-one |
| 1 | 2+ | one-to-many |
| 2+ | 1 | many-to-one |
| 2+ | 2+ | many-to-many |

A many-to-many group records a grouped relationship only. It does not imply every physical endpoint corresponds to every analytical endpoint; finer-grained pairwise relationships require separate mapping groups or explicit relation edges in a later version.

## Review and confidence

Geometric matching can create a proposed mapping and attach evidence, but cannot confirm it by itself. Confirmation requires human review or a stable explicit/shared identifier. Confidence is metadata about a matching proposal, not a probability guarantee and not a verification certificate.

## Revision invalidation

A change to any referenced physical representation or analytical object retires the active mapping and closes its validity interval at the new revision. The historical record is retained. No automatic rebinding or re-certification occurs.

## Explicit non-goals

- IFC geometry extraction (already handled by M4.3 staging).
- Physical-to-analytical matching algorithms.
- Analytical model generation, member splitting/merging, connectivity or boundary-condition inference.
- Structural stability, solver correctness, design-code compliance or engineering approval.
- CAL evidence issuance.

## Acceptance tests

- one-to-one, one-to-many, many-to-one and many-to-many cardinalities;
- mixed source snapshots rejected;
- duplicate endpoints rejected;
- geometric proposal cannot self-confirm;
- reviewer-confirmed mapping accepted;
- changed physical or analytical endpoint retires mapping;
- unaffected mappings remain unchanged;
- history remains immutable.
