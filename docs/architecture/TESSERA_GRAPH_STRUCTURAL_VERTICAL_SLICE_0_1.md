# Graph-native structural vertical slice 0.1

**Status:** implemented as a draft integration prototype on the node-graph contract branch. It is not a production structural-design approval system.

## Purpose

This milestone connects Tessera's canonical typed graph and GraphRuntime to the existing three-member 2D truss production fixture. It demonstrates that the graph is executable through registered operations, while preserving the existing solver, independent reference calculation, CAL boundary, revision store and engineer-review hold.

## Executable graph

Structure input → Model generation ──┬──> CAL admission ──┬──> OpenSeesPy
                                     │                    └──> Direct-stiffness reference
                                     └──> Steel quantities
                                                            │
CAL admission + solver result + independent reference ────┘
                                │
                         CAL reconciliation
                                │
                  Revision-bound evidence record
                                │
                     Engineer-review report

The load-case input is a separate source node from the structural input. This is intentional: a load-only revision should not invalidate an unchanged structural model or gross quantity takeoff. A section or geometry change must invalidate the model and its dependants.

## Trust and evidence boundaries

- Graph nodes resolve only to repository-owned, explicitly registered implementations. The graph does not supply Python source or import paths.
- CAL admission occurs before solver and reference dispatch when an external CAL gate is configured.
- OpenSeesPy and the direct-stiffness reference are separate operations.
- The reconciliation node fails closed unless CAL returns VERIFICATION_PASSED.
- Evidence binds the exact project revision, graph fingerprint, solver identity, rules fingerprint, solver-result fingerprint, reference-result fingerprint and result-bundle fingerprint.
- The execution record's result fingerprint includes the graph fingerprint and computed result bundle.
- Evidence and report nodes are blocked when reconciliation fails or abstains.
- The report remains AWAITING_ENGINEER and READY_FOR_ENGINEER_REVIEW. No graph node can grant professional approval or issue a construction release.

The graph fingerprint is included in Tessera's evidence/result binding. The current CAL sidecar admission protocol does not yet carry a distinct graph-fingerprint field; this prototype must not be described as a CAL-signed graph attestation. A future protocol revision should add and validate that binding end-to-end.

## Tests

tests/test_graph_production.py covers:

1. End-to-end graph execution and graph-bound evidence.
2. Load-only revision: reuse unchanged structure/model/quantity outputs and rerun dependent analysis.
3. Section-property revision: invalidate structure, model and quantities.
4. Corrupted solver output: reconciliation fails and evidence/report are blocked.
5. External CAL PASS with a valid ledger closure and engineer-review hold.
6. Authorization denial: solver and reference execution are blocked before dispatch.

## Limitations

- The example is a three-member 2D truss integration fixture, not a general structural solver or code checker.
- Primitive object ports do not yet enforce rich engineering schemas, dimensional algebra or coordinate frames.
- The graph is built per revision/run for this vertical slice; durable graph-template storage and UI editing are separate work.
- The current graph runtime uses trusted in-process handlers. It is not a sandbox for agent- or user-supplied code.
- The external CAL protocol currently binds the structural model, load case, tolerances, solver/verifier artifacts and result payload; graph fingerprint binding is retained in Tessera's evidence but is not yet a CAL-sidecar attestation field.
- Numerical reconciliation does not establish code compliance, physical model adequacy, buckling resistance, connection design or professional approval.

## Acceptance gate before visual editor work

- All graph and existing production tests pass on supported Python versions.
- External CAL admission and verification tests pass.
- A changed solver result cannot reach evidence/report.
- Revision invalidation tests demonstrate selective reuse and recomputation.
- The PR remains draft until the workflow is reviewed; no merge is implied by these tests.
