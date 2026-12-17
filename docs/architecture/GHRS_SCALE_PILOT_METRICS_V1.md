# GHRS-SCALE pilot metrics v1

## Stratification

Compute and report metrics separately by run mode, template ID and exact template version. Do not pool shadow and certified-pilot denominators. Every metrics report identifies its source run manifest SHA-256 and has its own canonical SHA-256 digest.

## Metric definitions

- Coverage rate: (PASS + FAIL) / evaluated items. This is the share resolved without ABSTAIN; it is not the PASS rate.
- PASS rate: PASS / evaluated items.
- Certified PASS rate: CERTIFIED rows / evaluated items, reported only for certified_pilot.
- ABSTAIN rate and causes: ABSTAIN / evaluated items, with cause counts retained from the source run.
- False-feasible rate: independently audited candidate PASS items whose independent reference verdict is FAIL / audited candidate PASS items with a resolved reference verdict (PASS or FAIL). Reference ABSTAIN is unresolved: report it separately and exclude it from the false-feasible numerator and denominator. If there are no resolved reference outcomes, report a null rate with status NOT_MEASURED, never a numeric zero rate.
- Reference audit coverage: independently audited PASS items / all PASS items.
- Escalation resolution time: median and nearest-rank p95 review minutes, reported separately for ABSTAIN and FAIL.
- Net review hours saved: baseline manual hours minus pilot setup, exception triage, verification, manifest audit and recorded human review hours. If baseline hours are unavailable, report null.
- Retraining hygiene: count ABSTAIN rows in any retraining-eligible bucket; target zero.
- Artifact integrity: every row manifest hash matches the source run manifest hash and is a valid 64-character digest.

## Independent reference outcomes

The reference verifier must independently execute the applicable exact engineering, code and stability checks. A reference verdict of FAIL for a candidate PASS counts as false-feasible. A reference ABSTAIN is unresolved, not proof of failure or safety; report it separately and exclude it from the resolved false-feasible denominator. Audited records must identify the independent verifier and bind a SHA-256 evidence digest. Do not infer reference outcomes from the candidate evaluator, proposer confidence, or the same unverified surrogate.

An unmeasured false-feasible rate is not a zero false-feasible rate. Always publish the audited PASS denominator and audit coverage beside the rate.

## Time accounting

Time components must use the same project/batch boundary as baseline manual hours and must not overlap. Include setup, exception triage, verification, manifest audit and the source run's human review hours. Report each component alongside the net figure. Solver runtime alone is not time saved.

## Interpretation and release

Any independently confirmed false-feasible result blocks or suspends the affected certified-pilot template/version pending investigation and impact review. It does not authorize automatic widening of the parameter domain or relaxation of gates.

Metrics are observational; they do not change verdict semantics, certify engineering work, or replace EoR approval. A zero observed false-feasible rate is meaningful only with disclosed independent audit coverage and sample count.


## Multi-run aggregation

Aggregate only within an exact stratum: run mode, template ID and template version. Recompute rates from summed numerators and denominators; never average per-run percentages. Recompute median and p95 from item-level escalation records rather than averaging run percentiles. Sum time components only when baselines use comparable project boundaries; if any run in a stratum lacks a baseline, aggregate net hours saved is NOT_MEASURED. Preserve source run IDs, source manifest hashes, source metrics hashes and item-level evidence references in the aggregate digest.
