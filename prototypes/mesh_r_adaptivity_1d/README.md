# 1D axial-bar r-adaptivity reference benchmark (v0.1)

## Purpose

Establish a deterministic numerical reference before introducing an ML mesh
proposer. The benchmark compares uniform node placement with a classical
curvature-monitor equidistribution baseline on a one-dimensional axial bar.
Both methods retain the same number of elements and chain connectivity.

This is an experimental reference package, not a production solver, a general
mesh generator, or an implementation of CAL. It contains no ML model.

## Manufactured problem

On `x in (0,L)`, solve

`-(EA u')' = f(x)`, `u(0)=0`, and `EA u'(L)=EA`,

with constant positive `EA` and

`u*(x) = L [xi + alpha xi^2 (1-xi)^2]`, `xi=x/L`.

The corresponding data are

`f(x) = -(EA alpha/L) [2 - 12 xi + 12 xi^2]`,

`N(x)=EA u*'(x)=EA [1 + alpha(2 xi - 6 xi^2 + 4 xi^3)]`.

The right-end traction is `EA`. The exact force is reconstructed independently
from equilibrium, `N_hat(x)=T_L + integral_x^L f(s) ds`, without using the FEM
solution. The initial benchmark uses one constant material and a smooth
manufactured field. Discontinuous material interfaces and localized load
families are intentionally deferred to v0.2.

## FEM and certificate

The solver uses conforming linear elements (P1), exact two-point Gauss
integration for the quadratic body load, and a deterministic tridiagonal solve.
The reference certificate uses the one-dimensional constitutive-relation error
(CRE):

`eta_CRE^2 = integral_0^L (N_hat - EA u_h')^2 / EA dx`.

Because the reconstructed force is exactly equilibrated and statically
admissible for this manufactured 1D problem, the Prager-Synge identity gives
`||u-u_h||_E <= eta_CRE`. For this particular manufactured family the force
reconstruction is exact, so the CRE equals the benchmark energy error up to
floating-point quadrature error. This is a deliberately transparent reference
case; it must not be generalized to multidimensional CRE reconstruction.

The verifier binds the certificate to problem, realized mesh, solution and a
dependency-closure digest. A missing or stale binding returns `ABSTAIN`; a
mathematically understated bound returns `FAIL`; a valid recomputation returns
`PASS`. The prototype uses SHA-256 for deterministic identity only. It does not
provide signatures, trusted-key policy, external anchoring, durable CAL ledger
storage, or a production trust boundary.

## Baselines

- `uniform_mesh`: equal element lengths.
- `classical_monitor_mesh`: fixed-topology equidistribution using
  `M(x)=m0+|u''(x)|^(1/3)`. This monitor is derived from the declared
  manufactured problem and is therefore an oracle-informed classical baseline,
  not a claim about a fully practical adaptive estimator.

The comparison is at equal element count. The benchmark reports actual energy
error (known only because this is a manufactured case), CRE upper bound,
certificate verdict and mesh identity. It does not claim ML superiority.

## Run

From this directory:

```bash
python run_benchmark.py
```

Run tests from the repository root:

```bash
python -m pytest -q tests/test_mesh_r_adaptivity_1d.py
```

## Current limitations

- One-dimensional, linear-elastic, static axial bar only.
- Constant positive `EA`; no material interfaces yet.
- Fixed connectivity; no h-refinement or coarsening.
- Smooth polynomial manufactured solution; no singularity or discontinuous load.
- The classical monitor uses known manufactured curvature.
- Floating-point quadrature is deterministic but not interval-arithmetic certified.
- The verifier is a benchmark oracle, not CAL Verify integration.
- No ML proposer, training data, or performance claim.

## Next extensions

1. Add piecewise-constant `EA` with interfaces pinned to nodes and piecewise
   polynomial loads, preserving exact force equilibrium.
2. Add a localized-load manufactured family and an independently derived
   reference solution.
3. Add interval-enclosed quadrature and conservative rounding for a machine-
   checkable bound.
4. Add revision-transition and cumulative-relocation-slack tests.
5. Only after these checks are stable, add a Mesh ML proposer as a separate
   untrusted proposal source.


## v0.2 material-interface extension

`piecewise_bar.py` adds a second manufactured problem with piecewise-constant
positive `EA`. Material interfaces are explicit problem dependencies and must
coincide with mesh nodes. The exact axial force is continuous across interfaces
and is defined independently of the FEM solution; the displacement is obtained
by integrating `N(x)/EA(x)` region by region.

The added tests cover interface alignment, positive element lengths, continuous
equilibrated force, independent FEM solution, CRE-versus-manufactured-energy
comparison, material-revision invalidation and understated-bound rejection.

This remains a controlled 1D reference. The exact force is analytically
available, quadrature uses fixed Gauss rules, and the numerical result is not
yet interval-enclosed. Do not describe this as a general material-interface
reconstruction or production CAL certificate.


## v0.3 localized manufactured-load extension

The piecewise-material fixture now includes a compactly supported, smooth
localized contribution to the equilibrated axial force. Its derivative defines
the localized body-load contribution. The localized interval endpoints are
explicit breakpoints and must coincide with mesh nodes, just like material
interfaces; this prevents quadrature elements from silently crossing a
piecewise-definition boundary.

The extension tests support localization, mesh alignment, CRE against the
manufactured energy error, and certificate invalidation after a load-amplitude
revision. The force remains analytically available in this controlled fixture;
this is not yet interval-enclosed arithmetic or a practical estimator for
unknown localized loads.
