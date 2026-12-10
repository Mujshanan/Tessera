# Tessera

**AI-operated engineering production platform for structural and multidisciplinary engineering workflows.**

Tessera coordinates parametric engineering models, reusable workflow templates, specialist applications, optimisation, project revisions and documentation. AI agents operate approved workflows; specialist engineering software performs calculations; CAL independently verifies declared obligations; engineers retain professional judgement and approval authority.

## Core principle

**AI proposes and coordinates. Deterministic engineering systems calculate. CAL verifies. Engineers approve.**

## Repository status

The M1–M3 software baseline is now integrated on `main`: parameter/PEG/workflow foundations, immutable project revisions, a synthetic OpenSeesPy structural-production workflow, independent direct-stiffness reconciliation, revision-bound evidence and an optional CAL sidecar integration. The current suite passes 38 tests on Python 3.12 and 3.13. This remains a limited prototype, not a production engineering platform or design-code verification system.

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
- [Current code consolidation and integration status](docs/architecture/TESSERA-CODE-CONSOLIDATION-001.md)
- [IFC4 and CAL integration plan](docs/architecture/TESSERA-CAL-INTEGRATION-001.md)
- [Keycloak execution authorization deployment profile](docs/deployment/KEYCLOAK-EXECUTION-AUTH-001.md)
- [Execution authorization broker contract](docs/deployment/EXECUTION-AUTH-BROKER-001.md)

## Current integration branch

The draft integration branch `integration/tessera-cal-001` extends the M1–M3 baseline with a narrow IFC4 → Structural IR → OpenSeesPy/direct-stiffness comparison and CAL-governed execution path. It also contains provider-neutral OIDC verification and a trusted execution-authorization broker contract. These changes are tracked in [PR #24](https://github.com/Mujshanan/Tessera/pull/24); they are not merged into `main`.

The broker's policy and token-issuer dependencies are interfaces with tests, not a provisioned Keycloak service. The IFC path is a controlled planar-truss subset, not a general IFC-to-FEM importer. See the [consolidated implementation status](docs/architecture/TESSERA-CODE-CONSOLIDATION-001.md) for exact scope, limitations and verification state.

## Quick start

Python 3.12+ is required by the pinned OpenSeesPy 3.8.0.0 dependency. Install the package and test dependencies:

```bash
python -m pip install -e ".[test]"
pytest
```

The current suite contains 38 tests covering:
- Typed parameter validation, snapshots and simple geometry regeneration.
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
