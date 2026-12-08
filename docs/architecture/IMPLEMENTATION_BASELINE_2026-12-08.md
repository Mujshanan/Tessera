# Tessera implementation baseline — 2026-12-08

**Status:** Milestone 1 consolidation baseline established; full milestone remains in progress  
**Repository branch:** `milestone-1/consolidation-baseline`  
**Deepnote project:** CAL-VILLA-QUANTITY-001 — Revision and Evidence Demo

## Executive finding

The existing work is real and useful, but it is split between two locations:

1. GitHub repository `Mujshanan/Tessera` contains the product roadmap and architecture documentation.
2. The Deepnote project contains the executable prototypes, structural adapter source files, test notebooks, benchmark datasets and generated evidence artifacts.

This branch has placed the reusable OpenSeesPy adapter source and archived prototype snapshots under version control, added a package/dependency definition, introduced a clean pytest suite and added GitHub Actions CI.

## Inventory and status

| Component | Existing artifact | Status | Important limitation |
|---|---|---|---|
| Parametric engine | `src/tessera_core/parameters.py`; archived v0.1 snapshot under `prototypes/` | Extracted module and tests pass | Simple typed parameter snapshots and rectangular member geometry; not a general parametric model engine |
| PEG | `src/tessera_core/peg.py`; archived v0.1 snapshot under `prototypes/` | Extracted module and tests pass | In-memory graph; limited relation types and invalidation semantics |
| Parameter → PEG slice | Deepnote v0.2; archived under `prototypes/` | Prototype implemented; historical cell passed | Geometry-only; downstream solver/check/document nodes were placeholders |
| Workflow engine | `src/tessera_core/workflow.py`; archived v0.2 snapshot under `prototypes/` | Extracted module and cache/invalidation tests pass | In-memory SQLite ledger by default; no durable/concurrent production store |
| OpenSeesPy cantilever | `src/tessera_adapters/opensees_cantilever.py` | Source module exists; historical benchmark passed | One linear-elastic Euler–Bernoulli cantilever fixture |
| OpenSeesPy truss | `src/tessera_adapters/opensees_truss.py` | Source module exists; historical benchmark passed | Linear-elastic 2D pin-jointed truss only |
| CAL assurance | `src/tessera_core/assurance.py` | Numerical reconciliation, evidence-integrity and audit-chain tests pass | Bounded numerical comparison only; no design-code rules, cryptographic signatures or durable evidence store |\n| Structural workflow v0.3 | Deepnote notebook block and verification record; new pytest integration in `tests/test_assurance_and_structural_workflow.py` | Fresh 13-test suite includes solver → reference → CAL → evidence → report, revision invalidation and fail-closed test | Synthetic 3-member truss; not a production runtime |
| CAL quantity workflow | Deepnote notebook and JSON/Markdown artifacts | Historical regression suite passed | Synthetic isolated-prism quantities; not IFC quantity takeoff |
| IFC integration | Feasibility spike only | Not implemented | IfcOpenShell was not installed in the recorded spike |
| Versioned project store | Architecture specification | Not implemented | No durable canonical project/revision store |
| Dashboard / node editor / 3D / PDF UI | Product architecture and roadmap | Not implemented | No unified user interface in this repository baseline |

## Fresh reproducibility findings

1. A clean Deepnote kernel initially failed to import OpenSeesPy because the dependency had only been installed by a separate historical notebook cell. The dependency is now declared in `pyproject.toml` and the repository CI installs the package before testing.
2. The first smoke-test harness cloned a model through JSON, converting integer node identifiers into strings. That made the connectivity validator fail before the intended zero-area test. The harness was corrected to use `copy.deepcopy`; no adapter code change was needed.
3. The first GitHub Actions matrix included Python 3.11. OpenSeesPy 3.8.0.0 requires Python >=3.12, so the 3.11 job failed during dependency resolution. The declared minimum and CI matrix were corrected to Python 3.12 and 3.13.

## Fresh test outcomes

- Deepnote fresh adapter smoke/regression run `eb7486c4-2088-40d0-847e-d00e9dd8cb61`: PASS (cantilever analytical comparison, truss independent direct-stiffness comparison, zero-area rejection).
- Deepnote package installation and pytest run `3f76dadb-1ffc-4b98-8105-c338b39d4de7`: **3 passed**.
- GitHub Actions run after the Python-version correction: pending final inspection at the time this document was prepared.

## Consolidation decisions

- GitHub is the source of truth for versioned source code, tests, architecture and release records.
- Deepnote remains an execution and benchmark environment; it is not the only place where executable source exists.
- `src/tessera_adapters/` holds importable specialist adapters.
- `prototypes/` holds historical prototype snapshots until refactoring is justified.
- `tests/` holds repeatable automated tests.
- `docs/` holds architecture, verification records, decisions and limitations.
- Notebook outputs are evidence of a particular run, not substitutes for version-controlled tests.

## Known technical debt

1. The parametric, PEG and workflow prototypes need extraction into clean package modules with no demo side effects at import time.
2. The workflow ledger is in-memory in the prototype; persistence, transactions, concurrency, locking and crash recovery are unproven.
3. Adapter environment fingerprints need to include actual OpenSeesPy, Python, NumPy, adapter and configuration versions.
4. The truss reference and solver share idealised modelling assumptions; numerical agreement does not validate physical modelling assumptions.
5. The cantilever adapter validates only its narrow benchmark and currently checks positive finite inputs incompletely for NaN (to be hardened).
6. The CAL quantity prototype uses synthetic isolated prisms and must not be represented as an IFC QTO engine.
7. The structural workflow v0.3 is still notebook-coupled; it must be extracted into a repeatable test using package modules.
8. There is no production canonical project store, version-control subsystem, API service, dashboard, node editor, Three.js viewer or PDF issue-management interface yet.

## Milestone 1 exit criteria

- [ ] All reusable source artifacts are versioned in this repository.
- [ ] Prototype snapshots are clearly separated from production package code.
- [ ] Dependencies are declared and reproducible in a clean environment.
- [ ] Adapter regression tests pass from a fresh environment.
- [ ] Historical prototype results and limitations are recorded.
- [ ] Repository structure and module boundaries are documented.
- [ ] No notebook-only source remains undocumented.
