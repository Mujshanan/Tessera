# OpenSeesPy adapter benchmark v0.1

## Status
Executed successfully in the CAL-VILLA-QUANTITY-001 Deepnote project. OpenSeesPy 3.8.0.0 installed in Python 3.13.18.

## Verification fixture
2D elastic cantilever, 3.0 m span, 10 kN downward tip point load, E = 200 GPa, I = 8.1e-6 m^4, A = 0.01 m^2. Runs with 1, 2 and 4 elasticBeamColumn elements.

## Independent reference
Euler–Bernoulli closed form:
- tip deflection = -P L^3 / (3 E I) = -0.05555555555555555 m
- tip rotation = -P L^2 / (2 E I) = -0.027777777777777776 rad
- vertical support reaction = +P = 10000 N

## Executed outcome
All three mesh configurations passed:
- deflection error < 1e-9 m
- rotation error < 1e-9 rad
- support reaction error < 1e-6 N

Largest observed reaction error: 1.4551915228366852e-11 N. Deflection and rotation errors were reported as zero at displayed precision.

## Provenance
Model fingerprint: fe72cc12895b6cf48603e4c6c330871d86f4b0f993b6bafda75c98499422587d
Solver: OpenSeesPy 3.8.0.0
Python: 3.13.18
Deepnote run: 3441468c-b18a-40fc-9c58-cde0c6ba978a

## Boundaries
This verifies one linear elastic Euler–Bernoulli beam benchmark. It does not validate general frame/truss behaviour, nonlinear analysis, stability, material models, design-code checks, IFC import, or professional engineering approval. The notebook benchmark currently provides the executed evidence; the reusable adapter source is a separate implementation artifact and requires its own import/regression test before production use.

## Next gate
Integrate the solver adapter as a versioned workflow task, record model/solver/adapter/environment fingerprints, and independently test additional element families and load/support cases. Keep design-code checking separate from analysis.
