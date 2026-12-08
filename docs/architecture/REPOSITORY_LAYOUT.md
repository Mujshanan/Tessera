# Tessera repository layout

```text
Tessera/
├── README.md
├── pyproject.toml
├── requirements.txt
├── src/
│   └── tessera_adapters/
│       ├── __init__.py
│       ├── opensees_cantilever.py
│       └── opensees_truss.py
├── tests/
│   └── test_opensees_adapters.py
├── prototypes/
│   ├── README.md
│   ├── parametric_engine_v0_1.py
│   ├── peg_v0_1.py
│   ├── parameter_peg_vertical_slice_v0_2.py
│   └── workflow_engine_v0_2.py
└── docs/
    ├── architecture/
    ├── roadmap/
    └── verification/
```

## Directory responsibilities

- `src/`: importable implementation modules only. No demo execution at import time.
- `tests/`: automated regression and contract tests.
- `prototypes/`: archived experimental code that must be refactored before promotion.
- `docs/architecture/`: system boundaries, contracts, decisions and implementation status.
- `docs/verification/`: reproducible test records, benchmarks, scope and limitations.
- `docs/roadmap/`: milestones and acceptance gates.

## Ownership rules

- Tessera owns orchestration, typed interfaces, project state and integration contracts.
- PEG owns engineering object identity, relationships, dependency and provenance semantics.
- The workflow engine owns scheduling, task state, caching and execution history.
- CAL owns admission, independent verification, evidence validity, abstention and approval gates.
- Specialist solvers own their numerical solution within declared model assumptions.
- User interfaces and AI orchestration are clients of these contracts, not competing sources of truth.
