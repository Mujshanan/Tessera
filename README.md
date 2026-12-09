# Tessera

Modular API & MCP Integration Hub for Structural Engineering.

Tessera is an engineering intelligence and assurance platform for coordinating traceable engineering workflows across specialist applications. Its authoritative project record, deterministic execution contracts and CAL assurance remain within Tessera.

## Dify editor integration

Dify is pinned as an upstream Git submodule at `platform/dify`. It is an optional workflow-authoring/orchestration component, not Tessera's authoritative project store, engineering runtime or assurance layer.

- [Dify integration decision](docs/architecture/DIFY_EMBEDDING_DECISION.md)
- [Setup and baseline acceptance guide](docs/architecture/DIFY_SETUP_AND_ACCEPTANCE.md)
- [Proposed visual workflow contract](docs/architecture/TESSERA_VISUAL_WORKFLOW_CONTRACT_PROPOSAL.md)
- [Pinned upstream repository](https://github.com/langgenius/dify)

Clone with submodules initialized:

```bash
git clone --branch feature/embedded-dify-editor --recurse-submodules https://github.com/Mujshanan/Tessera.git
```

For an existing checkout:

```bash
git submodule update --init --recursive
```

The baseline build and runtime acceptance checks must be completed on a Docker-capable host before structural-engineering editor adaptations are started. See the acceptance guide for the exact checks and current limitations.

## Canonical graph contract (initial implementation)

The editor-independent Python package is in `packages/tessera-graph`. It provides typed graph records, a versioned node-manifest registry, JSON-envelope parsing, and deterministic graph validation. It rejects unresolved node manifests, invalid configuration settings, missing required inputs, incompatible types/schema versions/units, invalid port references, excess single-cardinality connections, duplicate edges, graph cycles, and missing editor-source provenance.

Node manifests have canonical JSON serialization and reconstruction helpers, SHA-256 fingerprints over all contract-relevant fields, registry-side structural validation, and version-specific fingerprint lookup. Fingerprints identify the manifest contract; they do not attest implementation binaries or certify executions.

The [structural workflow fixture](examples/structural_workflow/README.md) contains five illustrative node manifests and a representative IFC-to-CAL graph. These fixtures are deliberately non-executable: they test graph contracts, not engineering calculations.

Run its standard-library test suite from the package directory:

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

This is a structural validation layer only. It does not authorize projects, execute solvers, provide unit conversion, or certify engineering results. CAL admission and execution remain separate Tessera responsibilities. See [the contract proposal](docs/architecture/TESSERA_VISUAL_WORKFLOW_CONTRACT_PROPOSAL.md).

The package now also contains an initial authorization-gated execution-boundary prototype: project/revision-scoped grants, required-capability checks, deterministic compiled plans with exact manifest fingerprints, and immutable execution requests bound to model revisions and external-input SHA-256 snapshots. These are contract-level checks only; grant signatures/revocation, artifact resolution, runtime re-authorization, CAL admission, solver execution and execution-result storage are not implemented here.

An immutable execution-result contract now records per-node outcomes, output artifact hashes, runtime/solver versions, CAL disposition/evidence references and a canonical result digest. The package validates record consistency but does not execute solvers, authenticate evidence, persist results or certify engineering outputs.
