# Tessera — Detailed Development Plan

**Document status:** Development baseline and forward plan  
**Revision date:** 2026-12-09  
**Repository:** [Mujshanan/Tessera](https://github.com/Mujshanan/Tessera)  
**Default branch:** `main`  
**Audience:** project owner, contributors, reviewers and future engineering-software maintainers

---

## 1. Purpose

This document is the working development plan for Tessera. It consolidates the product direction, repository boundaries, current implementation evidence, engineering workflow, technical architecture, staged milestones, verification policy, integration strategy and release gates into one maintainable reference.

It is a plan, not a claim that every described feature exists. Every capability is labelled as implemented, prototype, planned or deferred. The status of a branch or pull request must be checked before relying on it.

## 2. Product identity and governing principle

Tessera is an engineering production and workflow platform for coordinating parametric models, specialist engineering applications, analysis, design checks, optimization, evidence, revisions and engineering decisions.

Its governing responsibility split is:

> **AI proposes and coordinates. Deterministic engineering systems calculate. Independent assurance checks declared obligations. Engineers retain professional judgement and approval authority.**

Tessera is not:
- a replacement for ETABS, SAP2000, OpenSees or other specialist solvers;
- a general-purpose finite-element solver;
- a design-code authority or substitute for the applicable standards;
- an autonomous professional engineer;
- a user-interface-only workflow editor;
- a container for the MovingSpace research library.

The platform should be designed for the full engineering lifecycle, but implemented through small, independently verifiable vertical workflows.

## 3. Repository boundaries and coordinated architecture

Tessera and MovingSpace are coordinated but independent repositories.

| Responsibility | Tessera | MovingSpace |
|---|---:|---:|
| Engineering project records and revisions | Owns | No |
| Canonical structural models | Owns | Consumes abstract/algebraic data only through future adapters |
| Solver execution and commercial software adapters | Owns | No core solver dependency |
| Structural design-code checks | Owns | No |
| Structural optimization and section selection | Owns | No |
| Engineering reports, evidence and approval workflow | Owns | No |
| Moving-domain and moving-trial-space sensitivity mathematics | No | Owns |
| PEDAT sensitivity-error theory and estimators | No | Owns |
| Mathematical benchmarks and formal proof | No | Owns |
| Domain-independent execution governance | Integrates CAL contract | CAL remains separately versioned |

A Tessera feature may consume a stable MovingSpace release or a pinned research dependency only when a concrete mathematical interface is justified. Neither repository should absorb the other repository's source tree.

### CAL boundary

CAL is a separately versioned assurance component. Tessera may call it through a documented adapter/sidecar contract. CAL is not the structural solver and must not become an undocumented substitute for independent numerical verification. CAL licensing remains pending; the pinned internal integration must not be redistributed until licensing is resolved.

## 4. Current implementation baseline

### 4.1 M1–M3 product foundations

The consolidated Tessera baseline includes parameter/workflow foundations, engineering revision records, structural solver adapters, evidence-oriented workflows and a limited synthetic structural production example.

### 4.2 POC-01 — canonical 2D truss model and solver reconciliation

**Status:** merged to `main` (PR #11).

Implemented scope:
- typed 2D truss records for nodes, material, sections, members, loads and supports;
- SI-unit field conventions and explicit model validation;
- deterministic canonical model fingerprinting;
- supported-subset conversion to the existing OpenSeesPy adapter;
- three-member truss reference fixture;
- comparison between OpenSeesPy and a NumPy direct-stiffness reference;
- documented numerical reference and solver-integration tests.

Known limitations:
- model validation does not prove stiffness-matrix rank or structural stability;
- no general frame, shell, solid, geometric-nonlinear or dynamic analysis;
- no design-code checks in POC-01;
- a matching fingerprint is not proof of physical correctness.

### 4.3 POC-02 — continuous truss area sizing

**Status:** merged to `main` (PR #12).

Implemented scope:
- continuous member-area variables and explicit demonstration bounds;
- volume minimization with SciPy SLSQP;
- displacement and absolute axial-stress constraints;
- candidate reconstruction through the canonical model;
- OpenSeesPy response calculation and NumPy direct-stiffness final reconciliation;
- candidate history, model fingerprints, settings, software versions and numerical margins;
- tests for feasible/infeasible cases, invalid optimizer outputs and unexpected programming errors.

Important limits:
- demonstration limits are not code limits or engineering recommendations;
- the stress cap is not a compression buckling check;
- no section catalogue or discrete section selection is integrated;
- no load combinations, multiple load cases, geometry optimization, connection design or full building checks;
- optimizer feasibility does not establish design-code compliance.

### 4.4 POC-03 — AISC axial member checks

**Status:** draft PR #13; not merged. CI status has not been verified. Do not describe it as a passed or released capability.

Proposed initial scope:
- ANSI/AISC 360-22 Chapter D gross-section yielding and net-section rupture;
- Chapter E3 flexural buckling for the restricted non-slender local-element case;
- separate LRFD and ASD available-strength calculations;
- explicit effective net area rather than guessed connection effects;
- screening of user-supplied section candidates.

Known scope gaps:
- no embedded authoritative AISC Shapes Database;
- no local slenderness classification or applicable reductions;
- no connection design, block shear, bolts, welds or gusset checks;
- no flexure, shear, torsion or combined-force interaction;
- no system stability, second-order analysis or direct-analysis method;
- no load standard, project load combinations or code-prescribed serviceability checks;
- no independent benchmark audit against official AISC examples yet.

The PR must be audited for formula correctness, input completeness, numerical edge cases, test coverage, source traceability and current errata before it is considered merge-ready. A successful unit-test run alone would not establish code compliance.

## 5. End-to-end engineering workflow

The target engineering workflow is:

1. **Project initiation** — project identity, scope, jurisdiction, roles, deliverables and approval authority.
2. **Design basis** — adopted building/loading/design standards, National Annex or jurisdictional amendments, material grades, units, load assumptions, serviceability criteria and project-specific criteria.
3. **Parametric definition** — named design variables, bounds, dependencies, geometry rules and admissibility checks.
4. **Canonical model generation** — stable node/member/section/material/support/load identities, with a reproducible model revision.
5. **Analysis** — solver selection, version capture, analysis settings, warnings, convergence and raw results.
6. **Independent verification** — equilibrium, reactions, energy/residual checks, alternative formulation or independent reference where appropriate.
7. **Design checks** — member resistance, stability, serviceability and applicable code provisions, with each check linked to its inputs and clauses.
8. **Optimization** — objective, variables, constraints, candidate history, stopping criteria and feasibility status.
9. **Discrete selection** — map continuous variables to available catalogue sections and rerun all checks on the selected discrete design.
10. **Specialist application integration** — controlled export/import, read-back and comparison.
11. **Engineering review** — unresolved warnings, deviations, assumptions, evidence and reviewer decisions.
12. **Issue and approval** — immutable issued package with revision, sign-off and audit trail.

No stage may silently reuse stale downstream results after an upstream model, load, material, section, standard or solver-setting change.

## 6. Target software architecture

### 6.1 Core layers

- **Project store:** projects, design bases, revisions, alternatives, analysis runs, checks, evidence and decisions.
- **Canonical model:** typed, unit-explicit engineering objects independent of any one solver.
- **Workflow engine:** dependency graph, task state, caching, invalidation and reproducible execution.
- **Solver adapters:** OpenSeesPy first; ETABS/SAP2000 through separately tested integration contracts.
- **Verification layer:** independent calculations, equilibrium checks, tolerances and explicit abstention/failure.
- **Design-check layer:** code-versioned provisions, material/section properties and auditable calculations.
- **Optimization layer:** candidate generation, constraints, objective, candidate ledger and discrete selection.
- **Evidence/report layer:** immutable input/output references, hashes, versions, calculation summaries and review records.
- **User/AI interface:** authorized operations over the above layers; never the authority for numerical results or approval.

### 6.2 Canonical project entities

The evolving schema should account for:
`Project`, `DesignBasis`, `Model`, `ModelRevision`, `Node`, `Element`, `Material`, `Section`, `Support`, `Release`, `LoadCase`, `LoadCombination`, `DesignVariable`, `Constraint`, `AnalysisRun`, `Candidate`, `DesignCheck`, `VerificationRun`, `IntegrationRun`, `EngineeringDecision`, `Document` and `Approval`.

Do not implement every entity prematurely. Introduce a schema element when a concrete workflow needs it and can test its lifecycle.

### 6.3 Candidate state model

A candidate should move through explicit states, for example:

`GENERATED` → `MODEL_INVALID` or `ANALYSIS_FAILED` or `ANALYSIS_COMPLETED` → `DESIGN_INFEASIBLE` or `DESIGN_FEASIBLE` → `VERIFICATION_FAILED` or `VERIFIED` → `SELECTED` → `APPROVED`.

Selection and approval are different. A mathematically feasible candidate is not automatically verified or approved.

## 7. Development roadmap

### Phase A — foundations and reproducibility

**Status:** substantially completed for the current limited truss vertical slice.

- Maintain installable Python package and deterministic test suite.
- Keep model definitions solver-independent.
- Preserve project revisions and run provenance.
- Verify canonical model to solver mapping.
- Keep the independent direct-stiffness implementation separate from OpenSeesPy.

**Exit gate:** clean installation, reproducible benchmark, passing CI, traceable inputs and explicit limitations.

### Phase B — design-basis and code-check framework

**Priority:** current next engineering foundation.

1. Add a versioned design-basis object: jurisdiction, standard, edition, amendments/errata, units, loading standard and design method.
2. Add source-traceable material and section records.
3. Build a clause-to-implementation register for each supported code provision.
4. Implement AISC 360-22 axial tension and compression in small independently tested increments.
5. Add local element slenderness classification and all required section-specific provisions before allowing general compression selection.
6. Add connection-dependent net-section and block-shear inputs only when the connection geometry is represented.
7. Keep serviceability criteria project-declared and distinct from strength checks.
8. Store every check result with equation inputs, units, clause, assumptions, governing limit state, available strength and demand/capacity ratio.

**Exit gate:** independently reviewed calculations against official design examples, explicit supported-section/material domain, complete required inputs, test coverage and documented non-goals.

### Phase C — catalogue and discrete section selection

- Import a legally and technically traceable section catalogue.
- Preserve catalogue edition, source record, units, shape family and property provenance.
- Validate section dimensions and derived properties.
- Filter candidates by the implemented code checks.
- Rank passing candidates by a declared objective (mass, cost or another explicit metric).
- Rebuild the canonical model with the selected discrete sections.
- Re-run analysis, design checks and independent verification after selection.
- Preserve rejected candidates and reasons.

**Exit gate:** deterministic selection from a fixed catalogue snapshot and independently reproducible checks.

### Phase D — load combinations and multi-case analysis

- Define the applicable loading standard and jurisdiction before coding combinations.
- Represent load cases, combinations, factors and signs explicitly.
- Keep LRFD and ASD demand generation separate.
- Verify combination expansion and envelope extraction with small reference cases.
- Test candidate feasibility over every required combination.
- Record governing combination and member limit state.

**Exit gate:** independently checked load-combination examples and no implicit load factors.

### Phase E — optimization integration

- Extend continuous sizing from the demonstration stress/displacement constraints to verified code-check constraints.
- Separate continuous relaxation from catalogue selection.
- Handle infeasible, unstable and solver-failed candidates distinctly.
- Record optimizer version, tolerances, initial point, bounds, constraint scaling and termination status.
- Add sensitivity/finite-difference diagnostics only as diagnostics, not as automatic proof of optimizer correctness.
- Re-verify the final discrete design from a fresh model build.

**Exit gate:** independently reproducible final candidate and all constraints linked to an approved design basis.

### Phase F — specialist software integration

ETABS 22.5.0 is the tentative first commercial integration target, subject to local version/license/API confirmation.

Integration sequence:
1. inspect installed version and API capabilities;
2. begin with read-only model discovery/export;
3. define mapping between Tessera canonical IDs and ETABS object IDs;
4. compare geometry, sections, materials, supports, loads and combinations;
5. execute only on a disposable copy for write experiments;
6. read the model back and compare against the intended canonical revision;
7. record lost/unsupported information and application version.

No destructive write to a user's production model. A successful file export is not proof that the receiving application interpreted the model correctly.

### Phase G — wider product milestones

The broader product roadmap remains:
- IFC interoperability and physical-to-analytical mapping;
- unified engineering workspace and review dashboard;
- controlled AI operations with permissions and assurance gates;
- additional structural typologies and engineering disciplines;
- cost, change and issue management.

These remain deferred until the current structural vertical slice is stable.

## 8. Verification and evidence policy

Every numerical feature must specify:
- governing equation or algorithm;
- assumptions and validity domain;
- units and sign conventions;
- independent reference or benchmark;
- test cases including edge and failure cases;
- tolerances and numerical conditioning;
- exact command and software environment;
- source/version provenance;
- what passing tests do and do not establish.

Minimum verification layers:
- input and schema validation;
- unit tests for each equation;
- independent hand-calculated or separately implemented examples;
- equilibrium and residual checks;
- solver-to-reference comparison;
- sensitivity to mesh/model/solver tolerances where applicable;
- regression tests;
- integration round-trip/read-back checks;
- human engineering review.

A solver agreement test does not establish that the structural model is correct. A passing code-check function does not establish that all provisions of the code are implemented. A software verification report does not constitute professional approval.

## 9. Data, units and numerical conventions

- SI units are the internal default.
- Unit conversions occur at explicit interfaces, not silently inside equations.
- Sign conventions must be documented at every adapter boundary.
- Store raw solver output separately from normalized engineering quantities.
- Store input/model fingerprints, software versions, solver settings and timestamps.
- Avoid rounding intermediate values; round only for presentation according to a declared rule.
- Treat missing inputs as missing, not as zero or inferred defaults.
- Reject unsupported cases rather than silently approximating them.

## 10. Development environment and resource constraints

Target workstation profile: Windows laptop, 8 GB RAM, Intel Core i5, 256 GB SSD, intermittent electricity.

Operational rules:
- prefer offline-capable Python wheels and a local dependency cache;
- use one environment per repository;
- run small tests and one solver job at a time;
- checkpoint optimization runs and preserve candidate history;
- avoid unnecessary Docker, cloud services and heavy GUI workloads;
- keep large solver outputs and raw datasets out of Git unless deliberately versioned;
- document exact commands so work can resume after power interruptions.

Suggested baseline:
- Python 3.12 for Tessera's current OpenSeesPy dependency set;
- virtual environment;
- editable install;
- pytest and Ruff;
- pinned dependency lock/export for reproducible installations.

## 11. Git and review policy

- Work on focused feature, fix or documentation branches.
- Open draft PRs for substantial changes.
- Do not force-push, delete branches or merge without explicit approval.
- Keep PRs small enough to review against one acceptance gate.
- Every PR states scope, non-goals, tests, results, risks and remaining limitations.
- Never report CI as green until the actual workflow run is observed.
- Preserve the history of prototypes and superseded work.
- Keep Tessera and MovingSpace repository identities separate.

## 12. Immediate work queue

1. Review POC-03 PR #13 as a code and standards audit; verify CI before merge.
2. Create a clause-to-code matrix for every implemented AISC provision and identify missing prerequisites.
3. Independently recalculate Chapter D and E3 examples, including both E3 column-curve branches.
4. Decide the applicable loading standard and jurisdictional design basis before implementing load combinations.
5. Specify a source-controlled section catalogue format and property provenance.
6. Implement local slenderness classification and supported section families.
7. Add connection-dependent tension limit states only after connection inputs are modeled.
8. Integrate code-check outputs with candidate feasibility and final discrete re-analysis.
9. Only then expand ETABS integration beyond read-only inspection.

## 13. Explicit non-claims

At this revision Tessera is not a complete commercial engineering platform. The current truss workflow is a limited software demonstration. The AISC PR is unmerged and not CI-verified. There is no claim of complete AISC 360 compliance, building-code compliance, physical validation, full building analysis, or engineering approval.

## 14. Definition of done for a development milestone

A milestone is complete only when:
- scope and non-goals are documented;
- implementation is committed through a reviewable PR;
- tests pass in the declared CI environment;
- independent reference calculations are available where numerical results matter;
- evidence and software versions are recorded;
- limitations and unsupported cases are explicit;
- no unresolved critical review issue remains;
- the owner approves the merge.

---

## Appendix A — Key repository references

- [Tessera repository](https://github.com/Mujshanan/Tessera)
- [MovingSpace repository](https://github.com/Mujshanan/MovingSpace)
- [POC-01 PR #11](https://github.com/Mujshanan/Tessera/pull/11)
- [POC-02 PR #12](https://github.com/Mujshanan/Tessera/pull/12)
- [POC-03 draft PR #13](https://github.com/Mujshanan/Tessera/pull/13)
- [AISC 360 standards](https://www.aisc.org/aisc/publications/current-standards/aisc-360)
- [AISC revisions and errata](https://www.aisc.org/aisc/publications/revisions-and-errata/)
