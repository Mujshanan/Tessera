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
- `AI_PROPOSED`: model-generated suggestion; never approval.
- `ENGINEER_APPROVED`: explicitly accepted with an approval reference.

Confidence scores are descriptive only and cannot satisfy an approval requirement. Unknown values remain absent/null; they are never silently replaced with zero, fixed restraints or rigid connections.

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

## IFC-IR-002A: explicit structural inventory reader

The first IfcOpenShell integration slice is available in `src/tessera_ifc/reader.py`.
It inventories explicit structural analysis models, curve/surface members,
connections, actions, load groups and selected relationship endpoints while
preserving source GUIDs (or STEP identifiers where GlobalId is not defined)
and hashing the original file bytes.

This reader is deliberately **not** a complete IFC-to-IR converter. It does not
derive axes, node coordinates, section properties, materials, boundary
conditions or loads. It returns `INCOMPLETE` with explicit issues rather than
inventing missing engineering information. Install the optional dependency with
`pip install -e ".[ifc,test]"`.

The test suite now writes and reopens a real IFC4 STEP fixture through IfcOpenShell.
It verifies extraction of an explicit structural analysis model, one curve member,
one point connection, and their structural-member relationship. This validates
basic entity/relationship inventory only; it does not validate geometry extraction
or solver-ready normalization.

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
- The truss fixture is a normalized IR JSON fixture, not a validated IFC STEP fixture.
- The previously reported workflow run could not be retrieved by commit SHA during the current audit. Do not treat the earlier 77/77 test claim as independently verified until a matching GitHub Actions run is visible.


CI note: The integration branch installs the optional IfcOpenShell extra in the Python test matrix and includes a real IFC4 structural-entity extraction test. Geometry, units, section/material properties, supports, loads, and solver-ready topology remain separate acceptance work.
