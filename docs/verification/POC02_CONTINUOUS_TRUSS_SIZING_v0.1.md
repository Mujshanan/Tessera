# POC-02 — Continuous Truss Area Sizing v0.1

## Purpose

Demonstrate a reproducible parametric sizing loop on the canonical three-member 2D truss. Geometry, material, supports and load remain fixed; only the three member cross-sectional areas vary.

This is an optimization-workflow proof of concept. It is not a structural design-code implementation or a design recommendation.

## Mathematical problem

For member areas (A_i), member lengths (L_i), and the loaded-node vertical displacement (u_{y,L}):

[
\min_{A_1,A_2,A_3}\quad V=\sum_{i=1}^{3}L_iA_i
]

subject to the explicitly illustrative constraints:

[
2.0\times10^{-4}\leq A_i\leq3.0\times10^{-3}\quad [\mathrm{m^2}]
]

[
|u_{y,L}|\leq 3.0\times10^{-3}\quad [\mathrm{m}]
]

[
\frac{|N_i|}{A_i}\leq100\quad [\mathrm{MPa}]
]

The stress ceiling is a symmetric numerical constraint on absolute axial stress. It is not a material resistance model, compression buckling check, effective-length calculation, code allowable, or safety factor. The displacement limit is also a demonstration value, not a serviceability limit taken from a design standard.

## Execution and verification

1. Validate the canonical input and confirm it is supported by the current OpenSeesPy adapter.
2. Construct a candidate canonical model with a distinct section record for each member area.
3. Rebuild and solve the OpenSeesPy model for every unique SLSQP candidate.
4. Evaluate volume, loaded-node vertical displacement and each member's absolute axial stress.
5. Treat failed analysis or invalid numerical candidates as infeasible.
6. Run SLSQP with explicit area bounds and scaled inequality constraints.
7. Rebuild the selected candidate and compare OpenSeesPy against the independent NumPy direct-stiffness solution.
8. Mark the result successful only when the optimizer reports success, constraints are satisfied, and the final solver comparison passes.

The result retains both the input model fingerprint and the fingerprint of the selected candidate model, selected areas, objective, physical constraint margins, candidate history and solver-comparison errors. The optimizer uses an explicit 0.1% interior buffer on the demonstration displacement and stress limits to avoid searching exactly on a numerically sensitive boundary. This is an optimization-conditioning setting, not a code-prescribed safety factor. The final normalized constraint check uses a 1e-9 feasibility tolerance; reported physical margins remain relative to the original declared demonstration limits. The buffer fraction is stored in the problem definition. The candidate fingerprint identifies the exact canonical model with the optimized section areas; it is distinct from the unchanged input-model fingerprint. Expected candidate-level numerical failures are recorded as infeasible, while unexpected programming errors are allowed to surface rather than being silently converted into infeasibility.

## Expected benchmark behaviour

For the symmetric 100 kN fixture, the member axial forces are statically determined by equilibrium for this determinate truss. Under the illustrative 100 MPa stress ceiling, the corresponding stress-based minimum areas are approximately:

- Bottom chord: 333.33 mm².
- Each diagonal: 600.93 mm².

At those areas, the linear-elastic model's loaded-node vertical displacement is approximately 2.83 mm. This is an analytical expectation for the synthetic benchmark, not an independently measured result. CI must execute the implementation and tests before this POC is considered verified.

## Dependencies

- NumPy for numerical arrays.
- SciPy SLSQP for constrained continuous optimization.
- OpenSeesPy for candidate analysis.
- Existing NumPy direct-stiffness implementation for independent final numerical comparison.
- pytest for regression tests.

## Explicit exclusions

- No code-specific tensile or compressive resistance.
- No member buckling, local slenderness, section classification, imperfections or connection checks.
- No multiple load cases or load combinations.
- No discrete catalogue selection.
- No geometry optimization.
- No ETABS write integration.
- No physical test correlation or engineering approval.

## Acceptance gate

POC-02 is acceptable only when CI passes on supported Python versions, the feasible benchmark returns a successful independently verified candidate, invalid inputs are rejected, and the deliberately infeasible stress case is not reported as successful. The PR remains unmerged until reviewed.
