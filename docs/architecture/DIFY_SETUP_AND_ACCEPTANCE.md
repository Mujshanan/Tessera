# Dify submodule setup and baseline acceptance

This guide initializes the Dify source pinned by Tessera and defines the baseline checks required before adapting the editor.

## Scope

- Upstream: https://github.com/langgenius/dify
- Tessera path: `platform/dify`
- Pinned upstream revision: `c835e4a1fd3b05c83f2c10b5105e102bc027c381`
- Integration branch: `feature/embedded-dify-editor`

The Git submodule pointer is the source-of-truth reference. A normal clone without submodule initialization will not populate the Dify working tree.

## Clone and initialize

For a fresh checkout:

```bash
git clone --branch feature/embedded-dify-editor --recurse-submodules https://github.com/Mujshanan/Tessera.git
cd Tessera
```

For an existing checkout:

```bash
git checkout feature/embedded-dify-editor
git submodule sync --recursive
git submodule update --init --recursive
```

## Verify the pin

Run:

```bash
git submodule status -- platform/dify
git -C platform/dify rev-parse HEAD
```

The resolved Dify commit must equal:

```text
c835e4a1fd3b05c83f2c10b5105e102bc027c381
```

A leading `-` in `git submodule status` means the submodule is not initialized. A leading `+` means the checked-out revision differs from the recorded gitlink.

## Run the unmodified Dify baseline

Use Dify's official self-hosting/development instructions at the pinned revision. Start with the supported Docker Compose deployment and its compatible API, worker and middleware services. Do not copy only the frontend directory or substitute a mocked API and call that a working baseline.

Before running, record:
- host OS and architecture;
- Docker Engine and Docker Compose versions;
- available CPU, memory and disk;
- the Dify commit SHA;
- the exact commands and environment configuration used.

Do not commit secrets, populated `.env` files, database volumes, uploads, or generated runtime data.

## Acceptance checklist

The baseline is not accepted until all checks below are evidenced:

1. [ ] Submodule initializes at the exact pinned commit.
2. [ ] Upstream licence and required notices are present and preserved.
3. [ ] Official Dify services start without substituting Tessera mocks.
4. [ ] Editor loads and authenticates against its compatible backend.
5. [ ] A simple workflow can be created.
6. [ ] Nodes can be connected and configured.
7. [ ] The workflow can be saved.
8. [ ] The saved workflow can be reopened with its graph and configuration intact.
9. [ ] A documented test record captures environment, commands, outcome and limitations.

## Boundary before engineering adaptation

Do not add structural-engineering nodes until Tessera has reviewed and frozen:
- canonical node manifests and named-port schemas;
- graph validation and versioning rules;
- the compiler/adapter boundary from authored graph to Tessera execution;
- CAL preconditions, verification, abstention and evidence contracts;
- project/revision/execution/evidence persistence in the `.tessera` store.

Dify remains an authoring/orchestration component. It is not the authoritative engineering project store, deterministic engineering runtime, or CAL assurance authority.

LFX is a later optional adapter for Langflow-compatible flow definitions. It is not a direct Dify workflow executor and is not required for the unmodified Dify baseline.

## Current status

The repository records the upstream submodule pointer. This documentation and its CI guard do not claim that Dify has been cloned, built, deployed, or runtime-tested. Those acceptance checks remain pending until run on a Docker-capable host.
