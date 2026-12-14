# Project-bound structural vertical slice 0.1

This slice connects the canonical graph runtime to the existing M3 structural
production workflow without replacing its proven responsibilities.

## Execution path

`ProjectVersionStore` immutable Revision
→ revision-bound canonical graph
→ registered production node
→ `TrussProductionWorkflow`
→ OpenSeesPy + independent direct-stiffness reference
→ CAL admission / verification through the existing sidecar adapter when
configured
→ revision-bound execution and evidence records
→ engineer review report.

## Identity and stale-revision behaviour

- The graph carries `project_id` and `graph_revision`.
- Its source contract includes the immutable revision snapshot fingerprint and
  revision schema version; these contribute to the graph fingerprint.
- The revision ID and run ID are explicit typed external inputs with provenance
  declarations.
- The adapter re-reads the revision and checks its project and snapshot hash.
- The existing production workflow independently verifies project ownership
  and selected branch-head identity before loading the snapshot.
- A stale branch revision fails before OpenSeesPy and the independent reference
  are dispatched.
- The production workflow records solver, rules, result, execution and evidence
  fingerprints against the same project/revision/run identity.

## CAL boundary

This graph node declares graph-level CAL policy `exempt` only because the
wrapped production workflow already owns a stronger domain-specific two-phase
CAL path: durable admission before solver dispatch and independent verification
after solver/reference execution. The node is not a way to bypass CAL. When a
CAL gate is configured, the existing production adapter remains responsible
for fail-closed admission and verification. A future CAL graph adapter must
replace this explicit nested boundary only after it can prove equivalent
pre-dispatch authorization and evidence closure.

## Release semantics

Graph runtime release readiness now also requires every graph task to succeed.
A failed node cannot yield `READY_FOR_ENGINEER_REVIEW` merely because graph-level
CAL was not requested. The production report separately remains
`AWAITING_ENGINEER`; no graph or CAL result constitutes professional approval
or construction release.

## Scope limits

This is one vertical-slice adapter around the three-member 2D truss fixture. It
does not yet provide a general TCEM snapshot resolver, multi-node structural
domain graph, durable distributed scheduler, sandboxed workers, general IFC
execution, design-code verification, or engineer identity/approval service.

## API entry point

Import the adapter explicitly from `tessera_core.structural_graph` rather than from the `tessera_core` package root. This keeps solver imports out of the lightweight core package path, which is also used by the isolated CAL sidecar.

```python
from tessera_core.structural_graph import run_truss_revision

result = run_truss_revision(
    version_store,
    project_id="PROJECT-001",
    revision_id=revision_id,
    run_id="RUN-001",
    branch="main",
    cal_gate=cal_gate,
)
```
