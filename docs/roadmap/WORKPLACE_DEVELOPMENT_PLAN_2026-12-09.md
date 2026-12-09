# Tessera — Completed End-to-End Structural Workplace Development Plan

**Status:** Proposed extension to [`docs/roadmap/DETAILED_DEVELOPMENT_PLAN_2026-12-09.md`](https://github.com/Mujshanan/Tessera/blob/main/docs/roadmap/DETAILED_DEVELOPMENT_PLAN_2026-12-09.md)  
**Target:** Evolve Tessera from its M1–M3 2D truss baseline into a governed **Grasshopper + Speckle + OpenIFC** end-to-end structural engineering workplace while preserving deterministic calculation, `CAL` verification, and engineer approval authority.

---

## 1. Strategic Positioning & Core Boundaries

Tessera does **not** reimplement Rhino/Grasshopper's NURBS kernel or Speckle's full server/plugin ecosystem. Instead, it combines three open layers around Tessera's existing governed core:

| Capability | Analogous Tool | Tessera Component & Owner |
|---|---|---|
| Parametric DAG & live regeneration | Grasshopper | `tessera_core` (`parameters.py`, `peg.py`, `workflow.py`) exposed as typed JSON-schema nodes |
| OpenBIM import/export & physical↔analytical mapping | OpenIFC | `IfcOpenShell` adapter + physical-to-analytical idealization & loss ledger |
| Multi-app transport & 3D object streaming | Speckle | Optional `specklepy` + live ETABS COM adapters feeding Tessera's SQLite store |
| Immutable revisions, diffs & stale-result blocking | Git / Speckle commits | `tessera_core/versioning.py` (authoritative local `.tessera` SQLite project store) |
| Independent verification & release gating | — *(Tessera differentiator)* | `tessera_core/assurance.py` + `tessera_adapters/cal_engine.py` |
| Unified visual workspace | GH Canvas + Dify UI + Speckle | Lightweight local web app (`@xyflow/react` + `Zustand` + `CodeMirror 6` + `Three.js`) over FastAPI |
| Independent assurance kernel *(extract)* | — *(Tessera differentiator)* | `CAL` extracted from `MovingSpace` commit history into its own licensed repo; `MovingSpace` remains separate research |

> **Architectural Rule:** Neither the UI, Speckle, nor AI agents hold authoritative engineering state. All geometry, analytical models, solver results, code checks, and `CAL` verdicts resolve through immutable revisions in `versioning.py`.

---

## 2. Stabilize First: Interlocking Existing Phases (B–F) with Workplace Phases (G1–G5)

Before expanding UI surface area, finish the immediate stabilization items from the existing plan so the workplace sits on solid 3D and code-checked foundations:

```mermaid
flowchart LR
    B["1. Audit & finish POC-03<br/>(AISC 360-22 + DesignBasis)"] --> G1["2. Canonical Model 0.2<br/>(3D Frames, Combos, Provenance)"]
    G1 --> C["3. Section Catalogue &<br/>Discrete Selection"]
    G1 --> G2["4. OpenIFC Slice (M4)<br/>(IfcOpenShell + Idealization)"]
    G2 --> G3["5. FastAPI Runtime +<br/>Speckle/ETABS Adapters"]
    G3 --> G4["6. Thin-to-Full Web UI (M5)<br/>(Node Graph + 3D + Diffs + Report)"]
    G4 --> G5["7. Controlled AI Agents (M6)<br/>(Sandboxed + CAL Gates)"]
```

**Why this order:**
- Completing **G1 (Canonical 3D Model `0.2`)** and **G2 (OpenIFC M4)** before **G4 (UI)** prevents throwing away a 2D-truss-only UI.
- Once **G3 (FastAPI)** + **G2 (IFC)** work headlessly, the **G4 UI** immediately renders real 3D building frames, IFC `GlobalId` mappings, and revision diffs.

---

## 3. Detailed Execution Phases (Expanding Phase G)

### Phase G1 — Canonical Structural Model `0.2` (3D Frames, Load Cases & Provenance)

**Goal:** Upgrade `src/tessera_core/structural_model.py` from `TrussModel2D` (`0.1`) to a 3D structural frame schema without breaking existing `0.1` benchmarks.

**Scope:**
- Keep `TrussModel2D` (`schema_version="0.1"`) intact so all 38 existing tests remain green.
- Add `StructuralModel3D` (`schema_version="0.2"`):
  - `Node3D(id, x_m, y_m, z_m)`
  - `FrameMaterial(id, youngs_modulus_pa, shear_modulus_pa, density_kg_m3, fy_pa, fu_pa)`
  - `FrameSection(id, shape_family, area_m2, ix_m4, iy_m4, iz_m4, sx_m3, sy_m3, zx_m3, zy_m3, j_m4, catalogue_ref)`
  - `FrameMember3D(id, start_node, end_node, material_id, section_id, roll_angle_rad, releases_i, releases_j, offset_i_m, offset_j_m)`
  - `Support3D(node_id, dx, dy, dz, rx, ry, rz)`
  - `LoadCase(id, category, nodal_loads, member_distributed_loads)` and `LoadCombination(id, method, factors)`
  - `SourceProvenance(source_system, external_id, mapping_rule, assumptions)` linking any node/member to an `IfcGlobalId`, `speckle_id`, or `peg` node ID.
- Extend `opensees_truss` pattern to a `tessera_adapters/opensees_frame3d.py` adapter (`elasticBeamColumn` / releases) plus an independent NumPy/SciPy 3D direct-stiffness reference solver for small benchmarks.

**Exit Gate:**
- Validated 3D portal frame and 2-story braced frame benchmarks pass OpenSeesPy vs. independent 3D direct-stiffness checks within declared tolerances.
- Deterministic SHA-256 fingerprinting and `versioning.py` semantic diffs work on `0.2` models.
- Unsupported features (e.g., shells, nonlinear hinges, dynamic modes) raise explicit rejection errors.

---

### Phase G2 — OpenIFC Interoperability & Physical-to-Analytical Bridge (M4)

**Goal:** Import/export real IFC models (`IfcOpenShell`) with full identity tracking and explicit reporting of physical-to-analytical assumptions and information loss.

**Scope:**
- Add `ifcopenshell` as a declared optional extra (`[project.optional-dependencies] ifc = [...]`).
- Implement `src/tessera_adapters/ifc_adapter.py` with two explicit ingestion paths:
  1. **Direct analytical IFC:** Read/write `IfcStructuralAnalysisModel` (`IfcStructuralCurveMember`, `IfcStructuralPointConnection`, `IfcStructuralLoadGroup`, `IfcBoundaryNodeCondition`).
  2. **Physical BIM idealization:** Extract `IfcBeam`, `IfcColumn`, `IfcMember` + profile/material metadata (`IfcProfileDef`, `IfcMaterial`) → extract centroidal axes, snap endpoints within an explicit `snap_tolerance_m`, merge coincident nodes, and generate `StructuralModel3D` (`0.2`).
- **Fail-visibly Mapping Report (`MappingLedger`):**
  - Every imported model produces a structured report listing: mapped elements (`IfcGlobalId` → `member_id`), snapped/adjusted joint offsets (in mm), unmapped elements (e.g., `IfcSlab`, `IfcWall`, curved beams not yet supported in `0.2`), and missing material/section properties.
  - Missing properties are **never** silently defaulted to steel or unit areas; the import marks the model `INCOMPLETE` or `ABSTAIN` until resolved by the engineer or parametric rule.
- **IFC Revision Diff & Ownership:** Compare two IFC snapshots in `versioning.py` by `IfcGlobalId` and analytical fingerprint, classifying `ADDED`, `REMOVED`, `GEOMETRY_MODIFIED`, `SECTION_MODIFIED`, and `AMBIGUOUS`, with optional Information Delivery Specification (IDS) pre-validation.

**Exit Gate:**
- Real multi-bay 3D steel frame `.ifc` fixture imports into `StructuralModel3D` (`0.2`), solves in OpenSeesPy, exports back to `IfcStructuralAnalysisModel`, and detects deliberate member/section edits across two IFC revisions without silent data loss.

---

### Phase G3 — Headless Parametric Runtime API & BIM/Solver Connectors

**Goal:** Turn `parameters.py` + `peg.py` + `workflow.py` into a live, inspectable DAG service ("headless Grasshopper") and add transport adapters for Speckle and live ETABS.

**Scope:**
1. **Local Runtime API (`src/tessera_server/` via FastAPI):**
   - Expose read/write endpoints for projects, branches, revisions, and semantic diffs (`versioning.py`).
   - Expose **PEG Node Registry**: each parametric generator, IFC importer, solver, code checker, and optimizer node publishes a JSON schema of typed input/output ports (with SI units).
   - **Inspectable & Editable Python Node Contract:**
     - *Verified Core Nodes (`CORE_VERIFIED`):* Expose read-only Python source (`inspect.getsource()` + package/commit hash) via `GET /nodes/{id}/source` so engineers can audit equations directly, plus a *"Fork to Custom Script"* action.
     - *Custom Script Nodes (`CUSTOM_SCRIPT`):* Store user-authored Python bodies inside the PEG revision in `versioning.py`. Hash `sha256(code)` into the dependency key so any edit marks downstream nodes `STALE`. Execute inside an isolated subprocess with AST import allow-listing (`math`, `numpy`, `tessera_core.structural_model`), timeouts, and captured `stdout`/tracebacks—never `exec()` in the FastAPI process.
   - Expose WebSocket/SSE stream for DAG re-evaluation progress, stale-node invalidation, solver logs, and `CAL` admission/verification states.
   - Generate lightweight **render payloads** (analytical line/node buffers, deformed mesh displacements, utilization ratios, and bounding boxes) so the frontend stays thin.
2. **Speckle Transport Adapter (`[speckle]` extra via `specklepy`):**
   - Pull/push Speckle commits (`Objects.Structural` / `Base` objects) into/from `StructuralModel3D` (`0.2`) with the same `MappingLedger` loss-detection pattern used for IFC and **field-level ownership rules** (so structural profile updates never clobber upstream architectural levels/grids).
   - Tessera SQLite remains the authoritative project record; Speckle acts as a fast parameter/object conduit (Revit, Rhino/Grasshopper, Tekla) while OpenIFC serves archival milestone handoffs.
3. **Live ETABS Adapter (Phase F continuation):**
   - Upgrade `etabs_readonly.py` with an optional Windows COM bridge (`comtypes`) gated behind disposable-copy safety checks and read-back verification against `StructuralModel3D` (`0.2`).

**Exit Gate:**
- Changing a bay span or column section via API invalidates downstream PEG nodes, updates the `StructuralModel3D` revision, re-runs OpenSeesPy + `CAL` checks, and streams updated geometry/results in `< 2s` for benchmark frames.
- Speckle and ETABS round-trip adapters pass contract + mapping-loss tests.

---

### Phase G4 — Unified Structural Workplace UI (M5 — Thin-to-Full)

**Goal:** Build a lightweight, local-first browser workspace uniting the parametric node graph, 3D viewer, revision/CAL dashboard, and calculation report over one shared FastAPI + SQLite state.

**Stack (sized for 8 GB RAM / Windows i5 — adopts Dify's UI pattern, NOT Dify's server or `lfx`):**
- **Frontend:** Vite + React + TypeScript (`ui/` directory) with `Zustand` state management, `Tailwind CSS` / `shadcn/ui`, and `Zod` port/schema validation — runs in the browser against local FastAPI; **no full Dify fork, no `lfx`, no Electron, no Docker/Postgres/Redis**.
- **Node Canvas:** `@xyflow/react` (`xyflow`) bound directly to the PEG node registry as a reactive dataflow graph (not control-flow prompt chains).
- **In-Node Python Inspector/Editor:** **CodeMirror 6** (`@uiw/react-codemirror` + `@codemirror/lang-python` + `@codemirror/merge`) triggered on `onNodeDoubleClick` to audit `CORE_VERIFIED` code read-only, edit `CUSTOM_SCRIPT` nodes, or view side-by-side code diffs across revisions.
- **3D Viewport:** Three.js with instanced cylinder/box meshes for framing + line segments for analytical centerlines, supports, nodal loads, deformed shapes, and axial/bending/DCR color maps. (Add `web-ifc` / `@thatopen/components` only if full architectural IFC solids are needed in-browser, loaded on demand to protect RAM.)

**Four Synchronized Surfaces:**
1. **Parametric Node Canvas ("Grasshopper"):** Wire parameters → structural generators / custom Python script nodes / IFC imports → load combos → OpenSeesPy / ETABS → AISC checks → optimizer. Nodes show live status badges (`CACHED`, `STALE`, `RUNNING`, `VERIFIED`, `BLOCKED`) and provenance badges (`CORE_VERIFIED` vs. `CUSTOM_SCRIPT`). Double-clicking any node opens its Python code drawer.
2. **Dual 3D Viewport ("Speckle + OpenIFC"):** Toggle between Physical IFC geometry and Analytical wireframe; click any member to highlight its originating PEG node, `IfcGlobalId`, forces, and governing code check.
3. **Revision, Diff & Assurance Timeline:** Branch switcher, 3D visual diff (added = green, removed = red, modified = amber), `MappingLedger` warnings, and `CAL` ledger (`ADMIT` / `PASS` / `FAIL` / `ABSTAIN`).
4. **Calculation & Approval Package:** Inspect clause-by-clause AISC 360-22 checks, input fingerprints, solver versions, and engineer sign-off / PDF export (browser print-to-PDF or Typst/WeasyPrint headless generation).

**Exit Gate:**
- An engineer can open an `.ifc` or parametric frame in the browser, tweak a span or section in the node graph, inspect the 3D analytical model & deformed shape, compare two revisions, review `CAL` verification evidence, and export a revision-locked calculation report.

---

### Phase G5 — Controlled AI Operations & Production Hardening (M6)

**Goal:** Enable AI agents (via MCP and workspace chat) to operate approved Tessera workflows under strict `CAL` and human-approval boundaries.

**Scope:**
- **Agent Orchestrator (`LangGraph`):** Use `LangGraph` (with SQLite checkpointer and human-in-the-loop pause/resume gates) strictly for stateful, cyclic AI workflows *above* Tessera's deterministic FastAPI/MCP endpoints—never inside the `peg.py` parametric calculation graph.
- Expose Tessera workflows as **MCP tools** over the FastAPI/runtime layer (create branch, propose parameter sweep, run IFC mapping audit, inspect governing limit states, draft engineering summary).
- **Sandboxed script & surrogate proposals:** AI-generated custom Python node proposals (or any future ML/`MovingSpace` surrogate explorers) run inside the isolated `CUSTOM_SCRIPT` subprocess sandbox and act strictly as *proposals* that must pass full deterministic FEM + `CAL` verification before promotion.
- **Hard invariants:**
  - AI cannot modify `CAL` policies, override `FAIL`/`ABSTAIN` verdicts, or mark a revision `APPROVED`.
  - Every AI action records prompt/intent, agent ID, tool calls, and resulting revision ID in `versioning.py`.

**Exit Gate:**
- An AI agent can take a brief (e.g., *"Evaluate 3 bay-spacing alternatives on a branch, run AISC axial+flexural checks, and summarize governing members"*), leave `main` untouched, produce auditable `CAL`-verified evidence, and pause at an explicit engineer approval gate.

---

## 4. Resource & Workflow Guardrails (8 GB RAM / Windows / Intermittent Power)

Preserving Section 10 of `DETAILED_DEVELOPMENT_PLAN_2026-12-09.md`:
- **No Docker / Kubernetes** for local dev; run one Python `.venv` (`uvicorn`) + one Vite dev server (or built static bundle served directly by FastAPI to save ~300 MB RAM).
- **Offline resilience:** Maintain a local wheelhouse (`pip download -d .wheels ...`) and `npm` cache; checkpoint optimization & batch solver runs into SQLite WAL mode after each candidate so power drops never corrupt project history.
- **Large IFC memory cap:** Stream/parse IFC geometry in Python (`IfcOpenShell` iterator with low memory settings) and send simplified analytical/mesh buffers to Three.js rather than holding duplicate full B-reps in both Python and browser RAM.
- **Canonical `0.3` deferral:** Hold off on 2D/3D shell meshing (`IfcSlab`/`IfcWall`) until `0.2` frame workflows + IFC + thin UI are proven end-to-end.

---

## 5. Updated Actionable Work Queue (Next 10 Steps)

1. **Audit & resolve POC-03 (PR #13)** — verify CI, add clause-to-code matrix and independent AISC 360-22 hand-calc benchmarks, and introduce `DesignBasis`.
2. **Close `0.1` discrete selection** — implement section catalogue schema + discrete re-analysis loop (Phases C & D baseline for trusses).
3. **Specify & implement `StructuralModel3D` (`0.2`)** in `src/tessera_core/structural_model.py` (3D nodes, 6-DOF frames, load cases/combos, `SourceProvenance`).
4. **Build `opensees_frame3d.py` + independent 3D direct-stiffness verifier** and pass 3D frame benchmark tests.
5. **Prototype `ifc_adapter.py` (Phase G2 / M4)** with `IfcOpenShell` on one multi-bay 3D steel frame `.ifc` + `MappingLedger` loss report + IFC revision diff.
6. **Add `tessera_server` (FastAPI)** exposing `versioning.py`, `peg.py` node schemas, read-only/sandboxed Python node source endpoints, and SSE/WebSocket status streams.
7. **Build thin M5 Web UI spike (`ui/`)** — `@xyflow/react` node graph + CodeMirror 6 double-click Python drawer + `Zustand` + Three.js 3D frame/IFC viewer + revision/CAL status bar served statically from FastAPI.
8. **Integrate AISC frame checks (flexure + combined axial-flexure Chapter F/H)** into `0.2` workflow and visualize member DCR colors in the 3D viewport.
9. **Add `specklepy` (with field-level ownership) + live Windows ETABS COM adapters** behind read-back verification contracts.
10. **Layer `LangGraph` + MCP agent orchestration (M6)** on top of the stabilized, `CAL`-gated API (and extract `CAL` into its own standalone licensed repo).
