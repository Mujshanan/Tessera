# Tessera

**AI-operated engineering production platform for structural and multidisciplinary engineering workflows.**

Tessera coordinates parametric engineering models, reusable workflow templates, specialist applications, optimisation, project revisions and documentation. AI agents operate approved workflows; specialist engineering software performs calculations; CAL independently verifies declared obligations; engineers retain professional judgement and approval authority.

## Core principle

**AI proposes and coordinates. Deterministic engineering systems calculate. CAL verifies. Engineers approve.**

## Repository status

This repository is in early consolidation. It contains extracted early core foundations for parameters, PEG, workflow execution and CAL assurance; narrow OpenSeesPy benchmark adapters; archived prototypes; and an automated regression suite. It is not yet a production engineering platform.

- [Master development roadmap](docs/roadmap/TESSERA_MASTER_DEVELOPMENT_ROADMAP.md)
- [Implementation baseline](docs/architecture/IMPLEMENTATION_BASELINE_2026-12-08.md)
- [Repository layout](docs/architecture/REPOSITORY_LAYOUT.md)
- [Prototype archive](prototypes/README.md)
- [Milestone 1 core integration verification](docs/verification/MILESTONE_1_CORE_INTEGRATION_2026-12-08.md)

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
- A versioned solver → reference → CAL → evidence → report workflow with revision propagation and fail-closed behaviour.
- The optional MovingSpace CAL-kernel bridge, including PASS/FAIL/ABSTAIN, host authorization, artifact/runtime attestation and persisted run-closure tests (install the `cal` extra to run these).

Passing these tests establishes agreement and correct behaviour for the declared fixtures only. It does not establish general solver correctness, physical model adequacy, design-code compliance or professional approval.

## Development

See the [master roadmap](docs/roadmap/TESSERA_MASTER_DEVELOPMENT_ROADMAP.md). Keep experimental code under `prototypes/` until it has a stable interface, independent tests, dependency declarations and documented limitations.


## Governed CAL structural workflow

The M3 truss workflow can now use the separate CAL kernel through the optional
`tessera_adapters.cal_engine.CALStructuralGate` adapter. Install the `cal` extra in addition to the core/test dependencies to enable it. The adapter requires a host-supplied CAL AuthorizationService and explicit principal grant. The adapter binds the project revision, model fingerprint,
policy/verifier versions and actual solver/verifier/policy/configuration files;
obtains an explicit host-configured service-principal authorization; executes
the reconciliation task through `CALEngine`; and retains a CAL EvidenceLedger
run closure. Only a valid CAL `PASS` with a valid ledger and run closure can
allow Tessera to create downstream evidence and a review report. `FAIL` and
`ABSTAIN` block those stages.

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
the licensing position is resolved. The service principal is host configuration,
not human authentication. The report still requires engineer approval.

See [the CAL structural integration contract](docs/architecture/CAL_STRUCTURAL_INTEGRATION_0_1.md).
