# Tessera Product Development Roadmap and Detailed Execution Plan

**Document ID:** TESSERA-DEV-ROADMAP-002  
**Status:** Proposed execution plan; subordinate to the approved master roadmap and active reviewed PRs  
**Revision date:** 2026-12-14  
**Repository:** `Mujshanan/Tessera`  
**Default branch at preparation:** `main`  
**Audience:** product owner, engineering-software contributors, reviewers and future maintainers

---

## 1. Purpose and authority

This document translates the broader Tessera product direction into an actionable development programme. It extends the existing [Master Development Roadmap](TESSERA_MASTER_DEVELOPMENT_ROADMAP.md) and [Detailed Development Plan](DETAILED_DEVELOPMENT_PLAN_2026-12-09.md); it does not replace them or silently change their approved milestone order.

The existing roadmap remains authoritative for the active M1–M6 sequence and the product-level M0 acceptance gate. This document adds:

- a product capability map for the longer-term Tessera platform;
- explicit architecture boundaries and data ownership;
- a staged path from the current engineering prototypes to reusable product capabilities;
- work packages, dependencies, acceptance criteria and evidence requirements;
- a GitHub issue breakdown that can be created incrementally after review.

**Important:** this is a plan, not a statement that every described capability exists. Implementation status must be confirmed from the target branch, tests and recorded evidence before a feature is marked complete.

## 2. Product definition

Tessera is an AI-first engineering production and intelligence platform that coordinates parametric engineering models, specialist applications, design exploration, optimization, revisions, verification and deliverables.

The governing responsibility split is:

> **AI proposes and coordinates. Deterministic engineering systems calculate. CAL verifies declared obligations. Engineers retain professional judgement and approval authority.**

Tessera is not a replacement for specialist solvers, a general-purpose FEM solver, a design-code authority, or an autonomous professional engineer. It is not merely a node editor or an MCP server.

### 2.1 Product layers

| Layer | Responsibility | Authority boundary |
|---|---|---|
| Project and engineering data | Project identity, revisions, models, alternatives, decisions and artifacts | Canonical project record |
| Templates and components | Reusable engineering definitions and executable capabilities | Explicit schemas and supported scope |
| Workflow runtime | Dependency scheduling, execution, caching, invalidation and recovery | Executes approved plans |
| Engineering engines | Geometry, analysis, design checks, quantities, optimization and fabrication calculations | Deterministic results within declared assumptions |
| Software adapters | Controlled exchange with OpenSeesPy, IFC, ETABS, SAP2000, Revit, Tekla and other tools | Explicit mappings; no silent loss |
| AI agents | Intake, planning, diagnosis, proposal and documentation assistance | Permission-limited; no autonomous engineering approval |
| CAL assurance | Admission, declared independent verification, evidence integrity and abstention | PASS / FAIL / ABSTAIN for declared contracts only |
| Human governance | Technical review, engineering decisions and release approval | Final professional authority |
| User experience | Project workspace, model viewer, comparison, node editor and reports | Presents shared canonical state |

### 2.2 Product capability domains

The product should converge on seven connected domains:

1. **Generalization:** project, system, member and connection templates.
2. **Parametrization:** typed design inputs, constraints, geometry and specifications.
3. **Optimization:** practical baselines, candidate exploration and multi-objective selection.
4. **Automation:** reusable components, workflow runtime and agent operations.
5. **Documentation:** reports, drawings, schedules, takeoffs and delivery packages.
6. **Interoperability:** canonical data model and controlled application adapters.
7. **Maintainability:** revisions, dependency impact, evidence lifecycle and reproducibility.

CAL is a cross-cutting assurance boundary, not an eighth peer capability domain.

## 3. Repository and implementation baseline

### 3.1 Repository boundaries

Keep these repositories separate:

- **Tessera:** product runtime, project records, canonical engineering models, solvers/adapters, design checks, templates, workflow, UI, reports and integration contracts.
- **MovingSpace:** mathematical research, moving-domain sensitivity theory, formal mathematics and related research artifacts.
- **CAL:** independently versioned assurance kernel and evidence/governance contracts.

Tessera consumes CAL through a version-pinned contract/adapter. Do not copy CAL source into Tessera or turn Tessera into a container for MovingSpace research code.

### 3.2 Baseline recorded at plan preparation

The repository README records M1–M3 as integrated on `main`, with M4.1 IFC identity/staging work under review in PRs #30 and #32. The current open PR stack also contains later engineering work, including the bounded W-beam F2 chain (#53, #56, #57), controlled AISC catalogue ingestion (#58), IFC mapping/geometry work and an RC-column prototype line.

These are distinct branches and scopes. Their existence does not mean they are merged, mutually compatible, or all verified at the same commit.

Before each merge or new implementation increment:

1. inspect the exact base/head SHAs and PR dependency graph;
2. identify whether the PR is stacked or independently mergeable;
3. verify that the claimed CI run tested the exact head SHA;
4. inspect the changed files and scope/non-claims;
5. rerun or require CI after any rebase or conflict resolution;
6. merge only when dependencies and review gates are satisfied.

Do not create another parallel implementation of a capability already present in an open PR. Do not close, reorder or merge existing PRs as part of adopting this document.

### 3.3 Status vocabulary

Use only these status terms in plans and reports:

- **Not started:** no implementation exists in the target branch.
- **Specified:** contract/design exists; executable implementation may not.
- **Prototype:** bounded implementation exists outside the supported product contract.
- **Implemented:** code is in the target branch.
- **Tested:** declared tests pass at an identified commit.
- **Engineering-reviewed:** assumptions, equations, scope and source interpretation have been reviewed by a qualified reviewer.
- **Published for scope:** released with explicit supported domain and limitations.
- **Deferred / Blocked:** intentionally postponed or waiting on a named dependency.

Never infer engineering validity from a software test count, CAL PASS, file hash or successful solver run alone.

## 4. Target architecture and data ownership

### 4.1 Canonical engineering data

Develop a Tessera Canonical Engineering Model (TCEM) incrementally. Do not attempt to model every discipline before a real workflow requires it.

The first canonical domains are:

- Project and Design Basis.
- Geometry and engineering-object identity.
- Physical Model.
- Analytical Model.
- Materials and Sections.
- Supports, Releases and Connections.
- Loads, Load Cases and Combinations.
- Analysis Settings and Results.
- Design Checks and Decisions.
- Fabrication Model.
- Drawing Information Model (DIM).
- Evidence, Revisions and Deliverables.

Keep the following representations distinct:

| Representation | Meaning |
|---|---|
| Physical Model | What is intended to exist physically |
| Analytical Model | Idealized model used by a solver |
| Fabrication Model | Parts, cuts, plates, bolts, welds and assemblies |
| Drawing Information Model | Views, dimensions, annotations, sheets and drawing revisions |
| Solver Model | Adapter-specific representation sent to a specialist solver |

A physical connection is not automatically an analytical moment connection. An IFC geometric representation is not automatically a structural member. A drawing is not the canonical engineering source.

### 4.2 Identity and mapping

Every engineering object needs a stable Tessera ID independent of display name, solver index, IFC line number or coordinate values alone.

Mapping records must preserve:

- source system and source object identity;
- target Tessera object identity;
- source snapshot and source digest;
- mapping method and mapping version;
- mapping cardinality (one-to-one, one-to-many, many-to-one or grouped);
- assumptions, warnings and unresolved ambiguity;
- validity interval and review disposition.

Mapping states should distinguish proposed, confirmed, stale, rejected and unsupported. Geometry similarity alone must not confirm engineering equivalence.

### 4.3 Units and provenance

- Use SI as the internal default where the current project contract permits it.
- Make every physical quantity unit-explicit.
- Convert only at declared adapter boundaries.
- Preserve source values and normalized values separately.
- Store provenance for catalogue properties, code clauses, material values and user assumptions.
- Missing values remain missing; they are not silently replaced with zero or inferred defaults.

### 4.4 Revision and evidence binding

Every run, result and deliverable must bind to:

- Project ID and exact Revision ID;
- model/input snapshot digest;
- template, component, adapter and solver versions;
- design-basis and rule-pack versions;
- execution ID and runtime settings;
- evidence artifacts and their digests;
- verification disposition;
- reviewer and approval records where applicable.

A changed upstream input must invalidate affected downstream results. Reuse is permitted only where dependency evidence establishes that the output is unaffected.

## 5. Component, template and workflow architecture

### 5.1 Component contract

A component is a bounded, versioned operation with explicit input/output schemas, configuration, dependencies, execution behavior, validation and evidence production.

Conceptual interface:

```python
class TesseraComponent:
    def validate_inputs(self, inputs): ...
    def execute(self, inputs, config, context): ...
    def validate_outputs(self, outputs): ...
    def produce_evidence(self, inputs, outputs, context): ...
```

This is a conceptual contract, not a mandate to introduce this exact class before auditing the existing package.

Component groups:

1. Engineering components.
2. Geometry and modeling components.
3. Analysis and design-check components.
4. Optimization components.
5. Software adapters.
6. Documentation and drawing components.
7. Verification integrations.
8. AI agents (separate from deterministic components).

A component must declare supported input schema versions, output schema versions, dependency versions, failure modes, side effects and limitations.

### 5.2 Template hierarchy

Use a hierarchy rather than one giant template:

1. Project Templates.
2. Structure/System Templates.
3. Member Templates.
4. Connection Templates.
5. Drawing and Deliverable Templates.
6. Rule, Catalogue and Client/Code Packs.

A template describes an engineering workflow and its constraints; it is not itself proof that a design is valid.

Initial product demonstration candidate: **STT-001 — Steel Roof Truss Structure**, after the lower-level contracts and first structural verification workflow are stable. Do not hard-code one jurisdiction, client or vendor into the core template.

### 5.3 Template lifecycle

`Draft → Schema-Validated → Compiled → Tested → Engineering-Reviewed → Published → Deprecated`

AI may create a draft, propose a diff and generate tests. Publishing requires the configured technical and engineering review gates. Template compilation establishes structural consistency of the workflow definition, not engineering correctness.

### 5.4 Workflow runtime

The runtime executes a compiled plan and owns:

- dependency ordering and concurrency;
- task lifecycle and cancellation;
- resource and environment selection;
- caching and dependency invalidation;
- retries only for retryable failures;
- checkpointing and recovery;
- artifact references and execution records;
- observability and audit events.

Project records and artifacts remain authoritative outside ephemeral agent/runtime state. LangGraph or another orchestration runtime may be adopted later as an execution aid, not as the project database or engineering source of truth.

## 6. Design configuration and variant management

This capability formalizes the Design-to-Fabrication direction.

### 6.1 Configuration model

A design configuration combines continuous, integer, categorical, boolean and derived variables.

Examples:

- structural system: truss / portal frame / other supported systems;
- roof form: gable / mono-pitch;
- truss family: Pratt / Howe / Warren;
- bracing arrangement;
- section family and discrete section designation;
- material grade;
- support and connection idealization;
- bolted / welded / hybrid fabrication strategy;
- shop assembly and transport constraints.

Do not treat all choices as independent. Represent compatibility as:

- **Compatible:** supported by an approved rule within stated scope;
- **Conditional:** compatible only when explicit conditions are met;
- **Incompatible:** a documented rule establishes a conflict;
- **Unknown:** insufficient evidence;
- **Unsupported:** Tessera has no implementation for the option.

Unknown and Unsupported must not be reported as engineering incompatibility.

### 6.2 Decision and dependency graph

Represent dependencies between choices and engineering consequences. A change to a connection may affect analytical releases, eccentricities, connection checks, fabrication parts, drawings, cost and evidence. A change to roof geometry may affect members, loads, supports, analysis, quantities and drawings.

The graph must record rule provenance and dependency edges. It must not assume every relationship is a simple one-way chain; cycles and conditional dependencies require explicit handling.

### 6.3 Variant lifecycle

A Variant is a named alternative derived from an immutable parent revision. It records:

- parent revision and baseline;
- changed parameters and objects;
- configuration and rule versions;
- generated model snapshot;
- execution and candidate history;
- analysis/design/verification results;
- cost and fabrication estimates;
- unresolved assumptions and review state.

A Variant is not an approved Revision. Promoting a selected alternative creates a new project Revision through a controlled operation.

### 6.4 Exploration modes

- **Manual:** engineer creates and edits alternatives.
- **Assisted:** Tessera proposes alternatives and explains the changes.
- **Automated:** an optimizer generates candidates within declared bounds and constraints.

Practical optimum, existing model, blank configuration and hybrid start are all valid entry paths. A practical optimum is a baseline, not a universal optimum.

## 7. Engineering calculation and optimization strategy

### 7.1 Design basis before code checks

Every check requires an explicit design basis:

- jurisdiction and adoption status;
- standard, edition and amendments/errata;
- design method (e.g. LRFD/ASD where applicable);
- units and load basis;
- material and section source;
- supported geometry, member and limit-state domain;
- clause-to-equation implementation mapping;
- reference examples and independent verifier.

Do not present a partial clause implementation as full code compliance.

### 7.2 Calculation architecture

Separate:

1. input contract;
2. source/provenance validation;
3. deterministic calculation;
4. independent verifier;
5. CAL admission and verification integration;
6. engineering review and approval.

The verifier must not merely call the production calculation function or reuse its intermediate values without independent reconstruction.

### 7.3 Optimization

Hard constraints are evaluated before soft objectives. Candidate generation may use deterministic search, random/grid search, differential evolution, Bayesian optimization, genetic algorithms or Optuna, but the algorithm is selected only after the engineering problem and evaluation cost are defined.

Possible objectives include weight, material cost, fabrication cost, delivery time and carbon. Multi-objective search returns a Pareto set; it does not decide the engineer's preference.

Every candidate records optimizer/version, seed, bounds, constraints, objective, solver settings, termination state and exact model fingerprint. Failed, unstable, infeasible and unsupported candidates remain distinguishable.

A final discrete design must be rebuilt from a fresh canonical model and fully re-analysed and re-verified. A surrogate prediction is not a solver result or a CAL verdict.

## 8. Interoperability and fabrication

### 8.1 Adapter policy

Each adapter implements a narrow, testable contract:

- inspect source;
- import or export;
- map identities;
- validate units and supported semantics;
- report information loss;
- read back and compare where possible;
- preserve source and target provenance.

Initial priority should follow demonstrated workflow value, not a broad promise to support every application. IFC, DXF, Revit, ETABS, SAP2000 and Tekla have different semantics and must not be treated as interchangeable formats.

### 8.2 IFC boundary

IFC import is staged:

1. inventory and source integrity;
2. schema and unit discovery;
3. physical object extraction;
4. identity preservation;
5. geometry and property extraction;
6. physical-to-analytical mapping;
7. Structural IR conversion for a declared subset;
8. validation and explicit unsupported-item reporting;
9. optional solver execution only after admission and authorization.

No silent inference of supports, releases, loads, section properties or connection stiffness. Preserve unsupported and ambiguous content in the mapping report.

### 8.3 Fabrication model

Keep Fabrication Model distinct from TCEM's analytical representation. It may include:

- stock sections and plates;
- cut lengths and end preparations;
- bolts and welds;
- part and assembly marks;
- shop and site assemblies;
- coating and transport constraints;
- manufacturing operations.

Fabrication optimization may consider stock utilization, kerf, waste, labor, weld length, assembly complexity, transport and material availability. Cost rates must be source-, date-, location- and unit-bound.

A lighter design is not necessarily cheaper or easier to fabricate. Engineering constraints are gates, not terms that can be traded away against cost.

## 9. Documentation, drawings and delivery

### 9.1 Deliverables Engine

The Deliverables Engine should comprise:

1. Deliverable Registry.
2. Data Extractor.
3. Data Transformer.
4. Template Renderer.
5. Format Exporter.
6. Deliverable Validator.
7. Package Builder.
8. Release Manager.

Initial formats: JSON, CSV, PDF and DXF, with IFC and native application formats through dedicated adapters.

### 9.2 Drawing Information Model

DIM stores drawing-specific information: drawing/sheet identity, views, scales, dimensions, annotations, layers, title blocks and references to exact TCEM objects/revisions.

Drawings are generated from approved engineering state. They do not become an alternate source of engineering truth. Drawing validation must detect missing references, stale revisions, invalid dimensions and incomplete sheets.

### 9.3 Delivery state

`Generated → Validated → Under Review → Reviewed → Approved → Released → Superseded`

A generated file is not an issued deliverable. Release requires revision binding, required checks, review and approval records.

## 10. AI agents and human governance

### 10.1 Initial agents

Start with a small number of bounded roles:

- Engineering Supervisor / workflow planner;
- Intake and model-diagnosis assistant;
- Analysis diagnosis assistant;
- Documentation assistant.

Most deterministic functions should begin as components, not agents. Promote a capability to an agent only when it genuinely needs planning, tool selection or multi-step reasoning.

### 10.2 Permission levels

- L0: read;
- L1: analyze;
- L2: execute approved operations;
- L3: modify drafts/propose changes;
- L4: human approval.

Agents do not self-approve their own work. AI changes create proposals and diffs. Approval records identify the reviewer, role, exact revision, target scope, evidence and decision.

### 10.3 Abstention

Agents and workflows must stop or abstain when required inputs are missing, units are ambiguous, scope is unsupported, sources conflict, a solver fails, a verification obligation is unmet, authorization is absent or evidence is incomplete.

## 11. Detailed staged execution plan

The active master roadmap M1–M6 remains the governing near-term sequence. The stages below describe how to expand the product after, and alongside only where dependencies are clear, the active engineering work. Do not run every stage as a parallel project.

### Stage 0 — Repository stabilization and PR-stack governance

**Objective:** establish a reliable, reviewable base before adding more parallel capability.

**Tasks**
- S0.1 Inventory all open PRs, base/head branches, commit SHAs and dependency relationships.
- S0.2 Classify PRs as independent, stacked, superseded, blocked or stale.
- S0.3 Verify latest CI against each exact head SHA; record skipped optional integrations.
- S0.4 Identify duplicate implementations and overlapping file ownership.
- S0.5 Define a merge sequence and rebase policy; preserve each PR's scope and non-claims.
- S0.6 Update README status only from verified main-branch facts.
- S0.7 Establish a single issue/PR template for engineering scope, source basis, independent verification, limitations and acceptance evidence.

**Acceptance**
- A reviewed PR dependency map exists.
- Every PR selected for merge has a known base, head and dependency chain.
- CI evidence refers to the exact reviewed head.
- No branch is described as integrated until merged.
- No existing PR is closed or rewritten merely to simplify the queue.

### Stage 1 — Engineering kernel and source-controlled design checks

**Objective:** strengthen one bounded structural design workflow with traceable inputs, equations, independent verification and evidence.

**Tasks**
- S1.1 Select the first release scope and freeze the supported member/limit-state domain.
- S1.2 Complete the active W-beam F2/F1-1 chain review, preserving its exact profile and native capture limitations.
- S1.3 Acquire the official catalogue only through an authorized source; record acquisition, license/use status, exact bytes and SHA-256.
- S1.4 Approve worksheet/column mappings before extracting any official section properties.
- S1.5 Independently spot-check extracted catalogue values against authoritative source material.
- S1.6 Complete golden-vector reconciliation against authoritative worked examples; explain all rounding differences.
- S1.7 Keep production calculation and independent verifier separately implemented.
- S1.8 Define explicit PENDING/ACCEPTED/REJECTED source-evidence dispositions and block downstream calculations where review is required.
- S1.9 Produce a scoped engineering review package; do not claim full member design until all required limit states are implemented.

**Acceptance**
- Exact supported domain and excluded cases are documented.
- Source acquisition/use status is explicit.
- Catalogue extraction is reproducible and independently spot-checked.
- Golden vectors and verifier tests pass on the reviewed commit.
- Unreviewed source/profile evidence cannot silently enter a released result.
- No general code-compliance claim exceeds implemented and reviewed provisions.

**Dependency:** Stage 0 PR-stack review; authoritative standards/catalogue access and qualified engineering review.

### Stage 2 — Canonical model and IFC interoperability

**Objective:** make imported and generated engineering objects traceable and revision-aware without silently converting physical geometry into analytical assumptions.

**Tasks**
- S2.1 Stabilize canonical engineering identity and source snapshot contracts.
- S2.2 Complete IFC staging extraction for the declared IFC4 subset.
- S2.3 Validate units, object identity, property provenance and geometry metadata.
- S2.4 Maintain explicit Physical Model and Analytical Model representations.
- S2.5 Implement mapping groups with declared cardinality and review state.
- S2.6 Implement Structural IR conversion only for explicitly supported object, support and load types.
- S2.7 Add negative fixtures for unsupported geometry, units, loads, releases and ambiguous mappings.
- S2.8 Add source-to-target round-trip/read-back comparison where supported.
- S2.9 Add revision comparison and mapping invalidation when source or target objects change.
- S2.10 Publish a loss/unsupported-items report for every import.

**Acceptance**
- A pinned IFC fixture can be staged reproducibly.
- Source identities and snapshots are retained.
- Unsupported semantics are reported, not silently discarded.
- Physical-to-analytical mappings are explicit and revision-aware.
- Solver execution is blocked for unresolved required assumptions.
- Tests cover both valid subset cases and adversarial/unsupported cases.

**Dependency:** Stage 0; stable identity and model contracts. Solver execution depends on the applicable CAL admission and authorization contract.

### Stage 3 — Design configuration and variant management

**Objective:** allow an engineer to explore alternative engineering configurations while preserving the parent baseline, provenance and comparability.

**Tasks**
- S3.1 Define a typed Configuration Schema supporting categorical, boolean, integer, continuous and derived variables.
- S3.2 Define configuration identity, parent revision, immutable baseline and variant snapshot.
- S3.3 Implement compatibility-rule contracts with source, scope, conditions and version.
- S3.4 Distinguish Compatible, Conditional, Incompatible, Unknown and Unsupported.
- S3.5 Implement Variant create/clone/compare/archive operations without mutating approved revisions.
- S3.6 Implement parameter and object-level semantic diffs.
- S3.7 Implement dependency-impact classification: directly affected, transitively affected, proven unaffected and unknown.
- S3.8 Re-run only affected tasks when dependency evidence allows; otherwise abstain or re-run conservatively.
- S3.9 Add side-by-side model, property, result and evidence comparison.
- S3.10 Implement promotion of a selected Variant into a new Revision with a Decision Record.

**Acceptance**
- Creating or editing a Variant never mutates its parent.
- A Variant is not labelled approved merely because it is feasible.
- Unknown compatibility is never converted into Compatible.
- Every comparison identifies the exact model, design basis and rule versions.
- Changed dependencies invalidate stale results.
- Promotion creates a new immutable Revision with a reviewable decision record.

**Dependency:** Stages 1 and 2 foundations; M2 revision semantics.

### Stage 4 — Member and connection template library

**Objective:** reuse engineering definitions at member and connection level without confusing templates with verified designs.

**Tasks**
- S4.1 Define Member Template schema: category, material, section family, geometry, analysis interface, supported checks and fabrication interface.
- S4.2 Define Connection Template schema: connected objects, geometry, plates, bolts, welds, eccentricities, analytical assumptions and checks.
- S4.3 Create one bounded member family as a pilot; do not create a broad catalogue before provenance and design checks are stable.
- S4.4 Create one bounded connection family with explicit supported member and loading domain.
- S4.5 Link connection assumptions to analytical releases, stiffness and eccentricities.
- S4.6 Link member/connection definitions to source-controlled design rules and catalogue records.
- S4.7 Add geometry, contract, calculation, negative and regression tests.
- S4.8 Add drawing and fabrication interfaces only after the engineering objects are reviewed.

**Acceptance**
- Templates have explicit applicability and limitations.
- Material/section properties are traceable to approved sources.
- Connection geometry and analytical idealization are not conflated.
- Unsupported combinations are blocked or marked for review.
- Published templates have versioned tests and engineering review.

**Dependency:** Stages 1–3.

### Stage 5 — Design exploration and optimization

**Objective:** generate and compare alternatives without allowing optimization to bypass engineering constraints.

**Tasks**
- S5.1 Define a benchmark problem with fixed design basis, model, variables and constraints.
- S5.2 Separate hard constraints from soft objectives.
- S5.3 Implement a deterministic baseline search before adding sophisticated optimizers.
- S5.4 Add candidate state machine: generated, model-invalid, analysis-failed, infeasible, verified, selected, approved.
- S5.5 Preserve every candidate's model fingerprint, solver/runtime versions and result provenance.
- S5.6 Add cost/fabrication objectives only when their rates and assumptions are source-bound.
- S5.7 Add multi-objective Pareto comparison without automatic final selection.
- S5.8 Add surrogate/ML proposals only after a validated deterministic dataset exists.
- S5.9 Detect out-of-domain predictions and require deterministic solver evaluation for promoted candidates.
- S5.10 Rebuild and independently re-verify the selected discrete design from a fresh model.

**Acceptance**
- Every candidate is reproducible from recorded inputs.
- Hard constraints cannot be traded against lower cost or weight.
- Solver failures and infeasible designs are distinguishable.
- Surrogate outputs are never represented as verified calculations.
- Final selected design passes the declared checks and human review.

**Dependency:** Stages 1–4; stable design basis, member/connection checks and variant records.

### Stage 6 — Fabrication intelligence and cost

**Objective:** connect approved engineering designs to manufacturable parts, assemblies and traceable estimates.

**Tasks**
- S6.1 Define Fabrication Model schema independent of solver and drawing representations.
- S6.2 Map approved physical members and connections to fabrication parts.
- S6.3 Implement cut-list and material takeoff for one bounded profile/assembly family.
- S6.4 Add stock-length, kerf, trimming, section compatibility and waste accounting.
- S6.5 Add assembly grouping and part/assembly marks.
- S6.6 Add weld/bolt quantities only where connection geometry is represented.
- S6.7 Add cost-rate records with supplier/location/date/currency/unit provenance.
- S6.8 Compare shop/site/hybrid strategies using explicit labor, transport and process assumptions.
- S6.9 Generate fabrication schedules and a first controlled drawing package.
- S6.10 Validate part-to-model and drawing-to-revision traceability.

**Acceptance**
- Every fabrication part maps to an approved physical object or an explicit reviewed transformation.
- Quantities are reproducible and unit-explicit.
- Cost estimates expose rates, dates, sources and assumptions.
- No unrepresented connection detail is fabricated by inference.
- Drawing/fabrication outputs are bound to the correct Revision.

**Dependency:** Stages 2 and 4; reviewed physical and connection models.

### Stage 7 — Deliverables and drawing automation

**Objective:** generate consistent, revision-bound engineering outputs from canonical approved state.

**Tasks**
- S7.1 Define Deliverable Definition and Registry contracts.
- S7.2 Implement JSON/CSV evidence and schedules first.
- S7.3 Implement a Typst/PDF calculation/report renderer.
- S7.4 Define DIM and drawing revision contracts.
- S7.5 Implement a limited GA drawing generator/exporter for a supported geometry subset.
- S7.6 Add dimension/annotation validation and missing-reference checks.
- S7.7 Build a package manifest containing file digests, source revision and generator versions.
- S7.8 Implement review, approval and release states.
- S7.9 Add supersession and reissue behavior after a project revision changes.

**Acceptance**
- All outputs are traceable to exact source revisions and generator versions.
- Generated does not mean approved or released.
- Stale outputs are detected and marked.
- Package manifests can be independently checked.
- Human approval remains explicit.

**Dependency:** Stages 2, 4 and 6 as applicable.

### Stage 8 — Unified engineering workspace

**Objective:** provide one coherent interface over the existing contracts, not a second source of engineering truth.

**Tasks**
- S8.1 Define navigation and project workspace information architecture.
- S8.2 Build project overview and revision/evidence status.
- S8.3 Build engineering model tree and property inspector.
- S8.4 Add Three.js viewer for model inspection and element selection.
- S8.5 Add analysis, design-check and verification panels.
- S8.6 Add Variant Explorer and side-by-side comparison.
- S8.7 Add node editor for advanced workflow authoring.
- S8.8 Add document/PDF preview and deliverables release panel.
- S8.9 Add audit trail and human approval views.
- S8.10 Ensure every UI action calls versioned backend contracts and produces an auditable record.

**Acceptance**
- Viewer, properties, results and evidence refer to the same revision.
- UI state never silently overwrites canonical model state.
- User permissions are enforced server-side.
- Long-running operations expose status, cancellation and recoverability.
- Review and approval boundaries are visible and tested.

**Dependency:** stable API, revision store and execution contracts.

### Stage 9 — Controlled AI operations

**Objective:** allow agents to perform repetitive, authorized work across the established platform.

**Tasks**
- S9.1 Define agent identities, tool allowlists, permission levels and execution scopes.
- S9.2 Start with intake, analysis diagnosis and documentation assistance.
- S9.3 Require structured plans and proposed diffs for model changes.
- S9.4 Execute only published components in controlled environments.
- S9.5 Keep generated code in a sandbox and require tests/review before promotion.
- S9.6 Bind agent actions to project/revision/run identity and audit records.
- S9.7 Add abstention paths for missing/ambiguous inputs, unsupported scope and failed verification.
- S9.8 Add human approval gates for consequential engineering and release decisions.
- S9.9 Evaluate agent performance against deterministic acceptance fixtures.
- S9.10 Integrate LangGraph or another runtime only if it satisfies the state, persistence and permission boundaries.

**Acceptance**
- Agents cannot bypass backend authorization or CAL gates.
- Agent proposals are distinguishable from accepted engineering state.
- Tool calls and outputs are auditable.
- Failed/abstained tasks cannot produce approved deliverables.
- No agent can approve its own work.

**Dependency:** stable stages 0–8 contracts; do not make the orchestration framework the product foundation.

### Stage 10 — Pilot, deployment and commercial readiness

**Objective:** prove repeatable value in a narrow real consultancy workflow before broad platform expansion.

**Tasks**
- S10.1 Select one pilot workflow and a consenting engineering partner.
- S10.2 Record the baseline process, time, rework, review effort and quality indicators.
- S10.3 Agree data ownership, confidentiality, permitted sources and professional responsibility.
- S10.4 Run the Tessera-assisted workflow in a controlled environment.
- S10.5 Compare output quality and time using the same declared scope.
- S10.6 Record defects, abstentions, manual interventions and unsupported cases.
- S10.7 Generalize reusable templates/components only after repeatability across cases.
- S10.8 Define deployment, backup, access control, support and update procedures.
- S10.9 Validate willingness to pay through actual pilot usage and renewal discussions.
- S10.10 Defer marketplace and multi-discipline breadth until repeatable product value is established.

**Acceptance**
- Pilot results include a documented baseline and measured outcomes.
- Engineering responsibility and approval are explicit.
- No confidential project data is reused without permission.
- Repeatability is demonstrated beyond a single hand-tuned example.
- Commercial claims are supported by measured evidence.

## 12. Cross-cutting engineering quality gates

Every stage must satisfy the following.

### 12.1 Software quality

- Unit and contract tests.
- Integration tests at adapter boundaries.
- Golden-vector and regression tests.
- Property-based and adversarial tests where appropriate.
- CI on supported Python versions and optional dependency profiles.
- Reproducible dependency pins and environment records.
- No test result is carried forward to a different SHA without rerunning or proving the tested artifact identity.

### 12.2 Engineering verification

For each numerical feature, record:

- governing equations and source clauses;
- applicability and exclusions;
- assumptions, units and sign conventions;
- independently implemented verifier/reference;
- benchmark source and expected tolerance;
- conditioning and failure behavior;
- reviewer and review disposition;
- what the evidence does and does not establish.

### 12.3 CAL boundary

CAL verifies only declared contracts and evidence obligations. It does not infer that the model is physically adequate, that a code is completely implemented, or that an engineer has approved a design.

A CAL PASS must not be displayed as engineering approval. FAIL and ABSTAIN must block downstream release where the contract requires it.

### 12.4 Security and governance

- Authentication and authorization are separate.
- Apply organization/project isolation.
- Keep secrets out of repositories, templates, artifacts and logs.
- Restrict agents to explicit tools and scopes.
- Treat imported files and external text as untrusted data.
- Preserve audit records for consequential actions.
- Backups must include both metadata and artifact storage and be restore-tested.

### 12.5 Operational constraints

Prefer a lightweight, resumable development workflow. Keep small tests fast, cache dependencies where appropriate, checkpoint long runs and avoid unnecessary concurrent solver jobs. Persist intermediate work before long operations and make workflows recoverable after interruptions.

## 13. GitHub work breakdown and issue creation plan

Do not create dozens of issues at once. First review this document, then create a small dependency-aware issue set.

### 13.1 Proposed epics

| Epic | Suggested title | Initial priority |
|---|---|---|
| E0 | Repository PR-stack audit and merge governance | P0 |
| E1 | Source-controlled structural design-check vertical slice | P0 |
| E2 | Canonical engineering identity and IFC interoperability | P1 |
| E3 | Configuration and variant management contracts | P1 |
| E4 | Member and connection template SDK | P2 |
| E5 | Design exploration and optimization | P2 |
| E6 | Fabrication model and cost intelligence | P3 |
| E7 | Deliverables and drawing automation | P3 |
| E8 | Unified engineering workspace | P3 |
| E9 | Controlled AI operations | P4 |
| E10 | Pilot and deployment readiness | P4 |

### 13.2 Initial issues

Create only after the PR audit and scope review:

1. **E0-01:** Build current PR dependency and exact-SHA verification register.
2. **E0-02:** Establish merge/rebase and release evidence checklist.
3. **E1-01:** Freeze W-beam F2 supported domain and outstanding verification gates.
4. **E1-02:** Complete authorized AISC v16.0 acquisition and provenance workflow.
5. **E1-03:** Reconcile F2 benchmark golden vectors and rounding behavior.
6. **E2-01:** Freeze canonical identity, source snapshot and mapping contracts.
7. **E2-02:** Complete IFC4 staging subset acceptance and unsupported-item report.
8. **E3-01:** Specify configuration schema and compatibility-rule contract.
9. **E3-02:** Implement immutable Variant baseline and semantic diff.
10. **E3-03:** Implement revision-aware dependency impact and stale-result blocking.

Subsequent issues should be split by independently testable deliverables. Avoid umbrella issues that mix architecture, implementation, UI and engineering validation.

### 13.3 Required issue template

Every implementation issue should include:

- Goal and user value.
- In-scope behavior.
- Explicit non-goals.
- Dependencies and blocking issues.
- Input/output contracts.
- Source/code/engineering basis.
- Failure and abstention behavior.
- Unit, contract, integration and negative tests.
- Independent engineering verification requirement.
- Acceptance criteria.
- Required evidence artifacts.
- Risks and unresolved decisions.

### 13.4 Required PR template

Every PR should state:

- Base and head commit SHA.
- Related issue and stacked PR dependencies.
- Exact files and contracts changed.
- Tests run and exact CI run/commit.
- Optional dependency jobs skipped.
- Engineering source and benchmark provenance.
- Supported scope and non-claims.
- Evidence and review status.
- Whether the change alters numerical outputs or schema compatibility.

## 14. Release gates

A feature can be released only when all applicable gates pass:

1. **Contract gate:** inputs, outputs, units and states are explicit.
2. **Implementation gate:** code is integrated and dependencies are pinned.
3. **Software verification gate:** tests pass on the exact release candidate.
4. **Engineering verification gate:** calculations and assumptions are independently reviewed within scope.
5. **Evidence gate:** source, run, result and artifact identities are retained.
6. **Governance gate:** required human review and approval are complete.
7. **Documentation gate:** limitations, setup and recovery procedures are documented.

Not every documentation or UI change needs an engineering review, but every engineering-affecting change must receive the relevant review.

## 15. Immediate execution recommendation

The immediate work should not be to build the entire Tessera platform or start a large UI/agent implementation.

Recommended order:

1. Audit the current PR graph and stabilize the exact main-branch baseline.
2. Finish review of the current bounded W-beam and catalogue chain without overstating its engineering status.
3. Continue IFC work only through its explicit staged-import and mapping contracts.
4. Keep the RC-column prototype isolated until its own code-source, golden-vector and complete-check scope is approved.
5. Once the active engineering foundations are stable, implement Configuration/Variant Management as the next cross-cutting product capability.
6. Add member/connection templates and optimization only after their engineering contracts exist.
7. Add fabrication and deliverables from approved physical models.
8. Build the workspace and controlled agents over stable backend contracts.
9. Validate one narrow pilot before broad commercialization.

This order deliberately prioritizes engineering integrity and reproducibility over feature count. The long-term product vision remains intact, but the repository should advance through small, reviewable and independently verifiable increments.

---

## Appendix A — Proposed first vertical slice for Configuration Management

Use a small structural benchmark with a fixed design basis and a declared set of alternatives. Do not begin with a broad building configurator.

**Minimum data objects**
- `ConfigurationSchema`
- `ConfigurationInstance`
- `CompatibilityRule`
- `Variant`
- `VariantDiff`
- `ImpactAssessment`
- `CandidateEvaluation`
- `DecisionRecord`

**Minimum workflow**
1. Load an immutable parent revision.
2. Validate configuration variables and units.
3. Apply a single declared change to create a new Variant.
4. Evaluate compatibility rules and retain Unknown/Unsupported states.
5. Build a new model snapshot.
6. Identify affected downstream dependencies.
7. Run only eligible deterministic operations.
8. compare results against the baseline using explicit metrics.
9. Record the candidate outcome and evidence.
10. Promote only through a new Revision and human review.

**First acceptance demonstration**
- Create two alternatives from one baseline.
- Prove the parent remains unchanged.
- Show semantic differences.
- Invalidate affected results.
- Preserve proven-unaffected results only where dependency evidence permits.
- Compare outputs with matching design basis and solver settings.
- Produce a Decision Record without automatic engineering approval.

## Appendix B — Explicit non-goals for the first product expansion

Do not begin these until the preceding contracts and gates are satisfied:

- a universal parametric building model;
- full automatic interpretation of arbitrary architectural drawings;
- all structural systems and all design codes;
- automatic connection design for arbitrary geometries;
- universal IFC-to-FEM conversion;
- a full CAD replacement;
- automatic professional engineering approval;
- ML-based engineering results without deterministic evaluation;
- marketplace, multi-tenant SaaS and complex microservices before a repeatable pilot;
- rewriting the entire product in Rust or adopting an orchestration framework as the canonical project store.
