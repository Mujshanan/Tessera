# Structural node library 0.1 — M3 truss vertical slice

## Purpose

This slice replaces the single opaque production node with independently
registered, versioned operations in the canonical Tessera graph. It is still a
bounded three-member 2D truss workflow, not a general structural solver graph.

## Node catalogue

| Node ID | Implementation contract | Responsibility | Execution class |
|---|---|---|---|
| `project.revision.resolve@1` | `tessera.project.revision-resolver/1` | Validate project, immutable revision, snapshot fingerprint and selected branch head | IO |
| `structural.model.generate@1` | `tessera.structural.truss-model/1` | Validate snapshot structure/load data and generate analytical model | Pure |
| `cal.execution.admit@1` | `tessera.cal.execution-admission/1` | Obtain run-specific CAL authorization before solver dispatch | External |
| `structural.solver.openseespy@1` | `tessera.solver.openseespy-truss/1` | Execute production OpenSeesPy analysis | Solver |
| `structural.reference.direct-stiffness@1` | `tessera.reference.direct-stiffness/1` | Independently solve the same model and load | Solver |
| `structural.quantity.gross-steel@1` | `tessera.quantity.gross-steel/1` | Calculate gross member volume and mass | Pure |
| `cal.structural.verify@1` | `tessera.cal.structural-reconciliation/1` | Reconcile solver and reference results under declared tolerances | External |
| `evidence.execution.create@1` | `tessera.evidence.execution-record/1` | Create integrity-bound evidence and persist execution/evidence links | IO |
| `engineering.review.report@1` | `tessera.engineering.review-report/1` | Check evidence currency and prepare engineer review report | Pure |

All node implementations are explicitly registered by the host. Graph data
cannot import or execute arbitrary code. Every implementation uses run-scoped
caching so a new execution identity cannot reuse an earlier CAL admission,
solver run, or evidence write.

## Dependency graph

```mermaid
flowchart TD
  R[Resolve immutable revision] --> M[Generate analytical model]
  M --> A[CAL admission]
  A --> S[OpenSeesPy solver]
  A --> D[Independent direct stiffness]
  M --> Q[Gross steel quantities]
  S --> V[CAL reconciliation]
  D --> V
  V --> E[Revision-bound evidence]
  Q --> E
  M --> E
  E --> P[Engineer review report]
  Q --> P
  V --> P
```

The admission node is a hard predecessor of both numerical execution nodes.
If admission rejects or abstains, neither solver nor reference execution is
dispatched. Evidence and report nodes are downstream of successful verification.

## API

Import explicitly from the structural module:

```python
from tessera_core.structural_nodes import (
    build_truss_node_runtime,
    run_truss_node_graph,
)

runtime = build_truss_node_runtime(
    version_store,
    project_id="PROJECT-001",
    revision_id=revision_id,
    branch="main",
    cal_gate=cal_gate,
)
result = run_truss_node_graph(
    version_store,
    project_id="PROJECT-001",
    revision_id=revision_id,
    run_id="RUN-001",
    branch="main",
    cal_gate=cal_gate,
)
```

The compiled graph is pinned to one immutable revision. It checks the revision
identity and selected branch head before model generation. The runtime also
checks the graph revision before any node is run.

## Assurance and status semantics

- A configured CAL adapter must admit the exact project/revision/run/model/load
  binding before solver dispatch and verify solver/reference outputs afterwards.
- Without a CAL adapter, the workflow uses the repository's local numerical
  reconciliation path. That result is marked `LOCAL_PROTOTYPE` or
  `NOT_REQUIRED`, not a certified CAL PASS.
- The numerical reference is a separate direct-stiffness implementation, not a
  second invocation of OpenSeesPy.
- Evidence includes project/revision/run identity and hashes for model,
  solver identity, rules, load case, quantities and result closure.
- A branch-head move makes evidence stale and prevents review readiness.
- A successful report is `READY_FOR_ENGINEER_REVIEW` and
  `AWAITING_ENGINEER`; it is not professional approval or construction release.

## Explicit limits

This first node catalogue has only one structural family and one supported
project schema. It does not yet expose generalized TCEM object resolvers,
multi-load combinations, design-code checks, connection design, buckling,
nonlinear analysis, fabrication models, IFC round-tripping, durable distributed
workers, sandboxing, cancellation/retries, or engineer identity/signature
approval. The local SQLite version store remains single-process oriented.

## Acceptance gates for expansion

1. Keep each node's schema, units, provenance and implementation reference
   versioned and hash-bound.
2. Add golden vectors and negative/adversarial tests per node.
3. Require independent reference implementations for numerical nodes.
4. Keep CAL admission before any externally consequential computation and bind
   its ledger to exact node/graph/input hashes.
5. Keep evidence writes idempotent or uniquely run-scoped; never cache evidence
   writes across runs.
6. Add node contract compatibility and migration tests before publishing a
   reusable library package.
7. Add a second structural family only after this vertical slice remains green
   in the full IFC-enabled CI suite.
