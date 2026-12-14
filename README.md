# Tessera

**AI-operated engineering production platform for structural and multidisciplinary engineering workflows.**

Tessera coordinates parametric engineering models, reusable workflow templates, specialist applications, optimisation, project revisions and documentation. AI agents operate approved workflows; specialist engineering software performs calculations; CAL independently verifies declared obligations; engineers retain professional judgement and approval authority.

## Core principle

**AI proposes and coordinates. Deterministic engineering systems calculate. CAL verifies. Engineers approve.**

## Repository status

The M1–M3 software baseline is integrated on `main`. M4.1 (canonical engineering identity and IFC staging import) is under review in [PR #30](https://github.com/Mujshanan/Tessera/pull/30), with source-integrity and extraction-accounting hardening in its follow-up [PR #32](https://github.com/Mujshanan/Tessera/pull/32). The current hardening branch passes 82 tests on Python 3.12 and 3.13 (one optional IFC integration skip in each standard job) and 83 tests with IfcOpenShell 0.8.5 installed. This remains a limited prototype, not a production engineering platform or design-code verification system.

- [Master development roadmap](docs/roadmap/TESSERA_MASTER_DEVELOPMENT_ROADMAP.md)
- [Detailed development plan (2026-12-09)](docs/roadmap/DETAILED_DEVELOPMENT_PLAN_2026-12-09.md)
- [Implementation baseline](docs/architecture/IMPLEMENTATION_BASELINE_2026-12-08.md)
- [Repository layout](docs/architecture/REPOSITORY_LAYOUT.md)
- [Prototype archive](prototypes/README.md)
- [Milestone 1 core integration verification](docs/verification/MILESTONE_1_CORE_INTEGRATION_2026-12-08.md)
- [Milestone 2 engineering version control](docs/architecture/MILESTONE_2_ENGINEERING_VERSION_CONTROL.md)
- [Milestone 3 structural production verification](docs/verification/MILESTONE_3_STRUCTURAL_PRODUCTION_2026-12-08.md)
- [ETABS read-only adapter boundary](docs/architecture/ETABS_READ_ONLY_INTEGRATION_SPIKE_2026-12-08.md)
- [CAL structural integration contract](docs/architecture/CAL_STRUCTURAL_INTEGRATION_0_1.md)
- [M4.1 IFC identity and staging import](docs/architecture/IFC_INTEROPERABILITY_M4_01.md)

## Quick start

Python 3.12+ is required by the pinned OpenSeesPy 3.8.0.0 dependency. Install the package and test dependencies:

```bash
python -m pip install -e ".[test]"
pytest
```

The regression suite covers:
- Typed parameter validation, snapshots and simple geometry regeneration.
- Canonical engineering-object, representation-link, property-provenance and IFC snapshot contracts.
- IFC4 C01 staging import using IfcOpenShell in the IFC-enabled CI job.
- PEG relationships, cycle rejection and dependency invalidation.
- Workflow cache reuse and upstream-change invalidation.
- OpenSeesPy cantilever and 2D truss numerical benchmarks.
- CAL numerical reconciliation, evidence integrity and audit-chain tamper detection.
- A versioned CAL-admission → solver/reference → CAL-verification → evidence → report workflow with revision propagation and fail-closed behaviour.
- The optional MovingSpace CAL sidecar bridge, including pre-dispatch authorization, PASS/FAIL/ABSTAIN, artifact binding, durable admission and verification evidence (install the `cal` extra to run these).

Passing these tests establishes agreement and correct behaviour for the declared fixtures only. It does not establish general solver correctness, physical model adequacy, design-code compliance or professional approval.

## Development

See the [master roadmap](docs/roadmap/TESSERA_MASTER_DEVELOPMENT_ROADMAP.md). Keep experimental code under `prototypes/` until it has a stable interface, independent tests, dependency declarations and documented limitations.


## Governed CAL structural workflow

The M3 truss workflow uses the separate CAL kernel through a local
NDJSON-over-stdio sidecar. Tessera launches the sidecar as a child process; the
CAL service never launches the solver. Before solver dispatch, Tessera submits
the immutable project/revision/run identity, model/load inputs, policy and
artifact digests, and host-configured authorization grants. CAL persists an
admission and returns `ADMIT` or a fail-closed denial. Only after admission
does Tessera run OpenSeesPy and its direct-stiffness reference. Tessera then
submits the raw structured results to CAL's separately registered verifier.
Only a valid `PASS` with durable ledger closure can create downstream evidence
and a review report. `FAIL`, `REJECT` and `ABSTAIN` block release.

Example construction:

```python
from tessera_adapters.cal_engine import CALStructuralGate
from tessera_core.production import TrussProductionWorkflow

from cal import AuthorizationGrant, AuthorizationService

principal = "tessera-structural-runtime"
authorization = AuthorizationService({
    principal: AuthorizationGrant(
        principal_id=principal,
        operations=frozenset({"structural.reconcile"}),
        scopes=frozenset({"execute"}),
    )
})
gate = CALStructuralGate(
    ".tessera/cal-evidence.sqlite",
    authorization_service=authorization,
    principal_id=principal,
)
workflow = TrussProductionWorkflow(
    version_store, "PROJECT-001", cal_gate=gate
)
result = workflow.run(revision_id, "RUN-001")
```

The CAL dependency is pinned to a specific MovingSpace commit so the integration
is reproducible. CAL's current package metadata marks its licence decision as
pending; this extra is intended for controlled internal development only until
the licensing position is resolved. The service principal and grants are
host-controlled configuration, not human authentication. The stdio service is
a prototype, not an OS sandbox or remote attestation system. The report still
requires engineer approval.

See [the CAL structural integration contract](docs/architecture/CAL_STRUCTURAL_INTEGRATION_0_1.md).


## Canonical workflow graph foundation (draft integration)

The consolidation branch introduces a versioned, editor-independent graph contract and a single graph runtime compiled into the existing `WorkflowEngine`.

- The graph contract owns typed ports, versioned node manifests, explicit external-input provenance, semantic fingerprints and immutable execution snapshots.
- The graph importer normalizes editor envelopes into the canonical graph. Dify/LFX are authoring surfaces; neither defines Tessera's engineering semantics or executes graph-supplied code.
- The runtime resolves only host-registered implementations, checks declared capabilities and execution/determinism policies, and binds graph execution to a project revision.
- CAL remains a separate fail-closed assurance boundary. A required CAL gate must admit before node execution; a verification PASS is accepted only when the returned run, graph, admission, output hash and ledger/closure claims match.
- Cache scope is explicit (`run`, `revision`, `project`, `shared`) and is included in the execution environment fingerprint.

This is a bounded orchestration foundation, not yet the complete Engineering Runtime: the existing WorkflowEngine still lacks durable multi-process scheduling, retries, cancellation, worker isolation and crash recovery. Registered handlers execute in-process and are not a security sandbox. No production engineering release or professional approval is granted by graph execution.

See [Canonical Graph Runtime 0.2](docs/architecture/TESSERA_CANONICAL_GRAPH_RUNTIME_0_2.md) and the [repository consolidation plan](docs/architecture/REPOSITORY_CONSOLIDATION_PLAN_2026-12-14.md).


## Composable structural node slice (draft integration)

The project-bound M3 graph is decomposed into nine host-registered nodes:
immutable revision resolution, analytical model generation, CAL admission,
OpenSeesPy analysis, independent direct-stiffness reference, gross quantity
takeoff, CAL reconciliation, revision-bound evidence creation, and engineer
review reporting. The graph is pinned to one Project Revision and every node
uses run-scoped caching.

The solver and independent reference nodes both depend on successful CAL
admission. A branch-head move blocks execution before solver dispatch. Without
the external CAL adapter, local numerical reconciliation remains explicitly
a prototype result, not certified CAL PASS. Review readiness is never engineer
approval or construction release.

See [Structural Node Library 0.1](docs/architecture/STRUCTURAL_NODE_LIBRARY_0_1.md)
and the [implementation PR #62](https://github.com/Mujshanan/Tessera/pull/62).
