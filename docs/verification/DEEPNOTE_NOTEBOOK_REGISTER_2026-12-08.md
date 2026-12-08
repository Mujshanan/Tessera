# Deepnote notebook source and experiment register

**Notebook:** `6f4aa6f728f14b36ba5a9a392a3467a6`  
**Project:** CAL-VILLA-QUANTITY-001 — Revision and Evidence Demo  
**Project ID:** `cad336a7-550e-4e3a-a366-d3f030263533`  
**Workspace:** https://deepnote.com/workspace/data-analysis-f960-9f60727a-abd3-4352-8c55-d43ec3a60b5c/project/CAL-VILLA-QUANTITY-001-Revision-and-Evidence-Demo-cad336a7-550e-4e3a-a366-d3f030263533

This register separates product source, archived prototypes, executable evidence and benchmark-specific research cells. Notebook outputs are historical evidence; version-controlled source and pytest/CI runs are the reproducibility authority for the consolidated core.

## Core/prototype source mapping

| Notebook block | Original experiment | Repository destination / disposition |
|---|---|---|
| 1 | CAL quantity engine v0.1 | `prototypes/cal_quantity_engine_v0_1.py`; isolated-prism synthetic scope |
| 2 | CAL evidence hash correction | `prototypes/cal_evidence_integrity_correction_v0_1.py`; current primitive in `src/tessera_core/assurance.py` |
| 4 | CAL adversarial tests | `prototypes/cal_adversarial_tests_v0_1.py`; current tests under `tests/` |
| 5 | IfcOpenShell environment feasibility check | Research-only; no IFC implementation resulted |
| 6 | PEG v0.1 | `prototypes/peg_v0_1.py`; extracted foundation `src/tessera_core/peg.py` |
| 7 | Parametric engine v0.1 | `prototypes/parametric_engine_v0_1.py`; extracted foundation `src/tessera_core/parameters.py` |
| 8 | Parameter → PEG vertical slice v0.2 | `prototypes/parameter_peg_vertical_slice_v0_2.py`; contracts tested in `tests/test_core_foundations.py` |
| 9 | Workflow engine v0.1 | `prototypes/workflow_engine_v0_1.py`; superseded by v0.2 |
| 10 | Workflow engine v0.2 | `prototypes/workflow_engine_v0_2.py`; extracted foundation `src/tessera_core/workflow.py` |
| 13 | OpenSeesPy cantilever spike | `prototypes/opensees_cantilever_spike_v0_1.py`; reusable adapter `src/tessera_adapters/opensees_cantilever.py` |
| 15 | OpenSeesPy 3-bar truss spike | `prototypes/opensees_truss_spike_v0_2.py`; reusable adapter `src/tessera_adapters/opensees_truss.py` |
| 18 | Structural workflow v0.3 notebook-coupled integration | `prototypes/structural_workflow_v0_3_notebook_coupled.py` retained for provenance; repeatable replacement in `tests/test_assurance_and_structural_workflow.py` |
| 42–44 | Milestone 1 smoke test, package test runner and diagnostics | Execution/control cells, not product source |

## Benchmark-only notebook section

Blocks 20–41 contain BENCHMARK-001 research and data handling for Avila et al. (2025): source transcription, A–D geometry, published target arithmetic, Mendeley V2 archive retrieval, prompt/workbook extraction, Prism inspection, and A–H result discrepancy analysis.

These cells remain in Deepnote because they are benchmark-specific research and data-inspection workflows, not Tessera runtime modules. The original Mendeley V2 archive and extracted workbook/prompt files remain associated with the Deepnote project. The Case C drift discrepancy must remain visible in the benchmark discrepancy register; do not silently overwrite source values.

## Remaining audit rule

Before declaring Milestone 1 fully closed, inspect any newly added notebook cells and ensure each unique reusable source artifact is either:
1. promoted into `src/` with tests,
2. archived under `prototypes/`, or
3. explicitly classified as research/evidence-only here.

Do not copy raw benchmark datasets into the runtime package. Preserve source provenance and the dataset's licensing conditions separately.
