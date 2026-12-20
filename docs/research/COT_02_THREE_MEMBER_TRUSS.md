# COT-02 — Three-member truss certificate-transport benchmark

**Status:** topology gate and restricted convex KKT certificate-transport prototype implemented; production evidence integration and broader structural sizing remain outstanding.
**Base:** Tessera `main`, commit `ec0c325eadd190c8de75ca355083efd720aea121`.
**Branch:** `research/cot-02-three-member-truss`.

## 1. Reused canonical model

COT-02 reuses `tessera_core.benchmarks.three_member_truss()` and the existing OpenSeesPy/direct-stiffness comparison. It does not introduce a different geometry or silently change support conditions.

- Node 1: (0, 0), pinned.
- Node 2: (4, 0), vertical roller.
- Node 3: (2, 3), downward loaded joint.
- Members: 1–2, 1–3, 2–3.
- Elastic modulus: 200 GPa.
- Reference areas: 1000 mm² per member.
- Reference vertical load: 100 kN.

The existing sizing routine minimizes member volume subject to demonstration displacement and absolute axial-stress limits. Its SLSQP success plus OpenSees/direct-stiffness agreement is a verified demonstration candidate, **not a global-optimality certificate**.

## 2. Critical topology finding: single-member-removal scenarios

The previously proposed LDO-01 reduced model used a two-DOF loaded joint connected to three independently fixed-end members:

\[
K_s(A)=\sum_{j\in\mathcal S}\frac{EA_j}{L_j}n_jn_j^T.
\]

That model is not equivalent to the canonical Tessera triangle. In the canonical model, the free global DOFs are node 2 horizontal displacement and node 3 horizontal/vertical displacement. Removing any one of the three members leaves only two axial members to constrain three free DOFs. The reduced stiffness therefore loses rank and the structure has a mechanism.

Consequently, the four-scenario robust compliance problem (intact plus each single-member removal) is infeasible on this canonical three-member truss. It must not be passed to an optimizer as if all four scenarios were stable.

COT-02 makes this a required negative test: every single-member-removal case must be rejected as unstable before optimization or certification.

## 3. Valid COT-02 scope

The first valid experiment on this fixture is the **intact-model parametric sizing/recovery experiment**:

1. Freeze the canonical topology, supports, material and reference load.
2. Run the existing sizing workflow and retain the exact model/problem fingerprints.
3. Perturb only declared parameters (initially load magnitude).
4. Generate a candidate update (initially warm start or analytically motivated scaling).
5. Rebuild the target model and independently verify equilibrium and the declared response constraints.
6. Recompute target optimality evidence; do not infer global optimality from solver success or solver/reference agreement.
7. Reject inherited evidence when the target model, load, solver, constraints or dependencies are not bound to the target revision.

For linear elasticity with fixed geometry and supports, scaling all applied loads by \(\gamma>0\) and all member areas by \(\gamma\) gives:

\[
K(\gamma A)=\gamma K(A),\qquad
f'=\gamma f,\qquad
u'=u.
\]

Member axial forces scale by \(\gamma\), so axial stresses remain unchanged. This establishes a response/feasibility transformation for homogeneous displacement and stress constraints **only when area bounds and all other area-dependent constraints are mapped consistently**. With fixed absolute area bounds, it does not establish a bijection of feasible sets or global-optimum persistence.

## 4. Global-optimality evidence gate

The current `optimize_truss_areas` implementation uses SLSQP with FE-evaluated response constraints. Its result records optimizer status, feasibility margins and a solver comparison. Those are not sufficient to certify a global optimum.

Before COT-02 can claim global-optimum transport, it needs one of:

- a proved convex formulation plus an independently checked primal-dual/KKT certificate whose assumptions are verified; or
- a valid global lower-bound witness and feasible upper bound, with a certified optimality gap.

A local KKT residual, optimizer success flag, repeatability, or agreement between OpenSeesPy and direct stiffness is not a globality witness.

## 5. Acceptance gates

- [x] Reuse the existing canonical three-member fixture without changing its topology.
- [x] Baseline solver/reference agreement on the canonical benchmark fixture (existing regression test).
- [x] Single-member-removal cases are classified as inadmissible mechanisms by negative tests.
- [x] Target-revision evidence binds geometry/material/supports, load, constraints, candidate areas, and verifier identity; optimizer identity is recorded as provenance only.
- [x] A transformed candidate passes independent target KKT and direct-stiffness response checks.
- [x] A sound target global-optimality certificate is independently verified for the restricted convex compliance problem.
- [ ] M0–M3 comparison measures end-to-end time and full solves avoided.
- [x] Missing or altered model/problem/candidate/revision/verifier dependencies cause fail-closed rejection in the tested cases.

## 6. Non-claims

This benchmark does not establish code compliance, member buckling resistance, connection adequacy, structural reliability, physical model validity, or a general result for redundant trusses. It is a narrow research benchmark built on the existing Tessera numerical fixture.


## 7. Implemented convex optimality sub-benchmark

The implementation adds a deliberately narrower optimization problem to avoid treating the existing SLSQP stress/displacement sizing problem as globally certified:

\[
\min_{A}\;J(A)=\sum_i L_iA_i
\quad\text{s.t.}\quad
c(A)=F^TK(A)^{-1}F\leq P\,\bar\delta,
\quad \underline A_i<A_i<\overline A_i.
\]

Here \(P>0\) is the single downward point-load magnitude and \(\bar\delta\) is the permitted downward displacement at the loaded node. Since \(c(A)=P|u_y|\), the compliance constraint is equivalent to that displacement limit for this single-load fixture.

For fixed linear truss geometry and supports,
\[
K(A)=\sum_i A_iK_i,\qquad K_i\succeq0.
\]
On the domain where \(K(A)\succ0\), the function \(F^TK(A)^{-1}F\) is convex in \(A\). The objective is linear and the area bounds are convex. Thus a feasible primal/dual KKT witness is sufficient for **global** optimality in this restricted problem. It does not establish uniqueness.

The independent verifier reassembles the stiffness matrix, solves equilibrium, and checks:
- positive definiteness of the reduced stiffness;
- equilibrium residual and compliance feasibility;
- nonnegative compliance multiplier;
- KKT stationarity and complementarity;
- exact binding to geometry/material/supports, target load, revision ID, problem limits, candidate-area hash and verifier identity;
- strict interior area bounds (active-bound multipliers are not yet implemented).

The optimizer is only a candidate generator. Its success flag is not part of the proof. The checker returns PASS only when the independently recomputed conditions hold; binding gaps cause ABSTAIN.

### Exact positive load/area scaling

For \(\gamma>0\), let \(F'=\gamma F\), \(A'=\gamma A\), and scale both area bounds by \(\gamma\), while retaining the same geometry, material, supports and displacement limit. Then:
\[
K(A')=\gamma K(A),\quad u'=u,\quad c(A')=\gamma c(A),\quad
J(A')=\gamma J(A).
\]
The compliance limit also scales by \(\gamma\), because it is \(P'\bar\delta\). Moreover,
\[
\nabla_{A'}c'(A')=\nabla_Ac(A)
\]
at the mapped point, so the KKT compliance multiplier is **unchanged** (not divided by \(\gamma\)). This gives an exact certificate transport rule for this subproblem, subject to the stated parameter bindings.

### Current code and tests

- `src/tessera_core/cot02_optimality.py`: candidate generation, independent KKT verifier, source/target binding, and load/area scaling transport.
- `tests/test_cot02_optimality.py`: baseline global-optimum witness, exact scaling transport, load/geometry/bound mismatch abstention, and dual-multiplier tampering rejection.
- `tests/test_cot02_single_member_loss.py`: topology negative tests from the first COT-02 stage.

This is a convex research sub-benchmark, not the full original sizing formulation. It omits stress constraints, code checks, buckling, nonlinear effects and active area-bound multipliers. The certificate proves optimality only for the declared volume/compliance problem.


### Revision and dependency binding

The certificate carries a target revision identifier, a geometry/material/support fingerprint (including member ordering because the area vector is positional), the target load and problem-parameter digest, a candidate-area digest, a supported schema/proof-basis identifier, and a fixed verifier-identity token. Tests corrupt each of these bindings and require ABSTAIN. The SLSQP optimizer is recorded for provenance but is not trusted by the proof checker and is not a logical dependency of the KKT optimality claim.

The verifier token is a version identifier, not a cryptographic attestation of a deployed binary. Production CAL integration still needs an authenticated verifier artifact digest, source-complete dependency closure, and a revision-bound evidence envelope. Those are not claimed as completed by this research prototype.


## 8. M0-M3 recovery comparison

The next-stage benchmark is implemented in `src/tessera_core/cot02_recovery_benchmark.py`:

| Method | Target optimizer calls | Recovery operation |
|---|---:|---|
| M0 — cold solve | 1 | Solve target from fixture initial areas |
| M1 — warm start | 1 | Solve target from source optimum |
| M2 — sensitivity candidate | 0 | Scale source areas, reconstruct target KKT evidence, independently verify |
| M3 — certificate transport | 0 | Apply the declared exact transformation, then independently verify transported evidence |

For all methods, the target has the same load-scaled area bounds and displacement limit. M2 deliberately reconstructs the target multiplier and target KKT envelope from target FE quantities; M3 transports the source multiplier and certificate through the proved scaling map. Both remain subject to the independent target verifier.

The runner records:
- source solve time;
- target candidate-generation plus initial-verification time (or transformation plus initial verification);
- a separate repeated independent-verification time;
- provenance-digest construction time;
- optimizer calls, target solves avoided, verification status and objective.

The first timing field for M0/M1 includes the solver's mandatory initial verification and must not be misreported as pure optimizer time. These are single-run descriptive timings. A performance claim requires repeated runs, medians and dispersion, plus a consistent accounting of candidate, verification and provenance costs.

The tests assert PASS for all four methods, zero target optimizer calls for M2/M3, one target optimizer call for M0/M1, and objective agreement. They intentionally do not assert wall-clock speed or a speedup factor. The benchmark's M2/M3 advantage is currently a reduction in target optimizer calls, not yet an established end-to-end runtime advantage.

**Scope warning:** this is an exact one-parameter scaling family. It does not show that arbitrary geometry, material, topology, load-pattern, constraint or code changes admit a sensitivity or certificate transport map. Those cases must recompute, use another separately proved transformation, or ABSTAIN.


## 9. Repeated timing and non-scaling rejection

`run_cot02_repeated_benchmark` runs the complete M0-M3 experiment repeatedly, discards optional warmups, retains raw samples, and reports median, sample standard deviation, minimum and maximum for:
- candidate generation / transformation plus initial verification;
- repeated independent verification;
- provenance-digest construction;
- total target recovery cost (the sum of the preceding three measured stages).

The source solve is reported separately in each raw sample. M0/M1 candidate-stage timing includes the solver's mandatory initial verification, so it is not pure optimizer time. Compare total recovery cost rather than optimizer time alone. Timing remains descriptive and environment-dependent; no CI speed threshold is asserted.

Negative transfer tests now change geometry, elastic modulus, load application node, displacement limit, and target area bounds independently. Every case must return ABSTAIN. This is an explicit boundary test: the proved map is only positive scalar load/area scaling with fixed geometry, material, supports, displacement limit and proportionally scaled area bounds. It does not license reuse across general design changes.

No repeated timing numbers are claimed from this commit: the code and tests are committed, but CI execution is required for correctness, and an actual benchmark run is required before reporting measured medians or speedups.


The GitHub Actions workflow now has a separate `cot02-recovery-benchmark` job. It runs two discarded warmups followed by seven measured repetitions on Python 3.12 and uploads the raw JSON result as the `cot02-m0-m3-repeated-benchmark` artifact (30-day retention). This job is observational: it does not impose a timing threshold or make performance a merge gate.
