# Tessera repository layout

```text
Tessera/
├── README.md
├── pyproject.toml
├── requirements.txt
├── src/
│   ├── tessera_core/
│   │   ├── __init__.py
│   │   ├── parameters.py
│   │   ├── peg.py
│   │   ├── workflow.py
│   │   ├── graph_contract.py
│   │   ├── graph_import.py
│   │   ├── graph_runtime.py
│   │   └── assurance.py
│   └── tessera_adapters/
│       ├── __init__.py
│       ├── opensees_cantilever.py
│       └── opensees_truss.py
├── tests/
│   ├── test_core_foundations.py
│   ├── test_opensees_adapters.py
│   └── test_assurance_and_structural_workflow.py
├── prototypes/
│   ├── README.md
│   ├── parametric_engine_v0_1.py
│   ├── peg_v0_1.py
│   ├── parameter_peg_vertical_slice_v0_2.py
│   ├── workflow_engine_v0_2.py
│   └── cal_quantity_engine_v0_1.py
└── docs/
    ├── architecture/
    ├── roadmap/
    └── verification/
```

## Directory responsibilities

- `src/tessera_core/`: extracted early contracts for parameter snapshots, PEG object/dependency handling, workflow execution, numerical verification, evidence integrity and hash-linked audit records. The workflow ledger defaults to in-memory SQLite.
- `src/tessera_adapters/`: importable specialist application adapters and bounded verification fixtures.
- `tests/`: automated regression and contract tests, including an end-to-end synthetic solver → CAL → evidence → report workflow.
- `prototypes/`: archived experimental code snapshots, not imported by runtime modules.
- `docs/architecture/`: system boundaries, contracts, decisions and implementation status.
- `docs/verification/`: reproducible test records, benchmarks, scope and limitations.
- `docs/roadmap/`: milestones and acceptance gates.

## Ownership rules

- Tessera owns orchestration, typed interfaces, project state and integration contracts.
- PEG owns engineering object identity, relationships, dependency and provenance semantics.
- The workflow engine owns the current in-process scheduling, task state, caching and execution history.
- The canonical graph contract owns editor-independent workflow semantics; graph importers normalize authoring formats and never execute graph-supplied code.
- GraphRuntime compiles validated graph snapshots into the existing WorkflowEngine through a host-owned implementation registry. It is not yet a durable distributed worker system or sandbox.
- CAL owns admission, independent verification, evidence validity, abstention and approval gates.
- Specialist solvers own their numerical solution within declared model assumptions.
- User interfaces and AI orchestration are clients of these contracts, not competing sources of truth.

## Promotion rule

Code moves from `prototypes/` into `src/` only after its interface is stable, tests are independent and repeatable, dependencies are declared, and limitations are documented. A source module passing its current tests does not automatically qualify it as production-ready.
