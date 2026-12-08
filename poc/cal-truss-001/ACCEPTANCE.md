# CAL-TRUSS-001 Acceptance and Failure-Test Plan

**Status:** Test plan only. Numerical tolerances and benchmark values must be frozen before execution.

## A. Intake and validation

| ID | Test | Expected result |
|---|---|---|
| A-01 | Missing node coordinate | Reject before model build |
| A-02 | Inconsistent units | Reject or require explicit conversion |
| A-03 | Unsupported support condition | Abstain / human review |
| A-04 | Unrecognized load direction | Reject |
| A-05 | Unknown section identifier | Reject |
| A-06 | Missing code edition or National Annex | Specification incomplete; no design release |

## B. Structural analysis

| ID | Test | Expected result |
|---|---|---|
| B-01 | Valid, stable benchmark | Solver returns a result with recorded status |
| B-02 | Mechanism/unstable model | Solver failure is preserved; no design release |
| B-03 | Singular or ill-conditioned system | Abstain with diagnostic evidence |
| B-04 | Repeated identical run | Reproducible normalized output within frozen tolerance |
| B-05 | Change one load input | Model/input hash changes; dependent evidence invalidated |

## C. Independent verification

| ID | Test | Expected result |
|---|---|---|
| C-01 | Global force equilibrium | Pass only within predeclared tolerance |
| C-02 | Global moment equilibrium | Pass only within predeclared tolerance |
| C-03 | Joint/member equilibrium | Pass only within predeclared tolerance |
| C-04 | Deliberately perturb solver output | Verifier detects disagreement and blocks release |
| C-05 | Missing verifier evidence | Abstain; never infer a pass |

## D. Design and optimization

| ID | Test | Expected result |
|---|---|---|
| D-01 | Frozen catalogue and valid design case | Exhaustive enumeration produces documented feasible set |
| D-02 | Candidate fails a required resistance check | Candidate rejected |
| D-03 | No feasible catalogue section | Reject/abstain; do not silently relax requirements |
| D-04 | Change catalogue revision | Recompute; invalidate dependent selection |
| D-05 | Missing buckling or other required check | No complete design release |

## E. CAL governance and ML authority

| ID | Test | Expected result |
|---|---|---|
| E-01 | ML proposes wrong template | Deterministic validation catches mismatch or human review is required |
| E-02 | ML proposes altered engineering value | Proposal cannot overwrite validated input |
| E-03 | Verifier fails | GHRS–SCALE gate blocks release |
| E-04 | Gate returns abstain | No downstream document may claim certification |
| E-05 | Human judgment task | Routed to authorized engineer with evidence bundle |
| E-06 | Prior task passed but downstream task unverified | Downstream remains uncertified (no authority inheritance) |

## F. Documentation and provenance

| ID | Test | Expected result |
|---|---|---|
| F-01 | Generate documents twice from same frozen run | Stable normalized content and recorded hashes |
| F-02 | Modify source input after run | Old outputs remain tied to old input hash; new run required |
| F-03 | Missing evidence reference | Release blocked |
| F-04 | Hash mismatch | Evidence-integrity failure |
| F-05 | Unsupported assumption | Visible limitation and escalation in report |

## Release decision

The PoC is accepted only when all mandatory tests pass, every known failure is safely handled, and the benchmark inputs, code basis, section catalogue and tolerances are provenance-complete. A successful happy-path run alone is insufficient.
