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

`delta(A) = sum_i N_i^2 L_i / (E P A_i)`.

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

`(sum_i L_i A_i)(sum_i N_i^2 L_i/(E P A_i)) >= (sum_i |N_i| L_i/(sqrt(E P)))^2`.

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

`partial delta / partial A_i = -N_i^2 L_i / (E P A_i^2)`.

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


## Area-cap correction — three-regime value function

A feasibility audit identified that the first diagonal area-cap threshold is
not the true infeasibility boundary. Below the first cap, the common-scaling
candidate is no longer feasible, but other designs remain feasible.

Use normalized member ratios (x_i=A_i/A_{i0}) and weights
(w_i=L_iA_{i0}). For this benchmark,

- (w_1=1/750), (w_2=w_3=13/6000);
- (V(A)=w_1x_1+w_2x_2+w_3x_3);
- (delta(A)=	frac12(w_1/x_1+w_2/x_2+w_3/x_3));
- the normalized upper ratios are (U_1=9) for the bottom chord and
  (U_2=18/\sqrt{13}\approx4.992301766) for each diagonal.

The first active-set transition is

`delta_cap = delta0/U2 ≈ 0.5675404785 mm`.

The true feasibility boundary is attained when all three members reach
their upper area bounds:

`delta_min = 1/2 * (w1/U1 + 2*w2/U2) = (8 + 13*sqrt(13))/108000 m ≈ 0.5080756165 mm`.

The corrected global optimum has three regimes:

1. **Inactive serviceability**, `delta >= delta0`: `x=(1,1,1)`,
   `V*=V0`.
2. **Common scaling**, `delta_cap <= delta < delta0`:
   `x1=x2=x3=delta0/delta`,
   `V*=V0*delta0/delta`.
3. **Diagonal caps active**, `delta_min <= delta < delta_cap`:
   `x2=x3=U2` and
   `x1=w1/(2*delta - 2*w2/U2)`,
   `V*=w1*x1+2*w2*U2`.

For `delta < delta_min`, no design can satisfy the displacement requirement
under the three member-area upper bounds. The earlier `0.56754 mm` value
is therefore an active-set transition, not the true feasibility boundary.

In the diagonal-cap regime, the KKT multiplier for the serviceability
constraint is `lambda*=2*x1^2` under the normalized Lagrangian convention.
This sensitivity expression is implemented in Python; its derivative/subgradient
interpretation remains a separate formal proof obligation.

The Python implementation and regression suite were corrected accordingly.
Do not use the earlier two-regime feasibility statement or the old
`MIN_FEASIBLE_DISPLACEMENT_M` formula.


## Explicit nonclaims

- No geometry variable theta is optimized here.
- No buckling, imperfection, connection, material nonlinearity or design-code resistance is certified.
- No physical-model adequacy is established by solver agreement.
- No universal bilevel optimality theorem is proved.
- No G-UCT history-reuse theorem for changing physical revisions is added by this benchmark alone.
