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
