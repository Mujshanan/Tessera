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
