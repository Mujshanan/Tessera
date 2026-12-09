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

The current suite contains 13 tests covering:
- Typed parameter validation, snapshots and simple geometry regeneration.
- PEG relationships, cycle rejection and dependency invalidation.
- Workflow cache reuse and upstream-change invalidation.
- OpenSeesPy cantilever and 2D truss numerical benchmarks.
- CAL numerical reconciliation, evidence integrity and audit-chain tamper detection.
- A synthetic solver → reference → CAL → evidence → report workflow with revision propagation and fail-closed behaviour.

Passing these tests establishes agreement and correct behaviour for the declared fixtures only. It does not establish general solver correctness, physical model adequacy, design-code compliance or professional approval.

## Development

See the [master roadmap](docs/roadmap/TESSERA_MASTER_DEVELOPMENT_ROADMAP.md). Keep experimental code under `prototypes/` until it has a stable interface, independent tests, dependency declarations and documented limitations.
