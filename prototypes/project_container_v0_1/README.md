# Tessera project container prototype v0.1

This is an isolated standard-library prototype of the canonical `.tessera` single-file project container. It is deliberately outside `src/`: it is not a production runtime component and does not overlap the in-review project/workflow integration stack.

## Scope

- One SQLite database file is the working project artifact.
- Project identity and format metadata are stored inside the file.
- Project artifacts are stored as path-addressed BLOBs with SHA-256 hashes.
- Mutations create immutable revision records with canonical state hashes.
- Directory export writes a portable, inspectable representation.
- Directory import validates the manifest and every artifact before accepting the project.

## Quick start

From the repository root:

```bash
python prototypes/project_container_v0_1/project_container.py create /tmp/demo.tessera "Demo structural project"
python prototypes/project_container_v0_1/project_container.py add /tmp/demo.tessera model/input.json
python prototypes/project_container_v0_1/project_container.py export /tmp/demo.tessera /tmp/demo-export
python prototypes/project_container_v0_1/project_container.py verify /tmp/demo.tessera
python prototypes/project_container_v0_1/project_container.py import /tmp/demo-export /tmp/reimported.tessera
```

The `add` command reads bytes from standard input:

```bash
printf '{"units":"kN,m"}' | python prototypes/project_container_v0_1/project_container.py add /tmp/demo.tessera model/input.json
```

## Export layout

```text
demo-export/
├── project.json
├── manifest.lock
└── artifacts/
    └── model/
        └── input.json
```

## Limitations

- Prototype only; no encryption, compression, multi-user concurrency protocol, external-blob store, or recovery tooling.
- SQLite transactions protect individual database mutations, but filesystem export replacement is not a fully crash-atomic cross-platform transaction.
- The first import creates a new initial revision from the verified exported state; historical revision chains are not yet serialized.
- No CAL adapter is included. CAL integration must consume a documented, hash-bound export/evidence contract rather than trust this prototype.
- No production claims are made until tests run in CI and the format receives independent review.
