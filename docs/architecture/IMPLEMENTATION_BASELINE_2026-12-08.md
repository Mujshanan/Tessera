# Tessera implementation baseline — 2026-12-08

**Status:** Milestone 1 audit in progress  
**Repository branch:** `milestone-1/consolidation-baseline`  
**Deepnote project:** CAL-VILLA-QUANTITY-001 — Revision and Evidence Demo

## Executive finding

The existing work is real and useful, but it is split between two locations:

1. GitHub repository `Mujshanan/Tessera` contains the product roadmap and architecture documentation.
2. The Deepnote project contains the executable prototypes, structural adapter source files, test notebooks, benchmark datasets and generated evidence artifacts.

This branch begins consolidation by placing the reusable OpenSeesPy adapter source and archived prototype snapshots under version control, adding a package/dependency definition and introducing a clean test suite.

## Inventory and status

| Component | Existing artifact | Status | Important limitation |
|---|---|---|---|
| Parametric engine | Deepnote prototype v0.1; archived under `prototypes/` | Prototype implemented; historical cell passed | Simple rectangular member geometry; not a general parametric model engine |
| PEG | Deepnote prototype v0.1; archived under `prototypes/` | Prototype implemented; historical cell passed | In-memory graph; limited relation types and invalidation semantics |
| Parameter → PEG slice | Deepnote v0.2; archived under `prototypes/` | Prototype implemented; historical cell passed | Geometry-only; downstream solver/check/document nodes were placeholders |
| Workflow engine | Deepnote v0.1/v0.2; v0.2 archived under `prototypes/` | Prototype implemented; historical synthetic tests passed | In-memory SQLite in the test; no durable/concurrent production store |
| OpenSeesPy cantilever | `src/tessera_adapters/opensees_cantilever.py` | Source module exists; historical benchmark passed | One linear-elastic Euler–Bernoulli cantilever fixture |
| OpenSeesPy truss | `src/tessera_adapters/opensees_truss.py` | Source module exists; historical benchmark passed | Linear-elastic 2D pin-jointed truss only |
| Structural workflow v0.3 | Deepnote notebook block and verification record | Historical integrated execution passed | Synthetic 3-member truss; notebook-defined workflow engine; not a production runtime |
| CAL quantity workflow | Deepnote notebook and JSON/Markdown artifacts | Historical regression suite passed | Synthetic isolated-prism quantities; not IFC quantity takeoff |
| IFC integration | Feasibility spike only | Not implemented | IfcOpenShell was not installed in the recorded spike |
| Versioned project store | Architecture specification | Not implemented | No durable canonical project/revision store |
| Dashboard / node editor / 3D / PDF UI | Product architecture and roadmap | Not implemented | No unified user interface in this repository baseline |

## Fresh reproducibility finding

A clean selected-block execution in Deepnote failed before the solver tests started:

`ModuleNotFoundError: No module named 'openseespy'`

The notebook contains a separate historical `%pip install openseespy` cell. The failure shows that the active runtime does not guarantee that dependency before importing the saved adapters. The baseline is therefore **not yet reproducible from a clean kernel**.

The next test run explicitly executes the dependency-install cell followed by the adapter regression cell. A passing result must be recorded before this audit can mark the adapter test gate as passed.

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
