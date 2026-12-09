# M3 — Integrated Structural Production Workflow

**Status:** Demonstration vertical slice executed in Deepnote and regression-tested in CI  
**Implementation:** `src/tessera_core/production.py`

## What is integrated

The M3 fixture connects:
1. immutable project revision from the M2 SQLite store;
2. parameterised structural input and generated analytical model;
3. OpenSeesPy 3.8.0.0 solver adapter;
4. independent direct-stiffness reference calculation;
5. CAL reconciliation and fail-closed verification gate;
6. gross steel member quantities;
7. revision-bound evidence and execution fingerprints;
8. review report with explicit engineer-approval boundary.

The workflow is headless. No graphical interface is required to execute the demonstration. Workflow task events and typed task outputs are persisted in the same project SQLite database; a new workflow instance can recover cached outputs after a process restart.

## Demonstration model

A simple, statically determinate, three-member 2D triangular truss:
- span: 4.0 m;
- apex rise: 3.0 m;
- uniform gross member area: 0.001 m²;
- elastic modulus: 200 GPa;
- apex vertical load: 100 kN;
- steel density for quantity illustration: 7,850 kg/m³;
- pin support at node 1 and vertical roller at node 2.

This is a software integration fixture, not a building design or a code-compliant member-sizing exercise.

## Executed Deepnote experiment

Notebook project: `CAL-VILLA-QUANTITY-001 — Revision and Evidence Demo`  
Notebook ID: `6f4aa6f728f14b36ba5a9a392a3467a6`  
Initial Deepnote run ID: `abde25f7-41fd-482a-addc-2d95581b5579`  
Durable-restart Deepnote run ID: `3aae3409-1f59-4a3a-9751-afbb4990a6f2`

Observed:
- Initial revision completed all workflow tasks.
- OpenSeesPy and direct-stiffness outputs reconciled within the configured tolerances.
- Evidence integrity verified and linked to the exact project revision.
- Initial gross steel volume: 0.011211102550927977 m³.
- Illustrative steel mass: 88.00715502478462 kg.
- Increasing apex load from 100 kN to 125 kN created a new revision.
- The analytical model and quantity takeoff were reused from cache; solver, reference, CAL, evidence and report tasks reran.
- The previous execution became STALE and the new execution was CURRENT.
- Setting member area to zero caused model generation to fail and blocked solver, reference, quantities, CAL, evidence and report.
- A second workflow instance was started after closing and reopening the file-backed SQLite project store. It recovered 29 workflow events and 11 cached task outputs. Model, solver, reference, quantities and CAL handlers did not execute again; only revision/run-specific evidence and report handlers ran.
- After restart, a further load-only revision successfully reused the cached model (including integer node identifiers and tuple coordinates) while rerunning solver, reference and CAL. This checks that persistent cache serialization preserves the data types required by the structural adapter.

The quantity is gross prismatic member volume only. It excludes connections, gussets, bolts, welds, fabrication waste, coatings and secondary steel.

## CI verification

GitHub Actions run `48077740169` passed on Python 3.12 and 3.13. The suite reported **30 passed** on Python 3.12; both matrix jobs completed successfully.

## Engineering and software boundaries

- The direct-stiffness reference is an independent numerical implementation, but shares the same idealised geometry, material and boundary-condition assumptions. It is not independent physical validation.
- CAL checks numerical agreement; it does not perform Eurocode, AISC or other design-code checks.
- No buckling, member resistance, connection, serviceability, fire, robustness or constructability checks are claimed.
- Evidence hashes establish payload integrity comparison, not digital signatures or proof of engineering correctness.
- The report state is `READY_FOR_ENGINEER_REVIEW`, not approved or issued.
- The geometry and loads are synthetic. No real building data or customer project was used.

## M3 next acceptance steps

1. Replace the fixed fixture with a user-editable, typed project parameter schema.
2. Add structural-model validation for load paths, restraints, connectivity, units and model completeness.
3. Add independent design checks and an explicit code/ruleset version boundary.
4. Add an ETABS adapter comparison on a carefully specified benchmark, while treating software-to-software agreement as corroboration rather than physical ground truth.
5. Qualify SQLite backup/restore and concurrent access behaviour; current persistence is a local single-node baseline.
6. Expose task lineage, changed objects, stale evidence and review decisions to the future dashboard.
