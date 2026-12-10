# Candidate governance and verified Pareto eligibility 0.1

**Status:** implementation increment on top of the design-basis contract branch.  
**Purpose:** define the shared candidate disposition and exact-reference eligibility contract before connecting FFD and surrogate orchestration.

## Responsibility boundary

This module records whether a candidate has satisfied declared gates. It does not:
- generate FFD geometry or prove geometric admissibility;
- calculate structural response or execute a reference solver;
- implement ULS/SLS provisions or interpret a design code;
- train, calibrate or certify a surrogate;
- calculate a Pareto front or select a preferred design;
- approve or release engineering work.

Those responsibilities remain with Tessera workflow orchestration, domain adapters, deterministic solvers, CAL/GHRS–SCALE integrations and the engineer.

## Candidate gate contract

Every candidate evaluation is bound to a SHA-256 fingerprint of its canonical inputs and carries three independently recorded deterministic gate results:

1. **Geometry:** FFD Jacobian, story datum, interface and other declared geometry checks.
2. **Numerical:** declared error witnesses and bounds, including derivative-sensitive quantities where applicable.
3. **Structural:** applicable deterministic ULS/SLS and project/code criteria.

A decisive gate result (PASS or FAIL) must include evidence references. CAL PASS/FAIL likewise requires a CAL evidence reference, and an exact reference result requires its run ID. A missing gate or an explicit abstention cannot be interpreted as a pass.

## Disposition and horizon control

The final dispositions are `ABSTAIN`, `FAIL_BOUNDS` and `PASS`.

- Missing required results, invalid/incomplete evidence, an explicit abstention, or a horizon breach produce `ABSTAIN`.
- A required horizon reset is a control action, not a final verification disposition. The candidate abstains until re-anchoring and reassessment create a new evaluation.
- An explicit failed bound produces `FAIL_BOUNDS`.
- `PASS` requires all three deterministic gates, exact reference evaluation, CAL PASS and an in-horizon state.

The implementation intentionally prevents a surrogate-screened candidate from becoming eligible without an exact reference run and CAL PASS.

## Verified Pareto eligibility

`verified_pareto_eligible` is true only for a candidate whose disposition is `PASS`, whose exact reference status is `PASS`, and whose CAL status is `PASS`. The Pareto algorithm must consume only this eligible set when constructing the reported verified front. Surrogate predictions may help prioritize candidates but are not admissible front metrics.

This contract does not itself establish that a Pareto implementation is correct. The later Pareto layer must be tested for dominance, objective direction, duplicate handling, diversity and deterministic reproducibility.

## Exact reference cache identity

`reference_cache_key` hashes the tuple of:
- canonical candidate input fingerprint;
- reference solver identity and version;
- verification ruleset fingerprint.

Changing any of these invalidates the key. This is a cache identity contract, not a cache implementation. Cache storage must retain the exact run ID and evidence record and must revalidate evidence before reuse.

## Next integration increment

Bind the approved design-basis fingerprint and candidate fingerprint into the production workflow task graph. Then add:
- geometry and numerical gate task outputs;
- exact reference cache lookup and revalidation;
- CAL/GHRS–SCALE disposition propagation;
- verified-only Pareto extraction;
- report-level engineer selection and approval state.

No surrogate, FFD optimizer or Pareto algorithm should bypass this contract.


## Surrogate qualification contract

Surrogate qualification is a separate benchmark decision from candidate admissibility. A qualified surrogate may be used only as a conservative pre-screener or warm-start. It cannot certify an individual candidate, replace the exact reference solver, or make a candidate eligible for a verified Pareto front.

The benchmark runner must compare predictions against exact reference outputs on a held-out set with explicit coverage of boundary-adjacent and out-of-distribution geometries. The qualification contract requires:

- Boundary maximum absolute error and false-accept / false-reject rates near declared admissibility limits.
- Separate maximum relative error for derivative-sensitive outputs (for example shear, moment, stability and stiffness-sensitive quantities).
- Minimum Spearman and Kendall rank correlations.
- Exact-reference Pareto recall, false-Pareto rate and hypervolume gap.
- Empirical fallback rate strictly below the measured break-even fallback threshold.
- Horizon reset and abstention rates.
- Net exact-solver savings against a direct-reference baseline.
- A validated conservative screening margin.

Thresholds are project- and regime-specific inputs; this module intentionally does not prescribe universal tolerances. Missing metrics, missing OOD coverage or an unvalidated margin produce ABSTAIN. Measured violations produce FAIL. Only a complete benchmark satisfying every configured threshold produces PASS.

The reported qualification is a benchmark-scoped result. It must be bound in the surrounding evidence record to the model artifact/version, training-data fingerprint, benchmark dataset fingerprint, exact solver identity/version, ruleset, regime and threshold set. Any change to those identities requires requalification.

### Important metric interpretation

- The boundary error field is the maximum absolute error in the benchmark's declared normalized utilization quantity; it must not mix physical units across output types.
- Derivative-sensitive quantities are reported separately rather than hidden inside a global aggregate.
- False acceptance means the surrogate predicts admissible while the exact reference is inadmissible. This is the primary safety error for screening.
- Pareto recall measures preservation of exact-reference trade-off candidates in the surrogate shortlist. Hypervolume gap and false-Pareto rate are reported separately because neither alone captures both coverage and feasibility.
- p_fb < p_fb* is strict. Equality does not demonstrate a compute advantage.
- Exact-solver savings count every reference call, including fallback, horizon re-anchor and final shortlist verification. The direct baseline must use the same candidate budget and target trade-off quality.
