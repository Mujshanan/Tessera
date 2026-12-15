# Tessera

**An AI-first engineering workspace for structural and multidisciplinary engineering.**

Tessera coordinates engineering projects, parametric models, workflow graphs, specialist analysis tools, reusable engineering templates, optimisation and project deliverables. AI agents can prepare and execute bounded workflows; engineering applications perform the calculations; **CAL provides an independent assurance and evidence boundary**; and qualified engineers retain professional judgement and approval authority.

Tessera is not intended to replace MCP or specialist engineering applications. It is the project, workflow and engineering-intelligence layer that connects them.

## Operating principle

> **AI proposes and coordinates. Engineering software calculates. CAL verifies declared obligations. Engineers review and approve.**

## What Tessera is intended to provide

- **Project and revision management** — traceable project state, immutable revision identity and controlled change propagation.
- **Visual engineering workflows** — typed nodes, explicit inputs/outputs, units, dependencies and execution graphs.
- **Specialist adapters** — controlled interfaces to structural solvers, BIM/CAD formats and other engineering applications.
- **Engineering templates and agents** — reusable, bounded workflows for repetitive engineering tasks.
- **Verification and evidence** — independent references, CAL admission and verification, revision-bound evidence and review-ready reports.
- **Workspace experience** — a project dashboard, workflow editor, model/3D viewer and drawing/document review environment (planned; not all UI components are implemented in this repository).

## Architecture and responsibility boundaries

| Layer | Responsibility |
|---|---|
| Tessera workspace | Projects, revisions, workflow graphs, templates, agents, adapters and deliverables |
| AI agents | Interpret instructions and propose/coordinate bounded actions; do not self-certify results |
| Specialist engineering software | Execute declared engineering calculations |
| Independent references | Check numerical results using a separately implemented method where feasible |
| CAL | Govern admission, verification outcomes, evidence integrity and release decisions |
| Engineer | Review assumptions, model adequacy, applicable standards and final professional decisions |

CAL outcomes are **PASS / FAIL / ABSTAIN**. A passing numerical comparison is limited to the declared verification scope; it does not by itself establish physical adequacy, structural safety or design-code compliance.

## Repository status

This is an actively developed prototype, not a production engineering platform. The default branch contains the Python package baseline, structural solver adapters, tests and architecture records. The current work is consolidating the canonical workflow runtime, immutable execution/candidate manifests, evidence binding, structural node contracts, CAL integration and bounded engineering examples.

There are substantial open pull requests. They are not part of `main` unless and until merged. In particular, the current integration/review queue includes the canonical graph and project-bound workflow work (#60–#67), adversarial M3 hardening and candidate/execution binding (#68, #70–#72), and a separate 1D r-adaptivity/CRE research benchmark (#73). Treat each branch as work under review, not as a released capability.

**Current limitations**
- No production-ready multi-user workspace, dashboard, visual node editor or 3D/PDF review interface is delivered by this repository baseline.
- Current structural numerical examples are narrow prototypes, not general-purpose validated solvers.
- Solver/reference agreement does not establish physical-model correctness or code compliance.
- IFC support is an optional integration path and remains bounded by the documented import and mapping scope.
- CAL integration is a prototype boundary; it does not imply production sandboxing, secure key custody or remote attestation.
- Engineering reports remain subject to qualified human review and approval.

## Quick start

Python 3.12 or later is required by the pinned OpenSeesPy dependency.

Install the package and test dependencies:

```bash
python -m pip install -e ".[test]"
pytest
```

Optional integrations:

```bash
# IFC4 import support
python -m pip install -e ".[ifc]"

# CAL integration (development-only; see licensing and pin below)
python -m pip install -e ".[cal]"
```

The current test suite exercises the declared package contracts and fixtures, including parameter validation, workflow dependencies and invalidation, structural adapter benchmarks, evidence integrity and selected fail-closed CAL integration paths. Run the tests in the checked-out revision to establish its actual result; historical test results are not a substitute for current CI.

## CAL integration boundary

The structural integration prototype uses CAL as a separate assurance service. Tessera owns project/revision identity, solver and reference execution, and report preparation. CAL governs the declared task admission, authorization, verification and evidence closure. Only a valid CAL `PASS` with the required evidence closure can advance the prototype workflow to engineer review. `FAIL`, `REJECT` and `ABSTAIN` block release.

The optional `cal` dependency is pinned to a specific MovingSpace commit rather than a released CAL package. The CAL package metadata has marked its licensing decision as pending. Keep this integration for controlled development until the licensing and release position is resolved. The prototype service-principal grant is host configuration, not human authentication; the stdio process boundary is not an OS sandbox.

See [the CAL structural integration contract](docs/architecture/CAL_STRUCTURAL_INTEGRATION_0_1.md).

## Documentation and development

- [Development workspace](development/README.md) — dated roadmap, task index and PR reconciliation.
- [Master development roadmap](docs/roadmap/TESSERA_MASTER_DEVELOPMENT_ROADMAP.md)
- [Detailed development plan](docs/roadmap/DETAILED_DEVELOPMENT_PLAN_2026-12-09.md)
- [Implementation baseline](docs/architecture/IMPLEMENTATION_BASELINE_2026-12-08.md)
- [Repository layout](docs/architecture/REPOSITORY_LAYOUT.md)
- [Milestone 1 verification](docs/verification/MILESTONE_1_CORE_INTEGRATION_2026-12-08.md)
- [Milestone 2 engineering version control](docs/architecture/MILESTONE_2_ENGINEERING_VERSION_CONTROL.md)
- [Milestone 3 structural workflow verification](docs/verification/MILESTONE_3_STRUCTURAL_PRODUCTION_2026-12-08.md)
- [IFC interoperability scope](docs/architecture/IFC_INTEROPERABILITY_M4_01.md)
- [Prototype archive](prototypes/README.md)

## Development principles

1. Reconcile existing pull requests before creating overlapping implementation branches.
2. Keep `main` buildable and testable; merge only after reviewing the complete diff, dependencies, CI and acceptance evidence.
3. Bind executions and evidence to immutable project, revision, candidate, policy, software and artifact identities.
4. Fail closed when authorization, inputs, dependencies, verification or evidence are missing or inconsistent.
5. Keep AI proposals separate from deterministic calculations and independent verification.
6. Do not promote a prototype to production or claim engineering-code compliance without the relevant validation.
7. Preserve engineer review and approval authority.

## License and contributions

No repository-wide license is currently declared. Do not assume that the code is licensed for unrestricted reuse. Contributions and proposed changes should be made through issues and pull requests, with tests and explicit limitations.

## Canonical workflow graph foundation (draft integration)

The consolidation branch introduces a versioned, editor-independent graph contract and a single graph runtime compiled into the existing `WorkflowEngine`.

- The graph contract owns typed ports, versioned node manifests, explicit external-input provenance, semantic fingerprints and immutable execution snapshots.
- The graph importer normalizes editor envelopes into the canonical graph. Dify/LFX are authoring surfaces; neither defines Tessera's engineering semantics or executes graph-supplied code.
- The runtime resolves only host-registered implementations, checks declared capabilities and execution/determinism policies, and binds graph execution to a project revision.
- CAL remains a separate fail-closed assurance boundary. A required CAL gate must admit before node execution; a verification PASS is accepted only when the returned run, graph, admission, output hash and ledger/closure claims match.
- Cache scope is explicit (`run`, `revision`, `project`, `shared`) and is included in the execution environment fingerprint.

This is a bounded orchestration foundation, not yet the complete Engineering Runtime: the existing WorkflowEngine still lacks durable multi-process scheduling, retries, cancellation, worker isolation and crash recovery. Registered handlers execute in-process and are not a security sandbox. No production engineering release or professional approval is granted by graph execution.

See [Canonical Graph Runtime 0.2](docs/architecture/TESSERA_CANONICAL_GRAPH_RUNTIME_0_2.md) and the [repository consolidation plan](docs/architecture/REPOSITORY_CONSOLIDATION_PLAN_2026-12-14.md).
