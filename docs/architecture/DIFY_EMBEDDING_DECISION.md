# Dify Embedding Decision

**Status:** Accepted for the initial integration  
**Target branch:** `feature/embedded-dify-editor`  
**Upstream:** `https://github.com/langgenius/dify`  
**Pinned upstream commit:** `c835e4a1fd3b05c83f2c10b5105e102bc027c381`  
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

1. Import/pin the upstream Dify source under `/platform/dify`, without changing upstream files unnecessarily.
2. Reproduce an unmodified Dify editor baseline using its compatible backend and required middleware.
3. Verify that a simple workflow can be created, connected, saved, and reopened.
4. Define and review Tessera node, port, graph, and execution contracts.
5. Add a Dify-to-Tessera translation boundary and optional LFX adapter.
6. Only then introduce structural engineering nodes and a small end-to-end structural workflow.

No engineering node may bypass Tessera execution policy, CAL assurance, or evidence recording.

## Import and maintenance policy

- Keep the upstream commit SHA recorded and updates explicit/reviewable.
- Preserve the upstream `LICENSE`, copyright notices, and applicable notices.
- Keep Tessera-owned adapters and patches outside upstream-owned source wherever practical.
- Record every local patch against the pinned upstream revision.
- Recheck licence terms at the exact revision before distribution or deployment changes.
- Do not claim the editor is integrated or runnable until the source import, environment setup, and acceptance checks have actually completed.

## Current implementation state

This decision record accompanies a committed Git submodule pin at `platform/dify` (see `.gitmodules`) pointing to the upstream commit above. The submodule pointer is committed, but the Dify working tree has not been cloned/initialized in a local build environment; dependency installation, environment configuration, editor startup, and runtime acceptance checks remain outstanding.
