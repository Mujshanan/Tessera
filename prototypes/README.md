# Archived prototypes

These files are source snapshots of notebook experiments used to establish Tessera's early contracts.

They are deliberately kept under `prototypes/`, not imported by the runtime package. They contain demonstration fixtures and, in some cases, executable test code at module scope. They are not production modules.

| File | Scope | Boundary |
|---|---|---|
| `parametric_engine_v0_1.py` | Typed parameter specs, units, bounds, immutable snapshots, simple member geometry | Geometry only |
| `peg_v0_1.py` | Typed graph objects, relationships, fingerprints, descendant invalidation | In-memory NetworkX graph |
| `parameter_peg_vertical_slice_v0_2.py` | Parameter change through geometry and PEG invalidation | No solver execution |
| `workflow_engine_v0_1.py` | Deterministic task ordering, caching and failure propagation | Synthetic task handlers; superseded by v0.2 |
| `workflow_engine_v0_2.py` | Dependency-aware cache keys and SQLite event ledger | Synthetic handlers; in-memory SQLite |
| `cal_quantity_engine_v0_1.py` | Decimal-based isolated-prism quantity calculation, revision comparison and evidence records | Synthetic fixtures; no IFC extraction; module contains executable demonstration code |
| `cal_evidence_integrity_correction_v0_1.py` | Evidence digest correction after a regression test exposed a hash-field omission | Historical notebook correction; superseded by `src/tessera_core/assurance.py` |
| `cal_adversarial_tests_v0_1.py` | Negative tests for malformed/tampered quantity evidence | Historical notebook tests; current core tests are in `tests/` |

Additional adapter and workflow experiments are retained as source snapshots, including `opensees_cantilever_spike_v0_1.py`, `opensees_truss_spike_v0_2.py`, and `structural_workflow_v0_3_notebook_coupled.py`. The v0.3 workflow snapshot depends on notebook-defined globals and is retained for provenance only; the repeatable replacement is `tests/test_assurance_and_structural_workflow.py`.

The next implementation step is to harden and expand these contracts into production modules. Do not treat prototype code as production-ready merely because its notebook cell passed.
