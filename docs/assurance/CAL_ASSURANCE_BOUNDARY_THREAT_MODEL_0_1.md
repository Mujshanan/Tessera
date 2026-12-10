# CAL assurance-boundary threat model 0.1

**Status:** design contract for review; not a claim that the current truss vertical slice closes every threat below.

## Purpose and decision semantics

This document defines failure classes that can produce a formally well-formed but epistemically invalid assurance result. CAL must not equate contract satisfaction, ledger integrity, reproducibility, or numerical agreement with physical safety or professional acceptance.

Every decision is scoped to an explicit claim, evidence set, context, model class, regime, and verification method:

- **PASS:** the declared, bounded claim has passed its required checks under a complete, trusted, current context and within the verified domain.
- **FAIL:** admissible evidence demonstrates that a declared requirement was violated.
- **ABSTAIN:** the claim cannot be established, the evidence/context is incomplete or untrusted, the method is outside its qualified domain, or the verifier cannot distinguish PASS from FAIL.
- **HOLD:** a workflow/release disposition, not a CAL verdict. Any FAIL or ABSTAIN blocks downstream release until an authorized engineer resolves the issue.

A PASS is never shorthand for “safe”, “code-compliant”, “physically validated”, or “approved for construction”. The report must state the exact claim and exclusions.

## Threat classes and required controls

| ID | Threat | How a formally valid false assurance can arise | Required control | Required adversarial test |
|---|---|---|---|---|
| CAL-TH-01 | Circular/self-referential grounding | A claim is supported only by descendants of that same claim; a fixed point is mistaken for an external premise. | Build a provenance dependency graph. Reject cycles in justification edges. Identify root premises and require independently sourced, authenticated evidence for each safety-relevant root. A closure/fixed-point proof establishes closure only under its axioms; it does not ground those axioms. | Construct a mutually supporting pair of claims with a locally satisfied closure rule but no external root. Expected: ABSTAIN, with the ungrounded root named. |
| CAL-TH-02 | Nonconvex, discontinuous, or regime-switched boundary | Sample points or cell centers pass while an unsampled pocket, facet, limit point, bifurcation, contact transition, or solver branch change violates the claim. | State the certified domain and regularity assumptions. Do not infer cell-wide validity from point samples or smooth interpolation. Require qualified interval/branch-and-bound, conservative enclosures, boundary/facet checks, event detection, continuation/bifurcation analysis, or exact reference evaluation appropriate to the problem. If no method covers the boundary, abstain. | Insert a narrow failing pocket between passing samples; test a boundary point and a discontinuous regime switch. Expected: FAIL if witnessed, otherwise ABSTAIN—not interpolated PASS. |
| CAL-TH-03 | Representation drift | A reduced, mapped, surrogate, transformed, or coordinate representation preserves a residual/invariant while losing a governing physical mode or local response. | Declare source and target representations, transformation identity, preserved properties, omitted modes, and error envelope. Verify critical quantities against the authoritative representation. A surrogate or reduced model may screen/prioritize but cannot issue authoritative PASS unless separately qualified for that claim/domain. | Preserve a global residual while perturbing a localized stress, instability mode, or mapping Jacobian. Expected: authoritative cross-check catches it or CAL abstains. |
| CAL-TH-04 | Context/regime mismatch | Valid evidence from one material, unit system, code edition, boundary condition, load regime, environment, or solver configuration is reused in another. | Require a canonical context manifest bound into admission and evidence hashes. No silent inheritance of decision-critical context. Context changes invalidate dependent evidence and qualification. Unknown, conflicting, stale, or missing context produces ABSTAIN. | Reuse a valid result after changing material grade, units, code edition, load combination, solver version, boundary condition, or applicable regime. Expected: cache miss/invalidation and fresh admission. |
| CAL-TH-05 | Outside-language / unmodeled risk | The schema and predicates omit a physical or operational failure mode, so “no violation detected” is misread as “no risk exists”. | Maintain explicit scope, exclusions, known-unknowns, assumptions, hazard register, and residual-risk statement. Distinguish not-modeled/not-observed from checked-and-passed. Require field/engineering review for out-of-scope hazards and anomalous conditions. | Add an unmodeled hazard or unknown object/property. Expected: scope warning/ABSTAIN or human escalation; never implicit PASS. |

## Context manifest: minimum binding requirements

Every engineering admission must bind a versioned, canonical context manifest. Required fields are claim-specific, but the following categories cannot be omitted without an explicit justified not-applicable disposition:

1. **Identity:** project, revision, run, workflow graph fingerprint, candidate/model fingerprint, evidence ID.
2. **Physical basis:** discipline, geometry/model class, material specification and grade, section/property source, units, coordinate frames, supports, releases, interfaces, load cases/combinations, environmental and boundary conditions.
3. **Regulatory basis:** jurisdiction, governing code/standard and edition, amendments, design situation, limit state, load factors and combinations.
4. **Computational basis:** solver and version, executable/package digest, adapter, discretization/mesh, element formulations, convergence tolerances, nonlinear settings, random seeds where relevant, hardware/runtime constraints where numerically material.
5. **Verification basis:** verifier identity/version/digest, reference method and independence statement, rule-set digest, tolerances, qualified domain and assumptions.
6. **Regime and validity envelope:** linear/nonlinear, static/dynamic, material/temperature/rate regime, contact/plasticity/damage state, parameter-domain bounds, excluded transitions, known discontinuities.
7. **Provenance and authority:** source IDs/digests, origin, acquisition time, approval/authorization identity, trust class, chain of custody.
8. **Scope:** requested claim, covered quantities, excluded checks, unmodeled hazards, residual uncertainty and required human review.

The manifest is part of the canonical CAL admission input hash. A display label or unverified user assertion is not proof of the context it names. Each field needs a declared source/trust level and validation rule. A missing required field is not a wildcard.

## Grounding and dependency rules

- Distinguish *derivation dependencies* from *evidence provenance*. A DAG in the derivation graph is necessary but not sufficient: roots must also be authenticated and independent of the claim being justified.
- Record whether two checks share code, data, assumptions, solver libraries, model reductions, or personnel. Nominally different verifiers are not independent when their failure modes are common.
- An agent-generated explanation, a solver's own status string, a self-reported hash, or a surrogate prediction is not an independent witness.
- Hashes establish identity/integrity of bytes under the hash procedure. They do not establish truth, correct execution, source authenticity, or physical adequacy.
- If the verifier itself, policy, trusted root, context resolver, or provenance store cannot be validated, abstain.

## Boundary and representation qualification

- Pointwise success is pointwise evidence only. Do not promote it to a continuous-domain guarantee.
- A cell certificate must state the cell geometry, domain coverage, boundary treatment, enclosure/error method, and regularity assumptions. Nonconvex cells must not be silently replaced with convex hull assumptions.
- Regime transitions require explicit event surfaces and transition handling. If the solver or governing equations change branch, invalidate the previous regime certificate.
- Reduced-order and surrogate qualification must report a validity envelope and error bounds for the actual decision quantities, including localized and stability-sensitive outputs where relevant.
- Preserve a route to the authoritative model. For structural work, global displacement/reaction agreement alone does not establish local stress, buckling, connection, fatigue, nonlinear stability, or code compliance.

## ABSTAIN correctness

ABSTAIN is not a generic safe result. It must carry a machine-readable reason category and missing/failed obligation references, and it must enforce a HOLD that prevents downstream solver dispatch (when admission is required), evidence promotion, deliverable release, and reuse of stale evidence.

Minimum reason categories:
- `UNTRUSTED_ROOT`
- `CIRCULAR_JUSTIFICATION`
- `CONTEXT_INCOMPLETE`
- `CONTEXT_MISMATCH`
- `OUTSIDE_QUALIFIED_DOMAIN`
- `BOUNDARY_UNCERTIFIED`
- `REPRESENTATION_UNQUALIFIED`
- `PROVENANCE_UNVERIFIED`
- `VERIFIER_UNAVAILABLE`
- `SCOPE_GAP`
- `EVIDENCE_STALE`

Do not convert a missing verifier, unavailable context, or unsupported regime into FAIL unless an actual violated requirement is established. Do not convert it into PASS because no counterexample was observed. Preserve the original reason through Tessera, telemetry, reports, and audit events.

## CAL gate review checklist

For every gate, reviewers must answer:

1. What exact claim does this gate decide, and what does it explicitly not decide?
2. Which premises are roots, who/what grounds them, and can any justification path return to the claim?
3. Are the evidence sources and verifiers genuinely independent, or do they share a common failure mode?
4. What parameter domain and regime are covered? How are nonconvex interiors, facets, discontinuities, bifurcations, and transitions treated?
5. Which physical properties must survive every representation change, and where are they checked in the authoritative representation?
6. Which context fields are mandatory, sourced, hashed, and invalidating?
7. What can exist in the field or physical system that the schema cannot express or observe?
8. What happens when the verifier, evidence source, context resolver, or trusted store is unavailable or compromised?
9. Does ABSTAIN preserve a HOLD and report the actual reason, or can downstream logic reinterpret it?
10. What adversarial test would make this gate return PASS incorrectly?

## Scope of the current Tessera truss vertical slice

The current three-member linear 2D truss example can demonstrate graph identity, revision binding, admission/verification sequencing, solver/reference disagreement detection, evidence integrity, and engineer-review hold. It does **not** qualify nonconvex parameter cells, nonlinear/buckling regimes, physical model adequacy, code compliance, representation reduction, or field conditions. Those remain explicit exclusions and future qualification work; no PASS from this fixture should be generalized beyond its declared reconciliation claim.
