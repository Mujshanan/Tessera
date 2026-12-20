# G-UCT BDC-01–04 — Certified parametric three-bar truss

## Status and scope

This is an analytical extension of the existing Tessera fixture
`TESSERA-TRUSS-3BAR-001`, not a replacement benchmark.

Pinned model:
- Nodes: (0,0), (4,0), (2,3) m.
- Members: bottom chord and two diagonals.
- Material: E = 200 GPa.
- Load: 100 kN downward at the apex.
- Supports: left node pinned; right node restrained vertically.
- Design variables: three member areas only.
- Geometry, connectivity, material, loading and supports are fixed.
- Illustrative absolute axial-stress limit: 100 MPa.
- Illustrative member-area bounds: 0.0002 to 0.003 m².

This is a linear-elastic, small-displacement, pin-jointed, statically determinate
truss benchmark. It is not a code design, buckling check, physical validation,
or general geometry-optimization result. The existing OpenSeesPy adapter and
NumPy direct-stiffness reference remain the numerical solvers.

## BDC-01 — State equation and unique response

For positive member areas, the assembled reduced stiffness matrix is positive
definite for this supported, nondegenerate triangular geometry. Hence the
quadratic potential

`Pi(u;A) = 1/2 u^T K(A) u - f^T u`

has a unique global minimizer satisfying

`K(A) u(A) = f`.

Because the truss is statically determinate, equilibrium fixes the member
forces independently of the areas:

- Bottom chord: N1 = +P/3 = +33.333333 kN.
- Each diagonal: N2 = N3 = -P sqrt(13)/6 = -60.092521 kN.

Member lengths are 4 m, sqrt(13) m, sqrt(13) m.

Using the unit-load / Castigliano identity, the downward apex displacement is

`delta(A) = sum_i N_i^2 L_i / (E P^2 A_i)`.

This is the selected scalar state response used by the serviceability constraint.
The complete displacement vector and reactions remain available from the
existing direct-stiffness/OpenSeesPy implementations.

## BDC-02 — Exact global area optimum

Let sigma = 100 MPa and define stress-minimum areas

`A_i0 = |N_i| / sigma`.

For the pinned fixture:

- A10 = 1/3000 m².
- A20 = A30 = sqrt(13)/6000 m².

The corresponding volume and displacement are exactly

`V0 = sum_i L_i A_i0 = 17/3000 m³`

`delta0 = delta(A0) = 17/6000 m`.

For allowable displacement delta, minimize

`V(A) = sum_i L_i A_i`

subject to stress bounds, area bounds and `delta(A) <= delta`.

Two regimes result.

### Inactive serviceability constraint: delta >= delta0

Stress constraints imply `A_i >= A_i0`; therefore `V(A) >= V0`.
The design `A=A0` is feasible, so it is globally optimal and
`V*(delta)=V0`.

### Active serviceability constraint: delta_min <= delta < delta0

Cauchy–Schwarz gives

`(sum_i L_i A_i)(sum_i N_i^2 L_i/(E P^2 A_i)) >= (sum_i |N_i| L_i/(sqrt(E) P))^2`.

For this fixture the right-hand side is `V0 * delta0`. Thus every feasible
design satisfies

`V(A) >= V0 * delta0 / delta`.

The common scaling

`A_i*(delta) = A_i0 * delta0 / delta`

attains equality in Cauchy–Schwarz and satisfies the displacement constraint
at equality. It is therefore globally optimal, provided the area upper bounds
are respected.

The equal upper area limit defines

`delta_min = delta0 * max(A_i0) / A_max ≈ 0.567540 mm`.

Below this limit the benchmark is infeasible. The closed-form value function is

`V*(delta) = V0 * max(1, delta0/delta)`

on the feasible interval `delta >= delta_min`.

This proof establishes global optimality for this narrowly defined model,
not for arbitrary trusses or for the earlier geometry-variable bilevel program.

## BDC-03 — Sensitivity

The exact partial derivatives of the selected state response are

`partial delta / partial A_i = -N_i^2 L_i / (E P^2 A_i^2)`.

They are strictly negative: increasing any member area decreases the apex
displacement in this determinate linear-elastic benchmark.

The Python tests compare these analytic derivatives against central finite
differences. That is a numerical regression check, not a replacement for the
analytic derivation.

## BDC-04 — Value function and shadow price

For `delta < delta0`:

`dV*/ddelta = -V0 delta0 / delta^2`

and the serviceability multiplier under the Lagrangian convention
`L = V + lambda (delta_response - delta_allowable)` is

`lambda* = V0 delta0 / delta^2`.

For `delta > delta0`, serviceability is inactive and `lambda*=0`.

At `delta=delta0`, the value function has a kink. A unique derivative and
unique multiplier must not be reported. The one-sided derivatives are
`-V0/delta0` and `0`; the corresponding multiplier subgradient interval is

`[0, V0/delta0]`.

The implementation explicitly reports this interval rather than inventing
a unique shadow price at the active-set transition.

## Certificate and optimality gap

For a feasible candidate A, the analytic lower bound is

`L(delta)=V*(delta)`.

The candidate's absolute optimality gap is

`G = V(A) - L(delta) >= 0`.

The closed-form optimum attains zero gap. For a floating-point optimizer
candidate, the gap is a benchmark-specific mathematical lower-bound
comparison; it is not a validated interval certificate unless input and
arithmetic rounding are also enclosed. A production CAL certificate must
bind the exact model fingerprint, assumptions, solver output, numerical
residuals, and independent checker result.

## Four-bridge status

| Bridge | Established for this benchmark |
|---|---|
| State equation | Unique linear-elastic equilibrium under positive-definite reduced stiffness |
| Shadow price | Piecewise exact multiplier relation; kink handled by interval |
| Value function | Exact piecewise global optimum |
| Certificate / gap | Analytic lower bound and zero-gap optimum for the pinned model; numerical candidates still require independent verification |

## Explicit nonclaims

- No geometry variable theta is optimized here.
- No buckling, imperfection, connection, material nonlinearity or design-code resistance is certified.
- No physical-model adequacy is established by solver agreement.
- No universal bilevel optimality theorem is proved.
- No G-UCT history-reuse theorem for changing physical revisions is added by this benchmark alone.
