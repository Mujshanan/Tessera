# VS-002 — ACI 318 Reinforced-Concrete Column Verification

**Status:** Repository audit in progress; ACI 318-25 frozen as the initial code target; no ACI-compliant implementation exists yet  
**Repository:** Tessera  
**Branch:** `feature/vs-002-aci318-column`  
**Parent baseline:** M1–M3 on `main`, including the governed three-member truss workflow  
**Product objective:** Extend the existing Tessera–CAL workflow into one independently checked reinforced-concrete column section verification.

## 1. Purpose

Deliver one reproducible end-to-end workflow that accepts a defined reinforced-concrete column design, evaluates its declared axial-flexural section-strength obligations under a selected ACI 318 edition, independently checks the numerical result, and produces CAL-bound evidence for human engineering review.

This is a verification workflow for a declared scope. It is not an autonomous design engineer, a complete building analysis system, or an authority approval service.

## 2. Reuse before implementation

Reuse the existing Tessera foundations wherever their interfaces are suitable:

- immutable project and model revisions;
- typed input validation and canonical fingerprints;
- workflow dependency graph, caching and invalidation;
- engineering calculation task pattern;
- independent-reference task pattern;
- CAL admission/reconciliation/evidence closure adapter;
- evidence and review-report lifecycle;
- CI and reproducible demonstration conventions.

Do not rebuild the project store, workflow engine, evidence ledger, or user interface for this milestone. Do not change the CAL kernel or introduce another orchestration framework merely to support this workflow.

Before coding, inspect the existing production workflow and tests, then record the exact reusable interfaces in the implementation plan.

### Initial repository audit (2026-12-12)

The default `main` branch contains reusable Tessera workflow, revision, evidence and CAL sidecar components. It also contains `src/tessera_core/rc_section_verifier.py`, which implements independent midpoint-fibre and 4x4 Gauss–Legendre section-resultant calculations.

However, the audit found that this file imports `RCColumnDesignInput` from `tessera_core.rc_column`, while `src/tessera_core/rc_column.py` is absent from the default-branch tree. No RC-column test module or RC-column workflow integration is present in the default-branch test inventory. The existing production workflow is the governed truss workflow, not a concrete-column workflow.

Therefore, the RC verifier is currently an incomplete/orphaned numerical component, not a demonstrated working column engine. Its quadrature routine is a useful candidate reference method, but it must not be treated as validated until its missing input contract is implemented, it can be imported, and independent tests pass. Do not duplicate it or claim it is already integrated with CAL.

The first implementation task is to establish a tested, typed RC column input contract and restore the RC section calculation/reference pair, then integrate them through the existing workflow and CAL gates.

The first code increment now adds `src/tessera_core/rc_column.py` with immutable typed geometry inputs (`RCColumnDesignInput`, `LongitudinalBarCoordinate`) and validation for finite/positive dimensions, bar diameter, bar-centroid bounds and duplicate coordinates. It also adds `tests/test_rc_column_input.py` to exercise the schema and import/call the existing independent section-response routine. These are geometry/input-contract checks only; they do not establish ACI detailing or strength compliance.

A second increment adds `src/tessera_core/rc_section.py`, a production midpoint-fibre mechanics kernel for prescribed plane-strain states, plus tests comparing it with the separately implemented midpoint reference and the 4x4 Gauss–Legendre reference. The kernel explicitly requires material stress-strain curves and does not prescribe ACI material laws, solve for a neutral axis, construct a strength interaction envelope, apply phi factors or perform code checks. Its tests use deliberately simplified linear curves and are numerical mechanics tests only. GitHub Actions was observed running for the PR commit at the time of this update; its final result has not yet been confirmed.

## 3. Initial engineering scope

The first implementation is deliberately restricted to:

- one rectangular reinforced-concrete column cross-section;
- tied-column configuration;
- nonprestressed, normalweight concrete;
- longitudinal deformed reinforcement;
- axial compression combined with uniaxial bending about one declared principal axis;
- section strength evaluated using strain compatibility and force equilibrium;
- the applicable strength-reduction factor and axial-strength limit for the selected ACI edition;
- comparison of a supplied factored demand point against the resulting design-strength interaction envelope;
- basic reinforcement-ratio and tie/detailing checks only where their exact applicability and inputs are fully implemented and independently validated.

The initial benchmark uses concrete compressive strength (f'_c = 25\,\text{MPa}). Other material and geometric values must be explicit inputs; do not invent them.

### Explicit exclusions

The first release does not claim to verify:

- column slenderness, second-order effects or moment magnification;
- biaxial bending;
- shear, torsion, joints, anchorage, lap splices or foundations;
- seismic system qualification or special seismic detailing;
- fire, durability, robustness or constructability;
- load generation, load combinations or whole-building analysis;
- automated reinforcement optimization or automatic approval.

If an input or condition falls outside the supported domain, the workflow must reject it or return **ABSTAIN**. It must not silently simplify the case.

## 4. Design basis — mandatory before code calculations

The project input must identify:

- **ACI CODE-318-25 (2025 edition)** as the initial code target, including applicable errata, addenda, official interpretations and jurisdictional adoption status;
- jurisdiction and any adopted amendments;
- units and unit-conversion policy;
- design method and load-combination source;
- concrete and reinforcement material specifications;
- column classification and tie configuration;
- section dimensions, bar coordinates/diameters/areas and cover assumptions;
- factored axial force and moment, sign convention and bending axis;
- all assumptions needed by the selected provisions.

**Edition decision:** ACI CODE-318-25 (2025 edition) is frozen as the initial implementation target. Before any check is labelled ACI 318-25-compliant, confirm the official publication, applicable errata/addenda/interpretations, jurisdictional adoption and amendments, and authoritative provision references. The project design basis must still record the jurisdiction and adopted edition; where the jurisdiction has not adopted ACI 318-25, the workflow must not represent it as the governing local code. Do not copy copyrighted code text into the repository; maintain a clause-to-implementation register with licensed/source references and concise implementation notes.

The benchmark's (25\,\text{MPa}) concrete strength is fixed for the first demonstration fixture, not a default for all projects.

## 5. Calculation and independent verification

### Production calculation

Implement the declared section-strength calculation with explicit, unit-aware inputs and outputs. The calculation must retain:

- strain compatibility assumptions;
- neutral-axis/strain state;
- concrete and reinforcement force contributions;
- equilibrium residuals;
- nominal axial and moment strengths;
- applicable strength-reduction factor;
- applicable axial-strength cap;
- design-strength interaction envelope;
- demand point and governing utilization/margin;
- warnings and unsupported-domain checks.

Every result must be traceable to its exact input revision, design-basis version, ruleset version and calculation implementation version.

### Independent reference

Create a separately implemented reference calculation. It must not call the production calculation's internal force, equilibrium, interpolation or capacity functions.

Validation must include:
- independently prepared hand/reference cases;
- benchmark comparisons against authoritative worked examples or independently checked reference calculations for the selected edition;
- equilibrium and force-resultant checks;
- interaction-envelope and boundary-condition checks;
- numerical tolerance justification;
- differential tests between production and reference implementations.

Agreement between two implementations is necessary but not sufficient: both can share a mistaken interpretation of the code or the physical assumptions. The clause mapping and benchmark provenance require separate review.

## 6. CAL assurance contract

Tessera remains responsible for engineering inputs, calculation execution, independent reference execution and the review report. CAL remains responsible for enforcing its declared evidence and verification contract.

The CAL-bound run must bind at least:

- project, revision and run identifiers;
- canonical input and design-basis digests;
- ACI edition/ruleset identifier and digest;
- production calculation artifact/version;
- independent-reference artifact/version;
- raw production and reference outputs;
- verifier and policy identities/digests;
- tolerances and comparison results;
- warnings, exclusions and unsupported-domain decisions;
- evidence-ledger closure.

Release behavior:

- **PASS:** all declared checks and evidence gates pass; report may become `READY_FOR_ENGINEER_REVIEW`.
- **FAIL:** a supported check fails or a required numerical comparison is outside tolerance; block successful verification release.
- **ABSTAIN:** required information is missing, scope is unsupported, provenance is incomplete, or the verifier cannot establish the declared obligation; block successful verification release.

A CAL PASS is not a statement that the building is safe, that all ACI 318 provisions have been checked, or that a professional has approved the design. The final report must state the supported scope and exclusions prominently. Human review and approval remain separate states.

## 7. Required deliverables

1. Typed, versioned column input and design-basis schema.
2. Production section-strength calculation.
3. Independent reference implementation.
4. Clause-to-implementation register for the frozen ACI edition.
5. Golden benchmark fixtures with provenance.
6. Positive, negative, boundary, malformed-input and adversarial tests.
7. Tessera workflow integration with revision invalidation.
8. CAL-bound verification and evidence closure.
9. Human-readable calculation and verification report.
10. Machine-readable evidence package and reproducibility instructions.
11. Documented limitations and reviewer checklist.

## 8. Acceptance gates

VS-002 is complete only when all gates pass:

- [ ] A clean environment can install and execute the workflow from documented instructions.
- [ ] The selected ACI edition and amendments are explicit and reviewed.
- [ ] Inputs are typed, unit-explicit and validated; unsupported cases fail closed.
- [ ] Production results pass independently sourced benchmark cases.
- [ ] The independent reference is separately implemented and differentially tested.
- [ ] Equilibrium residuals, interaction-envelope behavior and capacity boundaries are tested.
- [ ] Negative and adversarial cases demonstrate correct FAIL/ABSTAIN behavior.
- [ ] Any upstream input/design-basis/ruleset change invalidates affected downstream results and evidence.
- [ ] CAL verifies the exact input, artifacts, results and evidence closure.
- [ ] The report states exclusions and is marked `READY_FOR_ENGINEER_REVIEW`, never automatically approved.
- [ ] CI passes on supported Python versions.
- [ ] A qualified independent structural engineer reviews the benchmark basis, code interpretation and output.

## 9. Implementation sequence

1. Audit the current Tessera M3 workflow, CAL adapter and test interfaces; write a short reuse map.
2. Freeze the design basis, exact ACI edition and one benchmark column fixture.
3. Define the input/output schemas and supported-domain guards.
4. Implement the production section calculation with unit tests.
5. Implement the independent reference and benchmark comparisons.
6. Add code-check mapping and applicable detailing checks within the restricted scope.
7. Integrate the workflow with existing revision, invalidation and CAL evidence mechanisms.
8. Generate the review report and reproducibility package.
9. Run CI and obtain independent engineering review.

**Scope-control rule:** no government portal, multi-code framework, IFC expansion, agent framework rewrite, optimization feature or general-purpose dashboard work is part of VS-002. Such work is deferred until this vertical slice is accepted.
