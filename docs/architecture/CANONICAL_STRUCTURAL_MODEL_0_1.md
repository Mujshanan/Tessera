# Canonical structural model contract 0.1

## Status and scope

This document defines the first solver-independent structural data contract for Tessera. Version 0.1 supports a two-dimensional, pin-jointed truss with linear-elastic material properties and SI units.

It is a data-integrity contract. It does not establish structural stability, physical validity, design-code compliance or safety.

## Canonical entities

| Entity | Required fields | Meaning |
|---|---|---|
| Model | model ID, schema version | Immutable model identity and contract version |
| Node2D | integer ID, x, y | Coordinates in metres |
| TrussMaterial | string ID, Young's modulus | Elastic modulus in Pa |
| TrussSection | string ID, area | Area in m² |
| TrussMember | integer ID, start/end nodes, material/section IDs | Two-node axial truss element |
| Support2D | node ID, restrained x/y | Boolean translational restraints |
| NodalLoad2D | node ID, Fx, Fy | Applied nodal force in N |

All quantities are SI. Units are encoded in field names to avoid silent interpretation. The model is immutable after construction; a changed input creates a new model instance and a new fingerprint.

## Validation rules

The model validator rejects:
- Empty or duplicate identifiers.
- Non-finite coordinates, material properties, section areas or loads.
- Non-positive elastic modulus or section area.
- Unknown node, material or section references.
- Zero-length members.
- Disconnected node graphs.
- Unknown support or load nodes.
- Duplicate support definitions.
- Supports with no restrained translational degree of freedom.
- Empty member, support or load collections.

The validator does not calculate stiffness-matrix rank. A connected graph with supports can still be a mechanism. Structural stability remains an analysis-stage check.

## Adapter boundary

The existing OpenSeesPy truss adapter currently accepts:
- One Young's modulus for all members.
- One downward vertical point load.
- Per-member cross-sectional areas.
- 2D nodes, truss members and translational supports.

The canonical-to-adapter conversion explicitly rejects multiple materials, multiple nodal loads, horizontal loads and upward loads. It must not silently discard unsupported model information.

This is an adapter limitation, not a limitation of the canonical data model.

## Fingerprinting

The model fingerprint is SHA-256 over deterministic JSON serialization of the canonical model. It identifies the exact input data represented by the model object. It is not a digital signature, an approval, or proof that the model is physically correct.

## Existing benchmark reuse

The initial fixture is the existing Tessera three-member truss:
- Nodes: (0,0), (4,0), (2,3) m.
- Members: bottom chord and two diagonals.
- E = 200 GPa.
- A = 0.001 m² for each member.
- Node 1 pinned; node 2 restrained vertically.
- 100 kN downward at node 3.

The existing OpenSeesPy-versus-direct-stiffness benchmark remains the numerical reference. This change does not duplicate or replace its solver implementation.

## Next extensions

Before general building models, later schema versions may add:
- Multiple load cases and load combinations.
- Multiple materials and section catalogues.
- Frame and shell elements.
- Releases, offsets and rigid constraints.
- 3D geometry.
- Self-weight and mass definitions.
- Construction stages and nonlinear constitutive models.

Each extension requires explicit schema versioning and tests.