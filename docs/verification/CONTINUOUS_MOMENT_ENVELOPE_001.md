# Continuous Moment Envelope Recovery 001

**Status:** Bounded prototype; regression CI passed on Python 3.12, Python 3.13 and IFC-enabled Python 3.12 (workflow `49121192765`). Canonical content hashing is implemented; upstream source extraction/authentication and F2 integration remain pending.  
**Scope:** Straight 2D Euler-Bernoulli member equilibrium under piecewise-constant
or piecewise-linear distributed transverse loading.

## Governing convention

The local-axis sign convention is declared as

- dV/dx = -q(x)
- dM/dx = V(x)

On each interval, q(s) = q0 + q1 s, where s is measured from that interval's
left endpoint. Given the start shear and moment, exact integration gives

- V(s) = V0 - q0 s - q1 s^2 / 2
- M(s) = M0 + V0 s - q0 s^2 / 2 - q1 s^3 / 6

The candidate extrema of |M| are interval endpoints and every interior real
root of V(s)=0. Since V is at most quadratic for this supported load family,
all candidates are found analytically without a sampled grid.

Piecewise load jumps are supported at interval boundaries; shear and moment
remain continuous. The member must be covered by a contiguous partition from
x=0 to x=L. The integrated terminal shear and moment must match independently
supplied end-action values within declared absolute/relative tolerances.

## Provenance contract

The call requires distinct SHA-256 identities for the model artifact content,
the solver/model fingerprint, geometry, load definition, end actions, and the
analysis result, plus units and a local-axis identifier.
`RecoveryProvenance.from_artifacts` computes only the model-artifact,
geometry, load and end-action content digests from JSON-compatible payloads
using canonical JSON (sorted keys, compact separators, finite numeric values).
The actual model fingerprint and analysis-result digest must be supplied
separately by the upstream solver adapter; a hash of the model-artifact JSON is
not treated as the solver's model fingerprint. Hashing establishes content
identity only: it does not authenticate who produced a payload, prove that it
was extracted from the analyzed OpenSees domain, or prove solver correctness.

## Explicit abstentions / limitations

- Load polynomials above degree one are unsupported.
- Curved members, 3D members, torsion, shear-deformable formulation details,
  nonlinear state-dependent recovery, releases, and unmodeled point actions
  are outside this contract.
- Concentrated loads/moments require explicit jump conditions and are not
  silently approximated as distributed loading.
- The module does not infer q(x) from OpenSees recorder samples.
- It does not reconstruct a general forceBeamColumn interpolation polynomial.
- It does not authenticate supplied hashes or issue a CAL verdict.
- It does not replace solver analysis, local stress checks, stability checks,
  or code checks.

The output is eligible only as a bounded analytical equilibrium-recovery
artifact after the caller proves source linkage and independent end-action
validity. Until that is established, the W-beam F2 path must ABSTAIN.

## Tests

The tests cover uniform load, linearly varying load with an interior shear
zero, partial-span and piecewise loads, sign reversal, load discontinuity,
unsupported polynomial degree, malformed partitions, end-action equilibrium
mismatch, and missing/unsupported provenance.


## CI validation

Workflow [49120975896](https://github.com/Mujshanan/Tessera/actions/runs/49120975896)
passed all three jobs:

- Python 3.12: 103 passed, 2 skipped.
- Python 3.13: 103 passed, 2 skipped.
- IFC-enabled Python 3.12: 105 passed.

The first run exposed an interval-state capture defect in the integration routine.
The fix freezes each interval's starting shear and moment before computing its
terminal actions. The passing run is on commit
`78ce1c9b4fb42467eb2f2f1af8de26bc2e6e995c`.


The content-addressing helper has focused tests for key-order invariance,
payload sensitivity, and rejection of non-JSON/non-finite values. It does not
replace source authentication or analysis-result linkage.


## Latest validation after content-addressed evidence helper

Workflow [49121192765](https://github.com/Mujshanan/Tessera/actions/runs/49121192765)
passed all jobs on commit `a50623249f88997ef9b35a6a8825e9fadf536346`:

- Python 3.12: 106 passed, 2 skipped.
- Python 3.13: 106 passed, 2 skipped.
- IFC-enabled Python 3.12: 108 passed.

The canonical evidence hashing tests are included in these totals.


## Exact profile export for AISC F1-1 handoff

The result now retains the integrated polynomial for every load interval and
provides `moment_at(x)` plus `f1_1_segment_ordinates(a,b)`. The latter
evaluates the signed cubic profile at the quarter, midpoint and three-quarter
stations, and computes the absolute maximum from interval endpoints and every
analytically established stationary point inside the requested unbraced
segment. It does not reduce a curved profile to a piecewise-linear station
approximation.

The returned ordinates can populate the existing W-beam
`CbMomentDiagramEvidence` contract only after the integration adapter binds
them to the same solver result hash, model fingerprint, member, load
combination, units and segment identity. This module deliberately does not
import the W-beam package or create a CAL disposition. A separate adapter
integration and independent verifier check are still required.


## Provenance identity separation

The provenance schema now distinguishes `model_artifact_sha256` from the
solver-provided `model_fingerprint_sha256`, and records
`analysis_result_sha256` explicitly. The factory requires the latter two
identities as separate inputs; it never substitutes a locally computed JSON
digest for the solver's model fingerprint. All six digests are validated as
lowercase SHA-256 strings before recovery. These are identity bindings, not
source authentication or proof of solver correctness.


## Solver/member/load identity binding

Recovery provenance now carries the solver name and version, model fingerprint,
analysis-result digest, member ID, load-combination ID, moment component,
units and local-axis identifier as distinct fields. The adapter must obtain
these from the same immutable analysis run and compare them to the downstream
analysis identity; callers must not fill them from an unrelated project-level
default. A mismatch in any identity field is a handoff rejection. The recovery
module still does not authenticate the upstream source or certify the solver
result.


## Latest CI after complete provenance identity binding

Workflow [49164953155](https://github.com/Mujshanan/Tessera/actions/runs/49164953155)
passed all three jobs on commit
`83eaa43b9b3c1148584f31a4d96dbc07a318dcd8`:

- Python 3.12: 110 passed, 2 skipped.
- Python 3.13: 110 passed, 2 skipped.
- IFC-enabled Python 3.12: 112 passed.

The added checks require nonempty solver/version/member/load-combination/moment-component/units/local-axis identity fields in addition to the six distinct SHA-256 digests. This validates the schema and unit tests only; upstream artifact extraction and authenticity remain external gates.
