# OpenSeesPy 2D Truss Adapter — Verification Record v0.2

## Status
Executed successfully in Deepnote on 2026-12-08. This record covers a synthetic three-member, pin-jointed 2D truss only.

## Fixture
- Nodes: A=(0,0), B=(4,0), C=(2,3) m.
- Members: AB, AC, BC; each area = 0.001 m².
- Young's modulus: 200 GPa.
- Supports: A pinned (ux=uy=0); B roller (uy=0, ux free).
- Applied load: downward at C; baseline 100 kN and scaled case 125 kN.
- Units: SI.

## Independent reference
A separate NumPy direct-stiffness assembly computes global stiffness, free-DOF displacements, reactions and member axial forces. Tension is positive.

## Results
For 100 kN:
- Maximum displacement difference: 0 m.
- Maximum reaction difference: 1.4551915228366852e-11 N.
- Maximum member-force difference: 2.1827872842550278e-11 N.
- Reactions: 50 kN upward at each support.
- AB: +33.333 kN tension.
- AC and BC: -60.093 kN compression each.

For 125 kN:
- Maximum displacement difference: 5.421010862427522e-20 m.
- Maximum reaction difference: 1.4551915228366852e-11 N.
- Maximum member-force difference: 1.4551915228366852e-11 N.
- Reactions: 62.5 kN upward at each support.
- Member forces scale linearly with load.

## Negative tests
All five were rejected before solver execution:
1. Zero member area — SECTION_INVALID.
2. Negative Young's modulus — MATERIAL_INVALID.
3. Disconnected node — DISCONNECTED_MODEL.
4. Unknown load node — LOAD_NODE_UNKNOWN.
5. Two-member triangle — UNSTABLE_OR_MECHANISM.

## Tolerances
- Displacements: 1e-10 m.
- Reactions: 1e-5 N.
- Member axial forces: 1e-5 N.

## Fingerprint
51b1527ddfd4d98f38b377c8ca463eb3e2888a6e1ad187cb193c8b384872eec7

## Limitations
- Synthetic, linear-elastic, pin-jointed, 2D truss.
- No geometric or material nonlinearity, buckling, imperfections, connection stiffness, design-code checks or physical validation.
- The independent direct-stiffness implementation and OpenSeesPy share the same idealised model assumptions; agreement does not prove those assumptions represent a real structure.
- Not an ETABS comparison and not professional design approval.
