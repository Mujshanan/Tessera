# M3 Adversarial Benchmark Hardening — 0.1

**Scope:** Existing three-member, 2D triangular truss benchmark  
**Baseline:** Tessera main M3 production workflow and OpenSeesPy adapter  
**Purpose:** Close explicitly identified adversarial gaps without creating a second benchmark implementation.

## Existing coverage retained

The existing benchmark already covers:
- OpenSeesPy/direct-stiffness agreement for displacement, reactions and member axial forces;
- zero member area, negative modulus, disconnected topology, unknown load node and a two-member unstable mechanism;
- numerical divergence, evidence tampering and audit-chain tampering;
- CAL PASS, FAIL and ABSTAIN paths, plus authorization denial;
- revision invalidation, durable SQLite cache restart and engineer-approval separation.

These cases are not duplicated here.

## Added hardening

1. **Singular reduced stiffness:** a connected three-member topology with insufficient restraints must be rejected by the adapter's rank check as UNSTABLE_OR_MECHANISM, before OpenSeesPy analysis is dispatched.
2. **Solver nonconvergence:** a controlled non-zero OpenSeesPy analysis return code must become an explicit OPENSEES_ANALYSIS_FAILED execution error. The independent direct-stiffness result is checked separately to show the fixture itself remains solvable.
3. **External project schema:** the M3 project envelope must contain exactly the declared root keys, object identifiers, object fields and payload fields. Boolean values are not accepted as numeric loads. Invalid external payloads must be rejected before model, solver, reference, CAL or evidence tasks execute.
4. **Input immutability:** validation and execution must not mutate the caller's project snapshot.

## Outcome semantics

- Invalid schema or structurally inadmissible model: reject before solver dispatch.
- Solver nonconvergence: execution failure; no successful result or evidence may be inferred.
- Numerical disagreement: CAL FAIL.
- Malformed or incomparable evidence: CAL ABSTAIN.
- Successful execution and CAL PASS: eligible for engineer review only; never automatic approval or construction release.

## Explicit non-claims

This benchmark is a synthetic linear-elastic pin-jointed 2D truss. It does not validate physical model adequacy, design-code compliance, buckling, connections, nonlinear response or constructability. Agreement between OpenSeesPy and direct stiffness is numerical corroboration under shared modelling assumptions, not independent physical validation.

## Remaining acceptance work

- Add a stable, versioned candidate manifest and static dependency closure before allowing evidence reuse across candidate changes.
- Bind the manifest, solver identity, CAL ruleset, raw outputs and verification evidence to one immutable execution record.
- Confirm that the independent MovingSpace CAL package accepts the pinned evidence contract without copying CAL internals into Tessera.
- Run the full Python and IFC CI matrix on this branch before treating the hardening as accepted.
