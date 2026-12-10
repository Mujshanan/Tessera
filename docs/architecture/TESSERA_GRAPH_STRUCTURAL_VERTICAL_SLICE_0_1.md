# Graph-native structural vertical slice 0.1

**Status:** implemented as a draft integration prototype on the node-graph contract branch. It is not a production structural-design approval system.

## Assurance-boundary threat model

The cross-cutting threat model and adversarial review checklist are defined in [`CAL_ASSURANCE_BOUNDARY_THREAT_MODEL_0_1.md`](../assurance/CAL_ASSURANCE_BOUNDARY_THREAT_MODEL_0_1.md). The current fixture demonstrates only the subset listed below; it does not close circular-grounding, nonconvex-boundary, representation-drift, full context-regime, or unmodeled-risk threats.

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
- A real external CAL gate is mandatory for this graph production workflow. If CAL is absent, unavailable or unauthorized, admission abstains/fails and solver, reference, evidence and report nodes are blocked.
- CAL admission occurs before solver and reference dispatch.
- OpenSeesPy and the direct-stiffness reference are separate operations.
- The reconciliation node fails closed unless CAL returns VERIFICATION_PASSED.
- Evidence binds the exact project revision, graph fingerprint, solver identity, rules fingerprint, solver-result fingerprint, reference-result fingerprint and result-bundle fingerprint.
- The execution record's result fingerprint includes the graph fingerprint and computed result bundle.
- Evidence and report nodes are blocked when reconciliation fails or abstains.
- The report remains AWAITING_ENGINEER and READY_FOR_ENGINEER_REVIEW. No graph node can grant professional approval or issue a construction release.

The graph fingerprint is included in Tessera's evidence/result binding and in the CAL admission task inputs. The CAL engine computes its task input hash from those inputs and includes that hash in the immutable admission binding; the later verification event must match the same binding hash. The protocol does not yet expose the workflow fingerprint as a separate typed field; that is a future protocol refinement.

## Tests

tests/test_graph_production.py covers:

1. End-to-end graph execution and graph-bound evidence.
2. Load-only revision: reuse unchanged structure/model/quantity outputs and rerun dependent analysis.
3. Section-property revision: invalidate structure, model and quantities.
4. Corrupted solver output: reconciliation fails and evidence/report are blocked.
5. External CAL PASS with a valid ledger closure and engineer-review hold.
6. Missing CAL gate: admission abstains and solver/reference/evidence/report are blocked.
7. Authorization denial: solver and reference execution are blocked before dispatch.
8. Repeated CAL-gated runs with the same graph fingerprint create separate admissions and fresh solver/reference executions; no prior CAL verdict is reused.

## Limitations

- The example is a three-member 2D truss integration fixture, not a general structural solver or code checker.
- Primitive object ports do not yet enforce rich engineering schemas, dimensional algebra or coordinate frames.
- The graph fingerprint is stable across runs of the same project snapshot and changes when its literal structural/load inputs change. CAL admission, reconciliation and evidence nodes use explicit project/revision/run-scoped cache identities so prior authorizations or evidence cannot be reused. When the external CAL gate is enabled, solver and reference nodes are also run-scoped so the current admission is bound to a fresh execution rather than a cached prior result. Durable graph-template storage and UI editing are separate work.
- The current graph runtime uses trusted in-process handlers. It is not a sandbox for agent- or user-supplied code.
- The external CAL admission input hash includes the workflow fingerprint along with the structural model, load case and tolerances; the admission binding then governs result verification. The fingerprint is not yet a separate typed protocol field.
- There is no local numerical-reconciliation fallback in this graph workflow. Without the external CAL gate, it fails closed before solver dispatch.
- Numerical reconciliation does not establish code compliance, physical model adequacy, buckling resistance, connection design or professional approval.

## Acceptance gate before visual editor work

- All graph and existing production tests pass on supported Python versions.
- External CAL admission and verification tests pass.
- A changed solver result cannot reach evidence/report.
- Revision invalidation tests demonstrate selective reuse and recomputation.
- The PR remains draft until the workflow is reviewed; no merge is implied by these tests.


## Assurance context binding

The follow-on CAL Assurance Context Contract is defined in [CAL_ASSURANCE_CONTEXT_CONTRACT_0_1.md](../assurance/CAL_ASSURANCE_CONTEXT_CONTRACT_0_1.md). The exact validated context is stored in the admission node's canonical config (so it participates in the graph fingerprint and runtime cache identity) and is included with its canonical fingerprint in CAL task inputs; the verification response carries that fingerprint into Tessera's evidence context fingerprints.

For this fixture the context explicitly records an unsigned local revision root and a single parameter point. It makes no continuous-envelope or code-compliance claim. The context fingerprint protects identity and invalidation; it does not authenticate the source or prove the model assumptions.

