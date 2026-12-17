# Candidate evaluation contract v1

## Responsibility boundary

A candidate proposer (ML, surrogate or heuristic) supplies trial parameters, parameter-box radii and a confidence score. It cannot assert engineering scope, provide a final verdict, certify a design, or authorize release.

The candidate evaluator requires three trusted dependencies:
- a scope validator backed by the pinned template registry;
- a Lipschitz validator that establishes the supplied derivative bounds are valid over the entire candidate box for the selected evaluator/version;
- a deterministic check returning a typed code-check result and center DCR.

The Lipschitz validator is mandatory. Finite nonnegative numbers alone are not evidence that a bound is mathematically valid. Missing, extra, stale, or unvalidated bounds cause ABSTAIN. Bound evidence must be bound to the exact template/evaluator version and parameter domain by the integrating CAL layer.

## Gate semantics

1. Validate proposal identity, confidence range, probe budget, finite numeric parameters, finite nonnegative radii, finite nonnegative bounds, exact axis matching, and gate configuration.
2. Ask the trusted registry scope validator. A false, malformed or exceptional result ABSTAINS.
3. Ask the trusted Lipschitz validator to validate the bounds over the whole box. A false, malformed or exceptional result ABSTAINS.
4. Run the deterministic engineering check. Exceptions, malformed outputs, negative/nonfinite center DCR or nonfinite enclosure ABSTAIN.
5. Compute worst_case_dcr = center_dcr + sum(L_i * radius_i).
6. A deterministic code-check failure or enclosure above limit_tau is FAIL. Otherwise the candidate is PASS.

The precedence remains ABSTAIN > FAIL > PASS when aggregating multiple checks. A failed deterministic check is not converted into ABSTAIN merely because the enclosure is conservative; invalid or unresolved evidence is ABSTAIN.

## Retraining separation

- ABSTAIN -> abstain_isolated; never enters feasible or negative labels.
- FAIL -> verified_fail; it is a negative example only after the failure semantics are validated for the relevant task.
- PASS -> pass_pending_audit.
- PASS after explicit human audit -> retrain_eligible.

A bucket is not an automatic training permission. Dataset curation and release remain separately governed.

## Limitations

This module is a gate adapter, not a universal structural solver. The injected deterministic check must implement the applicable engineering/code equations. The injected Lipschitz validator must establish a valid whole-box bound; the candidate evaluator cannot prove the mathematical validity of arbitrary numbers supplied by a caller. The integrating workflow must bind the exact template version, input, preset, solver build, bound evidence and final verdict into CAL evidence.

A PASS is a computational result within the declared model and domain, not EoR approval, site verification or construction-quality acceptance.
