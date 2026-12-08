# Dify Embedding Decision

**Status:** Accepted for the initial integration  \
**Target branch:** `feature/embedded-dify-editor`  \
**Upstream:** `https://github.com/langgenius/dify`  \
**Pinned upstream commit:** `c835e4a1fd3b05c83f2c10b5105e102bc027c381`  \
**Intended repository location:** `/platform/dify`

## Decision

Integrate Dify as an identifiable, version-pinned upstream platform under `/platform/dify`. Preserve its upstream licence, notices, branding, and attribution. Do not remove or alter Dify frontend logo/copyright notices.

The initial deployment is a local/single-workspace engineering development environment. Do not deploy a multi-tenant service or remove Dify branding unless the applicable licence terms have been reviewed and the required written authorization has been obtained.

## Why the frontend-only copy is rejected

The Dify frontend is not a standalone editor package at the pinned revision:

- `web/package.json` declares workspace dependencies such as `@dify/openapi-content-mapper`, `@dify/contracts`, `@dify/tooling`, `@dify/tsconfig`, `@langgenius/dev-proxy`, and `@langgenius/dify-ui`.
- The root workspace provides the pnpm package catalogue and workspace configuration.
- The frontend README directs developers to install from the repository root and configure API endpoints to a Dify-compatible backend.
- Dify's source setup documents separate API and worker services plus middleware dependencies. The Docker Compose deployment also includes supporting services.

Therefore, copying only `web/` would produce an incomplete source integration. A functional first-run baseline should retain the upstream repository structure needed to build and run the editor with its compatible services.

## Tessera boundary

Dify is the initial visual authoring environment; it is not the authoritative engineering project store or assurance engine.

Tessera owns:
- canonical engineering node manifests and named-port contracts;
- project identity, revisions, approvals, and immutable execution/evidence links;
- the `.tessera` project store;
- deterministic engineering execution contracts and CAL assurance;
- normalized results and provenance.

Dify-authored workflow data must cross an explicit Tessera adapter/compiler boundary before it can invoke engineering execution. Dify workflow persistence must not silently become the authoritative Tessera project record.

LFX remains an optional execution adapter for compatible Langflow flow definitions. It does not replace Dify's backend and must not be treated as a direct Dify workflow executor.

## Staged acceptance

1. Keep the upstream Dify source pinned under `/platform/dify`, without changing upstream files unnecessarily.
2. Initialize and verify the submodule at the recorded commit.
3. Reproduce an unmodified Dify editor baseline using its compatible backend and required middleware.
4. Verify that a simple workflow can be created, connected, saved, and reopened.
5. Review the proposed Tessera node, port, graph, and execution contract in `docs/architecture/TESSERA_VISUAL_WORKFLOW_CONTRACT_PROPOSAL.md`; freeze it only after open decisions are resolved.
6. Add a Dify-to-Tessera translation boundary and optional LFX adapter.
7. Only then introduce structural engineering nodes and a small end-to-end structural workflow.

No engineering node may bypass Tessera execution policy, CAL assurance, or evidence recording.

## Import and maintenance policy

- Keep the upstream commit SHA recorded and updates explicit/reviewable.
- Preserve the upstream `LICENSE`, copyright notices, and applicable notices.
- Keep Tessera-owned adapters and patches outside upstream-owned source wherever practical.
- Record every local patch against the pinned upstream revision.
- Recheck licence terms at the exact revision before distribution or deployment changes.
- Do not claim the editor is integrated or runnable until the source import, environment setup, and acceptance checks have actually completed.

## Repository implementation

The integration branch contains:
- `.gitmodules` pointing `platform/dify` to the official Dify repository;
- a Git submodule gitlink pinned to `c835e4a1fd3b05c83f2c10b5105e102bc027c381`;
- a reproducible setup and acceptance guide at `docs/architecture/DIFY_SETUP_AND_ACCEPTANCE.md`;
- a GitHub Actions integrity check at `.github/workflows/dify-submodule-integrity.yml` that initializes the submodule and checks the exact pin, upstream URL and licence file.

## Current implementation state

The GitHub repository records the upstream submodule pointer and now includes setup documentation and an automated integrity guard. These repository changes do not establish that the Dify application has been built or started. The integrity workflow has passed for both push and pull-request events, including submodule initialization and exact pin/licence checks. This does not establish that the Dify application has been built or started. The editor create/connect/save/reopen acceptance test remains pending on a Docker-capable host.
