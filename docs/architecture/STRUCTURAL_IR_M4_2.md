# M4.2 — Canonical Structural IR: initial planar-truss contract

**Status:** initial implementation on a research branch; not yet merged or released.  
**Scope:** immutable, SI-unit, solver-independent planar-truss records for TSIAB-01 phase A.  
**Non-goals:** general frame/shell/solid models, design-code checks, geometry kernels, BIM authoring, automatic analytical reconstruction, stability certification or structural approval.

## 1. Relationship to existing Tessera contracts

M4.1/M4.1.1 established:
- Tessera-owned `EngineeringObject` identity;
- application-native `Representation` identity;
- revision-bounded `RepresentationLink` records;
- typed `PropertyRecord` provenance;
- immutable `ModelSnapshot` source provenance;
- read-only IFC staging with extraction accounting.

The Structural IR adds an explicit analytical model contract. It does not replace those records. The source IFC object remains a representation; the structural model is a separate engineering interpretation that must retain its own revision and provenance.

## 2. Initial schema

Schema identifier: `TESSERA-STRUCTURAL-IR-0.1`.

| Record | Required information | Units/convention |
|---|---|---|
| `StructuralModel2D` | Project, model and revision identity; nodes, materials, sections, members, supports and load cases | SI; global Cartesian coordinates |
| `StructuralNode2D` | Stable node ID and planar coordinates | m |
| `StructuralMaterial` | Stable material ID, elastic modulus and density | Pa; kg/m³ |
| `StructuralSection2D` | Stable section ID and gross area | m² |
| `StructuralMember2D` | Member ID, end-node IDs, material ID and section ID | Two-node axial truss |
| `StructuralSupport2D` | Node ID and translational restraint flags | Global X/Y DOFs |
| `StructuralLoadCase2D` | Load-case ID, name and nodal loads | N |
| `StructuralNodalLoad2D` | Node ID and global force components | N |

All records are immutable and reject unknown fields. Numeric values must be finite. IDs must be unique within their record collections, and all references must resolve.

## 3. Why this is deliberately narrow

The existing production numerical vertical slice is a three-member 2D truss with an OpenSeesPy solver and an independent direct-stiffness reference. The first IR should express that known problem without embedding the legacy solver dictionary as the canonical data model.

The first schema does not yet express:
- 3D coordinates or rotational DOFs;
- beam/frame bending, releases or rigid offsets;
- shells, slabs, walls or solids;
- geometric nonlinearity, buckling or dynamics;
- distributed member loads or load combinations;
- code-specific design properties;
- IFC placements, representations or analytical-model relationships.

Those features require separate schema decisions and benchmarks. Unsupported information must not be silently discarded when extending an importer.

## 4. Identity and provenance rules

- Structural node/member IDs are Tessera engineering IDs, not IFC STEP line numbers or GlobalIds.
- IFC GlobalIds remain native representation identifiers.
- A physical IFC member is not automatically a structural analytical member.
- Many-to-many physical/analytical mappings require explicit RepresentationLink records and review policy.
- The structural model is bound to a project revision; changing any structural input creates a new model revision/fingerprint.
- Imported, assumed, derived and verified properties remain distinguishable through PropertyRecord provenance.

## 5. Validation boundary

Schema validation checks types, units-by-contract, finite values, unique IDs and referential integrity. It does not prove:
- connectivity or global structural stability;
- sufficient restraints;
- positive definiteness or matrix rank;
- equilibrium or solver correctness;
- code compliance or physical adequacy.

Those are separate numerical and engineering verification obligations.

## 6. Promotion gate

Before this contract is treated as a stable public API:
1. run the full Tessera test suite on supported Python versions;
2. add serialization/golden-vector tests;
3. implement an explicit adapter from this IR to the existing three-member truss reference workflow;
4. verify the adapted solver model against the existing direct-stiffness and OpenSeesPy outputs;
5. add IFC geometry, units and placement extraction only with dedicated fixtures and loss accounting;
6. document unsupported IFC entities and unresolved physical-to-analytical mappings;
7. obtain review and merge approval.
