# POC-01 Canonical-to-Solver Verification Record v0.2

## Purpose

Verify that the canonical 2D truss fixture converts to the existing OpenSeesPy adapter input without changing the numerical model, then compare OpenSeesPy with the independent NumPy direct-stiffness reference.

## Execution path

1. Construct the immutable canonical fixture using `three_member_truss()`.
2. Validate the canonical data.
3. Convert it using `to_opensees_truss_adapter_dict()`.
4. Run the existing `compare_solvers()` routine on the converted model.
5. Compare displacements, reactions and member axial forces.
6. Repeat at 125 kN to check linear scaling for this linear-elastic fixture.

## Acceptance tolerances

- Maximum nodal displacement difference: 1e-10 m.
- Maximum reaction difference: 1e-5 N.
- Maximum member axial-force difference: 1e-5 N.
- Baseline support vertical reactions: 50 kN each.
- Baseline bottom-chord force: approximately +33.333 kN (tension positive).
- Baseline diagonal forces: approximately -60.093 kN each (compression negative).

## Interpretation

Passing establishes numerical equivalence between the canonical-to-adapter conversion path and the existing independent solver comparison for this fixture. It does not independently validate the physical modelling assumptions: both solvers use the same idealized pin-jointed linear-elastic truss model.

The 125 kN case is a scaling regression, not an additional independent physical benchmark.

## Limitations

No design-code resistance checks, member buckling checks, imperfections, connection behaviour, physical test correlation, ETABS transfer or engineering approval are included.
