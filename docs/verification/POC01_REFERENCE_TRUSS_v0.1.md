# POC-01 Reference Truss — Canonical Model Record

## Purpose

Demonstrate that the existing three-member truss benchmark can be represented by a solver-independent, validated canonical model and converted explicitly to the current OpenSeesPy adapter input.

## Fixture

- Model ID: TESSERA-TRUSS-3BAR-001
- Geometry: nodes (0,0), (4,0), (2,3) m.
- Members: 1–2, 1–3, 2–3.
- Material: E = 200 GPa.
- Section: A = 0.001 m² for each member.
- Supports: node 1 restrained in x and y; node 2 restrained in y.
- Load: 100 kN downward at node 3.
- Units: SI.

## Expected adapter mapping

The canonical fixture maps to the existing adapter's dictionary contract:
- `nodes`: integer node IDs to (x, y) metres.
- `members`: member IDs, end-node IDs and area in m².
- `E`: Young's modulus in Pa.
- `supports`: integer translational fixity flags.
- `load_node`: node 3.
- `load_N`: positive 100,000 N magnitude, applied downward by the adapter.

The conversion rejects unsupported loads and multiple materials rather than dropping information.

## Existing numerical reference

The existing benchmark record `OPENSEESPY_TRUSS_BENCHMARK_v0.2.md` reports agreement between OpenSeesPy and an independent NumPy direct-stiffness implementation for the same fixture, including a scaled 125 kN case.

This POC reuses that numerical benchmark; it does not claim to rerun it in this change.

## Acceptance criteria

1. Canonical model validates.
2. Deterministic fingerprint is produced.
3. Canonical data maps to the current adapter contract.
4. Load changes alter the fingerprint.
5. Invalid references, duplicate supports and invalid section areas are rejected.
6. Unsupported adapter loads are rejected explicitly.
7. The existing solver comparison tests remain unchanged.

## Limitations

This is a synthetic, linear-elastic, pin-jointed 2D truss data-contract demonstration. It is not a design-code check, physical validation, ETABS comparison or engineering approval.
