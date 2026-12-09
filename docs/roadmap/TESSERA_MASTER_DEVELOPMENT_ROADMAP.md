# Tessera Master Development Roadmap

**Status:** Active roadmap  
**Roadmap revision:** 2026-12-09  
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

## Approved active development sequence

**This sequence is the current execution authority, approved 2026-12-08.** It supersedes the earlier ordering that placed the ETABS read-only spike ahead of repository consolidation. The broader product vision below remains intact.

1. **M1 — Consolidate existing foundations.** Establish one coherent repository, extract reusable parameter/PEG/workflow/CAL and adapter code, declare dependencies, preserve prototypes separately, and create repeatable regression tests.
2. **M2 — Engineering version control.** Implement immutable project snapshots, branches for alternatives, semantic model diffs, execution history, evidence-to-version links, restore/compare, and stale-result protection.
3. **M3 — Integrated structural production workflow.** Connect parameterisation → canonical/analytical model → solver → independent CAL checks → quantities → report. Demonstrate revision propagation and selective reruns on one fully specified structural project.
4. **M4 — IFC interoperability.** Add real IFC import/export, identity preservation, physical-to-analytical mapping, information-loss detection and revision comparison.
5. **M5 — Unified engineering workspace.** Build the operations dashboard, visual node editor, Three.js viewer and PDF/documentation environment over one shared project state.
6. **M6 — Controlled AI operations.** Introduce agents to operate the established infrastructure, with sandboxed code generation, explicit permissions, CAL gates and engineer approval boundaries.

The full lifecycle, template library, optimisation, cost/change control, additional disciplines, commercial deployment and maintenance workflows remain the product backlog. They are not discarded; they are promoted when the six active milestones establish their dependencies.

### Current milestone status — 2026-12-09

| Milestone | Status | Evidence and boundary |
|---|---|---|
| M1 — Consolidate existing foundations | **Completed** | PR #2 merged to `main`; package, adapters, prototypes archive and 13-test foundation |
| M2 — Engineering version control | **Completed** | PR #3 merged; immutable SQLite revisions, branches, semantic diffs, execution/evidence links and stale-result handling |
| M3 — Integrated structural production | **Completed as a limited vertical slice** | PR #3 merged; synthetic 3-member truss workflow, independent direct-stiffness comparison, gross quantities, revision propagation and selective reruns |
| CAL-governed workflow | **Integrated prototype** | PR #7 merged; process-isolated CAL admission/verification; optional dependency pins CAL 0.10.0 commit `466d234...`; internal-only pending licence decision |
| M4 — IFC interoperability | **Not started** | No real IFC import/export or physical-to-analytical mapping |
| M5 — Unified engineering workspace | **Not started** | No production dashboard, node editor, viewer or document environment |
| M6 — Controlled AI operations | **Not started** | Agent orchestration remains deferred |

The Tessera `main` commit `7f08203531bf4b7d7f006ad3fb0c0cd1abfdf9d5` passes GitHub Actions on Python 3.12 and 3.13: **38 tests passed** on Python 3.12. This validates the declared software fixtures, not structural design-code compliance or physical adequacy.

**Execution rule:** one coherent product, not six disconnected demonstrations. Every milestone must have versioned artifacts, executed tests, recorded evidence, explicit non-claims and a reviewable acceptance gate.

## Product-level acceptance gate

### M0 — Verified End-to-End Engineering Workflow

**Priority:** Product acceptance gate after M1–M6  
**Purpose:** Prove that the consolidated architecture works in a real engineering workflow. M0 is the product-level acceptance gate reached through the six approved active milestones; it is not the first implementation task.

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

**Deferred commercial integration spike**

After the M3 OpenSeesPy-based workflow is reproducible, add ETABS 22.5.0 as a specialist-application integration target. Begin with a strictly read-only connection to an already-open instance. Inspect and record application version, model path, units and storeys. Do not modify the model during this first connection test. Use the native CSI API; do not base this proof of concept on the BHoM ETABS Toolkit, which is not compatible with the target 22.5.0 version.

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

The approved active sequence above governs the immediate implementation order. The following capability areas describe what each stage builds toward and what follows the first six milestones.

### M1 — Consolidate existing foundations

- Audit the existing Deepnote prototypes and repository artifacts.
- Extract reusable parameter, PEG, workflow, CAL and adapter modules.
- Separate archived experiments from importable source.
- Pin supported runtime dependencies and establish automated CI.
- Reconcile historical tests, source records and limitations.

**Exit condition:** one coherent repository with reproducible baseline tests and documented remaining gaps.

### M2 — Engineering version control

- Define canonical project/revision identifiers and immutable snapshots.
- Support design branches and alternative proposals.
- Implement semantic element/property/geometry diffs.
- Link workflow executions and evidence to exact input, rule and solver versions.
- Implement dependency-aware stale-result invalidation and restore/compare.

**Exit condition:** an engineer can compare, branch, restore and trace project revisions without stale results appearing current.

### M3 — Integrated structural production workflow

- Connect parameter engine, PEG, workflow engine, OpenSeesPy and CAL.
- Add quantity extraction and traceable report generation.
- Demonstrate a fully specified structural benchmark/project.
- Revise one parameter and prove affected-task reruns and unaffected-task reuse.
- Add ETABS read-only inspection after the open-solver workflow is stable.

**Exit condition:** one repeatable input-to-report structural workflow with independent verification, evidence and controlled revision propagation.

### M4 — IFC interoperability

- Add IfcOpenShell-based IFC import/export.
- Preserve IFC identities and source provenance.
- Map physical building objects to analytical structural objects.
- Validate units, connectivity, supports, releases, loads and analytical assumptions.
- Detect missing mappings and information loss.
- Compare IFC revisions and classify added, removed, modified and ambiguous objects.

**Exit condition:** a real IFC fixture can be imported, mapped, validated and revision-compared without silent loss of required engineering information.

### M5 — Unified engineering workspace

- Build dashboard, node editor, Three.js viewer and PDF/documentation surfaces.
- Keep all views bound to one canonical project state and version history.
- Show workflow status, AI activity, exceptions, verification, costs and approvals.
- Connect model elements to calculations, quantities, drawings and evidence.
- Make review/approval and issue status visible.

**Exit condition:** engineers can operate and review the same project through the four coordinated surfaces.

### M6 — Controlled AI operations

- Integrate the agent orchestration layer after the core execution contracts are stable.
- Introduce specialist agents for intake, modelling, integrations, analysis, optimisation, documentation and revisions.
- Sandbox generated code and test it before production use.
- Enforce tool permissions, CAL gates and explicit human approvals.
- Record agent identity, instructions, tool calls and outputs in project history.

**Exit condition:** agents can complete approved repetitive engineering tasks while assumptions, verification failures and professional decisions remain under explicit control.

### Beyond M6 — Lifecycle and commercial expansion

- Expand the versioned engineering template library for elements, systems and whole structures.
- Add optimisation engines and verified alternative selection.
- Connect quantities, rates, cost baselines and change-impact reporting.
- Extend from proposal and concept design through detailed design, tender, construction, as-built and maintenance.
- Add multidisciplinary workflows, managed hosting, collaboration, permissions, backups and commercial services.
- Validate productivity and quality improvements through real consultancy pilots.

**Exit condition:** a pilot consultancy can manage linked engineering deliverables and changes across the intended lifecycle with measurable operational value.

## Development rules

1. **Architect broadly; validate vertically.** Keep the full product architecture in view, but prove complete workflows before multiplying features.
2. **Evidence before status claims.** Mark work as implemented, tested, partially implemented or not started. A passing contract test is not proof of a live application integration.
3. **No stale-result reuse.** Any revision must trigger explicit dependency and validity checks.
4. **Verification is independent.** Solver execution and assurance outcomes must remain separate.
5. **Fail visibly.** Missing inputs, unsupported versions, failed checks and uncertain states must produce explicit failure or abstention, never silent approval.
6. **Preserve engineer authority.** Tessera can automate and verify declared operations; it does not assume professional responsibility or approve engineering work autonomously.
7. **Do not overbuild integrations.** Prioritize adapters by demonstrated workflow value and testability.
8. **Measure the pilot.** Compare baseline and Tessera-assisted workflows using recorded evidence, not assumed productivity gains.

## Current recorded state (2026-12-09)

Tessera M1, M2 and M3 are integrated into `main` through PRs #2 and #3. The CAL-governed structural workflow is integrated through PR #7. The current regression suite contains 38 tests and passes on Python 3.12 and 3.13.

The integrated workflow remains a deliberately narrow software vertical slice:
- synthetic 3-member 2D truss only;
- OpenSeesPy solver plus independent direct-stiffness implementation under shared idealized assumptions;
- gross prismatic member volume/mass only;
- immutable local SQLite project revisions and execution/evidence links;
- optional CAL 0.10.0 external-assurance sidecar, internal-only pending licensing;
- ETABS adapter is a read-only contract tested with a fake bridge; no live ETABS 22.5 Windows/CSI API connection has been implemented or tested.

The full M0 product acceptance gate remains **not yet demonstrated**. There are no complete design-code, buckling, member-resistance, connection or serviceability checks; no real IFC pipeline; no production user interface; and no AI-agent production orchestration. The next structural development target is section-area optimization only after its benchmark, constraints and independent verification requirements are specified.
