# Repository Consolidation Plan — 14 December 2026

**Baseline reviewed:** `main` at `7914f709bcaa877758dc47c6371debb110b69892`.
**Consolidation implementation:** [PR #60](https://github.com/Mujshanan/Tessera/pull/60), branch `integration/vision-consolidation-001`.
**Scope:** consolidate the existing prototype branches into the agreed Tessera architecture without treating open PRs as integrated code.

## 1. Consolidation rules

1. `main` is the integration baseline. A branch or PR is not part of the product until its changes are reviewed, tested at the exact head SHA and merged.
2. One canonical contract owns each concept. Do not retain competing graph schemas, Structural IRs, project lifecycle models or CAL adapters as parallel sources of truth.
3. Keep Tessera-owned engineering contracts and execution orchestration independent of editor, agent framework and solver vendors.
4. Prefer small dependency-ordered vertical slices over merging large historical PR stacks.
5. Preserve bounded engineering prototypes as separate domain modules/adapters; do not promote them to universal platform capabilities.
6. A successful process exit, a numerical comparison, a CAL PASS, an engineer approval and a construction release are distinct claims and states.
7. Do not claim sandboxing, durable recovery, distributed execution, complete TCEM, or production code compliance until implemented and tested.

## 2. Baseline findings

The current `main` baseline contains the M1–M3 workflow foundation, project/versioning and evidence code, a prototype in-process `WorkflowEngine`, OpenSeesPy adapters, independent truss stiffness reference and CAL sidecar client.

The earlier PR set contains substantial useful work, but is highly branched:
- the graph/runtime work exists in multiple incompatible generations;
- the agent prototype is built on the graph-runtime branch and uses a synthetic truss context rather than loading a verified project Revision;
- multiple Structural IR/IFC proposals overlap;
- project lifecycle and approval proposals are not yet reconciled with the agreed TCEM/Revision model;
- several code-specific engineering prototypes are stacked on one another and should remain independently scoped.

## 3. PR disposition

| PR(s) | Existing scope | Consolidation decision |
|---|---|---|
| #19, #27, #28 | Competing canonical graph contracts and runtimes | Supersede their parallel branches with the rebased graph 0.2 implementation in PR #60. Preserve useful tests and semantics; do not merge these branches separately. |
| #29 | First AI agent and truss skill | Defer. Rework the skill so it loads an exact authorized project Revision and its immutable input snapshot. Do not let planner-supplied fields synthesize or replace project engineering state. |
| #22, #23 | CAL assurance context and adapter binding/release modes | Reconcile with the canonical graph admission protocol and the pinned MovingSpace CAL sidecar. Keep CAL external and independently versioned. |
| #24, #25 | Broad CAL/IFC IR integration and detached approval | Do not merge wholesale. Split the reusable Structural IR, provenance, execution authorization and detached human-approval contracts; keep identity/signature infrastructure explicitly unconfigured until a trusted provider exists. |
| #16, #18 | Vertical-slice acceptance and productivity benchmark | Retain as acceptance/measurement material. Update to the final graph/runtime and CAL contracts; keep benchmark telemetry separate from production engineering state. |
| #6, #8, #9 | Embedded Dify platform, importer and node catalog | Do not adopt embedded Dify as Tessera's editor/runtime. Keep importer/catalog concepts as optional editor adapters only. LFX remains the candidate visual-editor foundation; Tessera owns canonical graph semantics and execution. |
| #38 | Project lifecycle API and records | Rework against the agreed Project → immutable Revision → Execution → Evidence → Approval model and TCEM. The current PR is non-mergeable and should not become a competing project store. |
| #41, #43, #44 | Minimal Structural IR, physical/analytical mapping and IFC geometry metadata | Candidate sequence for the first TCEM/IFC domain slice: select one canonical IR, then add mapping and geometry metadata. Validate source provenance and unknown/unsupported geometry handling before execution integration. |
| #15, #17, #48 | Design basis, candidate governance and template variant routing | Retain as separate contract candidates. Reconcile schema ownership, hard constraints, assumptions and policy gates before integrating them with the decision engine. |
| #13, #49, #51–#58 | AISC steel checks, W-column/W-beam work, OpenSees force capture, continuous moment recovery and catalog ingestion | Keep as bounded engineering vertical slices and code/solver adapters. Merge only in dependency order after independent reference, clause scope, source catalog integrity and CAL evidence are verified. Do not make these the platform core. |
| #46, #47 | RC column contract and ACI 318 scope | Keep separate from the steel/truss vertical slice. Review their overlapping RC scopes and choose one canonical input/verification contract before merging either stack. |
| #1 | Early CAL-TRUSS scaffold | Treat as historical specification/acceptance reference; do not create a second production path. |
| #26 | Earlier repository consolidation note | Superseded by this dated disposition and PR #60. |

This table is a triage decision, not a claim that any listed PR has been merged or that its CI currently passes.

## 4. Canonical ownership target

| Concern | Canonical owner |
|---|---|
| Project and immutable Revision state | Tessera project/domain services, backed by PostgreSQL or the current transactional store during the prototype |
| Engineering representations and identity | TCEM domain contracts; Structural IR is a bounded initial representation, not a substitute for all TCEM domains |
| Workflow definition | Tessera canonical graph contract |
| Visual authoring | Replaceable editor adapter (LFX candidate); layout metadata is not engineering semantics |
| Components and executable implementations | Tessera host-owned, versioned registry and component contracts |
| Workflow execution | Tessera Runtime compiled to a replaceable execution backend |
| Agent reasoning and routing | Agent adapter/runtime; never the canonical project or evidence store |
| Numerical calculation | Specialist solvers and independent reference implementations |
| Assurance | External CAL sidecar with pinned protocol/version and hash-bound evidence |
| Human authority | Detached, attributable approval/release records enforced by backend policy |

## 5. Ordered implementation programme

### P0 — Canonical graph foundation
- Complete PR #60 review and exact-head CI.
- Keep graph schema 0.2 as the single graph contract.
- Validate cache scopes, revision binding, CAL admission/verification binding and registered implementation resolution.
- Record the current in-process and non-sandbox limitations.

### P1 — Project-bound structural vertical slice
- Reconcile the existing production truss workflow with GraphRuntime 0.2.
- Load an exact immutable Project Revision snapshot; do not rebuild project state from agent/planner arguments.
- Run production solver and independent reference from the same declared inputs.
- Bind results, execution record and CAL evidence to the same project/revision/graph/input hashes.
- Keep engineer approval separate.

### P2 — Canonical engineering model and lifecycle
- Select the Structural IR/TCEM subset for the first supported truss domain.
- Resolve stable IDs, source provenance, units, coordinate frames, physical-to-analytical mapping and assumptions.
- Implement immutable Revision creation and dependency-aware stale-result invalidation.
- Reconcile PR #38 only after these contracts are explicit.

### P3 — CAL and governance
- Align graph admission with the external CAL protocol.
- Require fail-closed behavior on unavailable, mismatched, stale or unsupported assurance.
- Add detached human approval only after trusted identity, key authorization, signature verification and revocation are configured.

### P4 — Controlled agent assistance
- Rework PR #29 to load authorized project context and create typed execution plans.
- Begin with Engineering Supervisor, Analysis Diagnosis and Documentation roles.
- Keep model output untrusted; policy enforcement belongs to the backend.
- Add LangGraph only as a replaceable coordination adapter after the project-bound workflow is stable.

### P5 — Editor, templates and delivery
- Add the LFX-based authoring UI over the canonical graph API.
- Keep Dify as an optional import/integration adapter, not a platform dependency.
- Build Component/Template/Project factories and deliverables on the stabilized contracts.

### P6 — Domain expansion
- Add IFC mapping, steel/RC design packs, optimization, fabrication and commercial-software adapters as separately qualified vertical slices.
- Require independent references, negative cases, explicit code-clause scope and CAL evidence for each engineering claim.

## 6. PR #60 acceptance gate

PR #60 is not ready to merge until:
- Python 3.12 and 3.13 test jobs pass on the exact head commit;
- IFC-enabled regression job passes;
- graph revision mismatch blocks before node execution;
- run-scoped cache does not reuse outputs across different runs;
- shared cache reuse is bound to identical declared inputs and implementation fingerprints;
- nondeterministic implementations cannot use reusable shared cache;
- required CAL admission blocks before execution when unavailable;
- CAL PASS is accepted only with matching admission, graph, run, output hash and closure/ledger response;
- the docs accurately state that current WorkflowEngine is in-process and lacks durable scheduling/recovery and worker isolation.

Only after this gate should the canonical graph foundation be considered integrated. All later PRs must build on it rather than reintroducing alternate graph or runtime implementations.
