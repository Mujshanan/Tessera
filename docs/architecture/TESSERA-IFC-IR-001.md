# TESSERA-IFC-IR-001 — Structural Intermediate Representation

Status: **Draft, version 0.1.0.** This is an application-level Tessera contract, not an official buildingSMART schema and not a structural design approval.

## Purpose and boundary

The Structural IR is the canonical, solver-independent engineering interpretation between IFC ingestion and analysis adapters. It preserves source identity and provenance while making geometry, topology, properties, supports, loads and assumptions explicit.

Rule: architectural geometry must never silently become a structural engineering fact. AI output remains `AI_PROPOSED` until accepted through an explicit review/approval workflow.

## Pipeline

1. Preserve the original IFC file and SHA-256.
2. Extract IFC entities, relationships, placements, units and property sets.
3. Normalize extracted information into the Structural IR.
4. Record deterministic derivations and AI proposals separately.
5. Run deterministic IR validation.
6. Apply an explicit engineer-approval gate before governed structural execution.
7. Convert the IR into solver-specific models through adapters.
8. Bind CAL admission, solver execution, independent checks and evidence to the source, IR and analysis-input hashes.

## Canonical domains

The initial contract contains project/source metadata, nodes, members, surfaces, connections, structural systems, materials, sections, supports, load cases, nodal loads, load combinations, assumptions and assurance status.

Solver outputs are separate versioned artifacts; they are not mixed into the input IR.

## Provenance states

- `SOURCE_EXPLICIT`: extracted from a named source entity.
- `DETERMINISTIC_DERIVED`: computed by a documented deterministic rule.
- `EXTERNALLY_MAPPED`: supplied through an explicit mapping outside the IFC source; requires source references and a mapping-rule identifier. It must not be described as IFC-extracted.
- `AI_PROPOSED`: model-generated suggestion; never approval.
- `ENGINEER_APPROVED`: an approval assertion/reference label only; it is not authenticated authority by itself.

Confidence scores are descriptive only and cannot satisfy an approval requirement. Unknown values remain absent/null; they are never silently replaced with zero, fixed restraints or rigid connections.

An approval is a separate, identity-bound event—not a mutable IR status flag. Before release, an approval service must verify the engineer's trusted identity and authority, approval scope, timestamp/revocation status, project revision, and exact `structural_ir_hash`. The IR's `engineering_approval: APPROVED` field and `ENGINEER_APPROVED` provenance state are not self-authenticating; current solver preflight blocks them as unauthenticated until a separate approval-verification path exists.

## Validation and dispositions

- Structural reference violations, duplicate IDs, malformed units/coordinates and invalid provenance are contract errors.
- Missing information required for a particular engineering decision blocks that decision; it does not imply structural failure.
- IR preflight is not CAL and does not return a CAL PASS/FAIL/ABSTAIN verdict.
- A valid IR is not proof of structural adequacy, code compliance, solver correctness or design approval.

## Hash layers

- `source_hash`: SHA-256 of original IFC bytes.
- `structural_ir_hash`: SHA-256 of canonical JSON for the normalized IR.
- `analysis_input_hash`: hash of the IR plus solver-specific model inputs and analysis settings.

Any engineering-relevant change creates a new hash. Downstream evidence must be invalidated when its bound inputs change. Presentation-only graph layout is excluded.

## IFC mapping

Use IFC structural entities and relationships where present, including `IfcStructuralAnalysisModel`, `IfcStructuralCurveMember`, `IfcStructuralSurfaceMember`, structural connections, `IfcRelConnectsStructuralMember`, `IfcBoundaryCondition`, and structural load entities. Preserve placement and local-condition coordinate systems. Do not assume all IFC models contain a complete structural analysis model.

## IFC-IR-002A: explicit structural inventory and geometry extraction

The optional IfcOpenShell integration in `src/tessera_ifc/reader.py` inventories
explicit structural analysis models, curve/surface members, structural
connections, member-connection relationships, and `IfcRelAssignsToGroup`
membership. It preserves source GUIDs (or STEP identifiers where applicable)
and hashes the original IFC bytes.

The first geometry scope is intentionally narrow:
- A curve member must have exactly one representation with identifier `Axis`.
- That representation must contain exactly one `IfcPolyline`.
- The polyline must contain at least two Cartesian points.
- The reader resolves the member object placement using IfcOpenShell's placement
  utility and converts project length units to metres.
- Explicit point-connection placements are extracted as coordinates in metres.
- Unsupported or missing axis representations are reported as normalization
  issues; no architectural element intersections are promoted to nodes.

This is an extraction primitive, not a general geometry kernel. The initial
IFC4 truss fixture exercises three members, three point connections, explicit
member-to-connection links, analysis-model group assignment, and axis geometry.
Curved members, mapped representations, arbitrary curve types, eccentricities,
profiles and material assignments remain out of scope.

## IFC-IR-002B: fail-closed inventory-to-IR conversion

`src/tessera_ifc/structural_ir.py` converts only when:
1. The source structural inventory is complete.
2. Every explicit curve member has a supported two-point Axis polyline.
3. Every point connection has an extracted placement.
4. Each member has exactly two distinct explicit structural connection links.
5. The two connection coordinates match the member Axis endpoints within a
   caller-specified tolerance.
6. Section, material and member-type mappings are supplied explicitly and retain `EXTERNALLY_MAPPED` provenance rather than being mislabeled as IFC facts.
7. The coordinate tolerance is finite and positive, and all axis/connection coordinates are finite three-component vectors.

Missing or mismatched data raises `IFCToIRBlocked` with stable issue codes.
The adapter does not infer section, material, member classification, support,
load, connection rigidity or engineer approval. External section, material and
member-type mappings are labeled `EXTERNALLY_MAPPED`; IFC-extracted node and
geometry provenance remains `SOURCE_EXPLICIT`. Invalid tolerance or malformed
coordinates produce stable blockers. Its output is always
`PROPOSED / NOT_VALIDATED / NOT_APPROVED`.

## First benchmark: IFC-IR-001A


A normalized three-member planar truss fixture is used to validate the IR contract before implementing the general IFC importer. The fixture is a contract-level structural IR fixture, not a claim that a complete IFC physical-file parser has been validated.

Acceptance:
1. Validates three nodes, three members, one material and one section.
2. Preserves source entity identifiers and provenance.
3. Rejects duplicate IDs and dangling node/material/section references.
4. Produces stable canonical hashes.
5. Changes the hash when engineering inputs change.
6. Prevents unreviewed AI proposals and unapproved interpretations from passing solver preflight.
7. Leaves solver reconciliation and CAL evidence to the existing M3/CAL workflow.

## Implementation boundaries

- `tessera_ifc`: IFC-specific extraction and normalization.
- `tessera_core.structural_ir`: canonical Pydantic contract and validation.
- `tessera_adapters`: solver-specific conversion.
- CAL: admission, independent verification, evidence and disposition.

The IR must not contain OpenSeesPy element tags or other solver-specific identifiers.

## Current limitations

- Version 0.1.0 is a first contract slice, not complete IFC coverage.
- IFC ingestion, geometric kernel validation, member eccentricities, releases, diaphragms, distributed loads, combinations and surface meshing need additional benchmarked support.
- The current JSON Schema file describes the interchange envelope; Pydantic models are the detailed runtime validator for this draft.
- The normalized IR JSON fixture and the generated IFC4 STEP fixture are distinct test artifacts; the latter exercises only the explicitly supported extraction scope.
- Solver preflight does not authenticate approval from IR fields. A separate identity-bound approval-verification service is not yet implemented; no release claim should rely on the IR approval flag alone.


CI note: GitHub Actions run #325 (commit `fd0929d8e1ffab60a35543daf5b72eb984eae830`) passed on Python 3.12 and 3.13 after the provenance, approval-assertion, tolerance and malformed-coordinate regression tests were added. This verifies the repository test suite at that code commit, not general IFC coverage, authenticated approval, solver reconciliation or engineering adequacy.


## IFC-IR-002C: explicit point supports and nodal point actions

The IFC reader inventories `IfcStructuralConnection.AppliedCondition` for
point connections, `IfcRelConnectsStructuralActivity` relationships,
`IfcStructuralPointAction` with `IfcStructuralLoadSingleForce`, structural
load cases/groups, ordinary group assignments and factored group assignments.

Supported normalization is intentionally restricted:
- A point connection's optional `AppliedCondition` is converted only when it is
  explicitly present. If it is absent, IFC defines no additional support at
  that connection; Tessera does not invent a restraint. A present
  `IfcBoundaryNodeCondition` must define all six translational/rotational DOFs.
  IFC4 Boolean `TRUE` is a fixed DOF and `FALSE` is free. Numeric stiffness
  values represent elastic springs and require explicit unit scales; the scale
  operation is recorded as external provenance. The mapping record ID and
  mapping-rule ID are retained; explicit source references supplied by the
  mapping are preserved. Unknown or unsupported DOFs block conversion.
- Support DOFs use `IfcStructuralPointConnection.ConditionCoordinateSystem`,
  which IFC4 defines relative to the analysis-model global frame established by
  `ObjectPlacement`. If `ConditionCoordinateSystem` is omitted, the default
  support axes are parallel to the analysis-model global axes. This slice accepts
  that default only; any explicit condition coordinate system is blocked until
  its frame is transformed and verified. ObjectPlacement rotation alone is not
  used to infer the support DOF axes. Negative elastic stiffness values are
  preserved as IFC facts but block conversion pending stability review.
- Member-to-connection `IfcRelConnectsStructuralMember.AppliedCondition`,
  additional connection conditions and their coordinate systems are inventoried
  and block conversion because release semantics are not implemented.
- Point actions must target one explicit point connection, use
  `GLOBAL_COORDS`, reference `IfcStructuralLoadSingleForce`, and be assigned to
  exactly one explicit `IfcStructuralLoadCase` with `PredefinedType=LOAD_CASE`.
  Generic load groups, nested load groups, user-defined groupings and load
  combinations are not flattened into load cases. `IfcRelAssignsToGroupByFactor`
  relationships involving structural load groups/cases are inventoried and
  block conversion until load-combination semantics are implemented. Analysis-model shared
  placements are not transformed in this slice and therefore block
  global-coordinate load import.
- Force and torque scales are read from the IFC project unit assignment where
  available. Otherwise, explicit external scales are required and bound into
  provenance. Conflicting external scales are rejected.
- The load-case `ActionSource`, `ActionType` and finite positive `Coefficient`
  are retained; the coefficient is applied to the six force/moment components.
  A nonzero `SelfWeightCoefficients` vector is blocked because self-weight
  generation is not implemented. Destabilizing point actions are blocked.
- External force/torque unit mappings require finite positive scales, explicit
  unit labels and a mapping ID. If the IFC unit assignment already provides a
  scale, a conflicting external scale is rejected. The exact scale, label,
  mapping ID and load-case coefficient are recorded in load provenance.

The current IFC4 fixture includes three point connections with explicit Boolean
boundary conditions, one global nodal point action, one explicit IFC4 structural
load case and its activity/assignment relationships. It converts to a proposed IR containing
supports, a load case and a nodal load. It is still not solver-admissible because
validation and authenticated engineer approval are separate gates. Distributed
loads, member/surface actions, local-coordinate load transforms, arbitrary
support orientations, member releases and load combinations remain out of scope.


## IFC-IR-003A: guarded M3/OpenSeesPy planar-truss adapter

`src/tessera_ifc/opensees_truss.py` provides a deterministic translation from
the canonical Structural IR into the existing M3 2D truss model shape. It
reuses the existing OpenSeesPy and independent direct-stiffness implementations;
it does not introduce a second solver implementation.

The adapter accepts only a narrow subset:
- SI metres and newtons in a local Cartesian frame.
- Straight members classified explicitly as `TRUSS`.
- A common elastic modulus across all members; member areas may differ.
- Geometry in a constant-Z plane.
- Explicit support records for every node, with out-of-plane translation
  restrained and all omitted rotational DOFs free.
- No surfaces, explicit connection semantics, spring supports or load
  combinations.
- Exactly one selected load case with one nonzero loaded node, a downward
  global-Y force, and no out-of-plane force or applied moments.

All unsupported or ambiguous cases raise `IRToOpenSeesBlocked` with stable
issue codes. Source IDs are mapped deterministically to solver integer IDs.
The output carries the Structural IR hash and explicitly sets
`execution_authorized: false`.

This is a model translator, not a solver admission mechanism. It does not
authenticate approval, validate the IR for engineering release, call CAL, or
authorize execution. CAL admission and the separate engineer-approval workflow
must remain upstream of governed solver dispatch.

The adapter tests compare translated models using the existing OpenSeesPy
solver and independent direct-stiffness reference, and check that non-planar
geometry, unsupported rotations/moments, missing out-of-plane restraints and
multiple material moduli are blocked. The IfcOpenShell-generated IFC4 fixture
now traverses the complete IFC-file -> inventory -> Structural IR -> M3 adapter
-> OpenSeesPy/direct-stiffness comparison path. This is an end-to-end numerical
reconciliation test for one controlled fixture, not an end-to-end CAL evidence
or engineer-approval workflow.


## IFC-IR-004: CAL-governed execution boundary

`tessera_ifc.governed_execution.execute_ifc_ir_with_cal` is the first
controlled bridge from the supported Structural IR truss subset to the
existing `CALStructuralGate` sidecar client.

Execution sequence:
1. Require a CAL gate, immutable project revision ID and unique run ID.
2. Require an external `execution_authorization_verifier`. It must authenticate
   the execution principal and `structural.reconcile:execute` scope.
3. Reject structural preflight blockers and unsupported IR-to-M3 semantics.
4. Build a pre-authorization input hash over the translated model, selected
   load case, source IFC hash, Structural IR hash, tolerances and implementation
   artifact hashes. The execution authorization must bind to this hash and its
   project, revision and run identifiers.
5. Persist CAL admission for the exact model fingerprint, load case,
   tolerances and execution-authorization reference. If admission is denied,
   unavailable, malformed or bound to a different run, do not dispatch either
   solver.
6. Atomically claim the `(project_id, revision_id, run_id)` tuple in a separate
   persistent SQLite dispatch guard before solver dispatch. This prevents an
   idempotent CAL admission response from causing a second solver execution.
   A repeated run ID is rejected; after a crash following the claim, recovery
   requires a new run ID or explicit operator reconciliation.
7. Only after admission and the one-shot claim, run OpenSeesPy and the independent direct-stiffness
   reference; submit both results to CAL verification.
8. Require PASS, valid ledger integrity and valid closure before reporting
   `READY_FOR_ENGINEER_REVIEW`. A solver failure, FAIL, ABSTAIN, invalid
   closure or unavailable sidecar blocks release. If CAL verification fails
   after solver dispatch, the result records that dispatch occurred and does
   not misreport the run as undispatched.

The dispatch guard is separate from the CAL evidence ledger. It is a local
replay-prevention control, not tamper-evident storage, WORM storage or a
distributed lock; multi-host execution requires a shared transactional guard or
CAL-native one-shot admission semantics.

The execution-authorization callback is not the final design-release approval.
After numerical PASS, `approval_status` remains `AWAITING_ENGINEER` and
`release_status` is only `READY_FOR_ENGINEER_REVIEW`. The IR's own
`engineering_approval` field is never trusted as proof of approval; an
unauthenticated `APPROVED` assertion blocks release.

Tests use a clearly labelled test-only execution-authorization verifier stub.
This is not a production identity/authorization service. Production use is
blocked until that callback is connected to a real authenticated authority
that verifies identity, scope, expiry/revocation and the exact input/implementation
binding. The CAL SQLite ledger is tamper-evident, not WORM storage or remote
attestation.

The current bridge covers only the M3 planar-truss subset. It does not yet
provide general IFC model execution, code checks, or design certification.
