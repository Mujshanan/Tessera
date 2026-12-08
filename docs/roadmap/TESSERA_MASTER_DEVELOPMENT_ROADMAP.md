# Tessera Master Development Roadmap

**Status:** Active roadmap  
**Roadmap revision:** 2026-12-08  
**Purpose:** Preserve the full Tessera product direction while sequencing implementation around demonstrable engineering value.

## Product direction

Tessera is an engineering intelligence and assurance platform for coordinating complete, traceable engineering workflows across specialist applications. It is not an MCP replacement or merely a visual workflow editor.

The responsibility split is:

- **Tessera runtime:** workflow execution, typed interfaces, integration infrastructure and project orchestration.
- **Project templates:** reusable definitions of complete engineering workflows, including inputs, dependencies, checks and deliverables.
- **CAL (Controlled Assurance Layer):** execution governance, verification, evidence capture, explicit failure/abstention and approval boundaries.
- **Optimization engines:** exploration of alternatives within declared constraints.
- **Specialist engineering applications:** authoritative engineering calculations and production.
- **Engineer:** professional judgement, review and approval authority.

The versioned `.tessera` project store is intended to be the authoritative project record for engineering objects, revisions, workflow executions and evidence. MCP exposes selected Tessera capabilities; it is an integration interface, not the product's core runtime. Dify remains an optional upstream workflow-authoring/orchestration component, not the canonical runtime or project store.

Architect for the complete project lifecycle, but implement and validate one complete vertical workflow before expanding breadth.

## Near-term delivery gate

### M0 — Verified End-to-End Engineering Workflow

**Priority:** Immediate  
**Purpose:** Prove that the central Tessera architecture works in a real engineering workflow. This is a milestone within the original roadmap, not a replacement for it.

**Target demonstration**

A small structural-engineering workflow that can:

1. Receive and validate a defined model/input package.
2. Read or create the model through a specialist application or controlled adapter.
3. Execute the structural analysis.
4. Run independent checks that are not merely a relabeling of the solver output.
5. Capture inputs, application/version information, execution parameters, results, checks, warnings and evidence in a traceable project record.
6. Apply a controlled input/model revision.
7. Identify affected downstream tasks and invalidate stale results.
8. Re-execute only the affected workflow stages, while retaining revision history.
9. Present the resulting evidence and outstanding engineering decisions for engineer review and approval.

**Initial integration spike**

Use ETABS 22.5.0 as the first specialist-application integration target. Begin with a strictly read-only connection to an already-open instance. Inspect and record application version, model path, units and storeys. Do not modify the model during this first connection test. Use the native CSI API; do not base this proof of concept on the BHoM ETABS Toolkit, which is not compatible with the target 22.5.0 version.

**M0 work packages**

- **M0.1 — Prototype audit:** inspect the existing Dify/VS Code bridge and ETABS adapter prototypes; classify each capability as implemented, tested, partially implemented or not started. Re-run relevant checks rather than relying on historical results.
- **M0.2 — ETABS read-only connection:** establish and test the live connection contract, version detection, model identity, units and storey inspection; record failures safely.
- **M0.3 — Minimal project record:** define the minimum versioned project/object/revision/execution/evidence records needed for this workflow.
- **M0.4 — CAL execution contract:** implement explicit preconditions, execution status, independent verification outcome, evidence references, failure/abstention and engineer approval state.
- **M0.5 — First structural template:** define a small, reproducible structural workflow with declared inputs, solver operation, independent checks and outputs.
- **M0.6 — Revision propagation:** change one controlled input and demonstrate dependency-based invalidation, selective re-execution and preservation of the prior run/evidence.
- **M0.7 — Demonstration and audit:** run the workflow from input to revised, verified output; retain a reproducible test package and record limitations.

**M0 acceptance criteria**

M0 is complete only when all of the following are demonstrated and recorded:

- A clean, reproducible run from declared inputs to structural results.
- The specialist application and version are identified; the ETABS connection test is read-only.
- Input/model revisions and execution provenance are persisted and retrievable.
- Verification is distinguishable from solver execution and can reject or abstain.
- At least one independent check has its own stated method, inputs and result.
- A controlled revision invalidates every affected downstream result and does not silently reuse stale outputs.
- Unaffected work is retained where dependency evidence permits; affected work is re-executed.
- Previous revisions and evidence remain inspectable.
- An engineer-facing review/approval boundary is explicit.
- Automated tests and a human-readable demonstration report pass.
- Known limitations and unsupported cases are documented.

**M0 non-goals**

M0 does not require a complete architectural-to-BOQ platform, broad MEP automation, production-grade optimization, multi-user hosting, a full template marketplace, automatic professional approval, or complete replacement of commercial engineering applications. It must not claim code compliance or engineering safety beyond the checks actually implemented and validated.

## Master development sequence

M0 is the immediate proof gate. The following stages remain the original broader product direction and proceed in dependency order; they are not discarded.

### Stage 1 — Platform foundation

- Stabilize the runtime boundary and typed node/port contracts.
- Establish the versioned `.tessera` project store and migration strategy.
- Define canonical engineering objects, revisions, provenance and evidence references.
- Establish deterministic execution semantics, error handling and reproducibility.
- Keep UI, API, MCP and orchestration adapters outside the core execution authority.

**Exit condition:** core project and execution contracts can be tested independently of the UI and any one external application.

### Stage 2 — Workflow authoring and orchestration

- Develop the visual graph editor and schema-driven node inspector.
- Support typed inputs/outputs, dependencies, validation and execution state.
- Integrate Dify as an optional authoring/orchestration layer where useful.
- Expose selected operations through API and MCP without creating competing sources of truth.

**Exit condition:** an engineer can author, inspect and execute a validated workflow through the supported interfaces.

### Stage 3 — CAL and engineering assurance

- Formalize gate, verification, abstention and approval semantics.
- Separate solver results from independent checks.
- Preserve evidence, assumptions, versions, warnings and failure reasons.
- Add audit views and reproducible execution records.

**Exit condition:** each workflow run has a traceable assurance record, and failed or incomplete checks cannot be represented as approved.

### Stage 4 — Application and data integrations

- Expand specialist-application adapters, beginning with validated high-value integrations.
- Develop IFC, DXF and other data-exchange adapters as bounded interfaces.
- Add import/export validation and round-trip tests where applicable.
- Treat external application outputs as sourced data with explicit provenance.

**Exit condition:** integrations are contract-tested, version-aware and do not bypass CAL or the project record.

### Stage 5 — Engineering templates and project lifecycle

- Build reusable structural templates first, then expand to architectural, MEP and multidisciplinary workflows.
- Connect calculations, drawings, quantities/BoQ, reports and schedules through explicit dependencies.
- Support project-wide change-impact analysis and controlled regeneration of affected deliverables.
- Establish a governed template/data library with versioning and validation.

**Exit condition:** at least one real project can be managed across multiple linked engineering deliverables with traceable revisions.

### Stage 6 — Optimization and decision support

- Add optimization engines as replaceable services behind declared interfaces.
- Use open-source/headless engines where appropriate for exploration.
- Enforce engineering constraints and independent verification before presenting candidates.
- Report trade-offs, assumptions, feasibility and unresolved checks; preserve engineer authority.

**Exit condition:** candidate alternatives are reproducible and independently checked before engineering acceptance.

### Stage 7 — Production and commercial readiness

- Add managed hosting, multi-project operation, permissions and collaboration.
- Harden security, backups, migrations, observability and operational recovery.
- Package premium templates, integrations, onboarding and support.
- Run real pilot projects and measure time, rework, traceability and quality outcomes.

**Exit condition:** a pilot customer can use Tessera on a real project with documented operational controls and measurable value.

## Development rules

1. **Architect broadly; validate vertically.** Keep the full product architecture in view, but prove complete workflows before multiplying features.
2. **Evidence before status claims.** Mark work as implemented, tested, partially implemented or not started. A passing contract test is not proof of a live application integration.
3. **No stale-result reuse.** Any revision must trigger explicit dependency and validity checks.
4. **Verification is independent.** Solver execution and assurance outcomes must remain separate.
5. **Fail visibly.** Missing inputs, unsupported versions, failed checks and uncertain states must produce explicit failure or abstention, never silent approval.
6. **Preserve engineer authority.** Tessera can automate and verify declared operations; it does not assume professional responsibility or approve engineering work autonomously.
7. **Do not overbuild integrations.** Prioritize adapters by demonstrated workflow value and testability.
8. **Measure the pilot.** Compare baseline and Tessera-assisted workflows using recorded evidence, not assumed productivity gains.

## Current recorded starting point (2026-12-08)

The repository contains prototype branches for the Dify/VS Code bridge and ETABS v22 Python adapter, plus a separate CAL truss proof of concept. These are prototypes, not evidence that M0 has passed. The first action under M0 is an audit and fresh test of the current branch contents, followed by the read-only ETABS connection test.

- `prototype/dify-fork-etabs-poc`
- `prototype/dify-vscode-numpy-bridge`
- `poc/cal-truss-001`

M0 remains **not yet demonstrated end-to-end** until its acceptance criteria are met.
