# Archived prototypes

These files are source snapshots of notebook experiments used to establish Tessera's early contracts.

They are deliberately kept under `prototypes/`, not imported by the runtime package. They contain demonstration fixtures and, in some cases, executable test code at module scope. They are not production modules.

| File | Scope | Boundary |
|---|---|---|
| `parametric_engine_v0_1.py` | Typed parameter specs, units, bounds, immutable snapshots, simple member geometry | Geometry only |
| `peg_v0_1.py` | Typed graph objects, relationships, fingerprints, descendant invalidation | In-memory NetworkX graph |
| `parameter_peg_vertical_slice_v0_2.py` | Parameter change through geometry and PEG invalidation | No solver execution |
| `workflow_engine_v0_2.py` | Dependency-aware cache keys and SQLite event ledger | Synthetic handlers; in-memory SQLite |
| `cal_quantity_engine_v0_1.py` | Decimal-based isolated-prism quantity calculation, revision comparison and evidence records | Synthetic fixtures; no IFC extraction; module contains executable demonstration code |

The next implementation step is to refactor these contracts into independently testable package modules. Do not treat prototype code as production-ready merely because its notebook cell passed.
