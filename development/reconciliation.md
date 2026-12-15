# Tessera Existing Work Reconciliation

**Reviewed:** 2026-12-15  
This is an initial title/status-level reconciliation. Every PR still requires code, CI, dependency and acceptance-criteria review before merge.

## M3 — Structural production and CAL integration
- [PR #49](https://github.com/Mujshanan/Tessera/pull/49) — independent GHRS–SCALE/CAL assurance for W-column E3.
- [PR #51](https://github.com/Mujshanan/Tessera/pull/51) — bounded W-column template with CAL sidecar.
- [PR #52](https://github.com/Mujshanan/Tessera/pull/52) — prevent premature W-column certification and bind solver dependency.
- [PR #53](https://github.com/Mujshanan/Tessera/pull/53) — bounded AISC 360-22 W-beam F2 prototype.
- [PRs #54–#57](https://github.com/Mujshanan/Tessera/pulls) — OpenSees native force capture and continuous moment recovery.
- [PR #58](https://github.com/Mujshanan/Tessera/pull/58) — controlled AISC v16 workbook ingestion.
- [PRs #46–#47](https://github.com/Mujshanan/Tessera/pulls) — RC column input contract and verification scope.

**Action:** Review as a coherent structural-template pipeline. Confirm solver outputs, independent checks, CAL obligations and limitations. These PRs do not establish general design-code compliance by themselves.

## M4 — IFC and structural representation
- [PR #38](https://github.com/Mujshanan/Tessera/pull/38) — structural project lifecycle API.
- [PR #41](https://github.com/Mujshanan/Tessera/pull/41) — canonical Structural IR and TSIAB-01.
- [PR #43](https://github.com/Mujshanan/Tessera/pull/43) — revision-aware physical-to-analytical mapping.
- [PR #44](https://github.com/Mujshanan/Tessera/pull/44) — IFC geometry bounds and mesh metadata.
- Earlier PRs #30/#32 are not in the current open-PR search; verify final disposition and avoid repeating their work.

**Action:** Consolidate identity → Structural IR → physical/analytical mapping → geometry metadata. Verify provenance, extraction accounting, units, revision invalidation and unsupported cases.

## M5 — Runtime and workspace foundations
- [PRs #60–#67](https://github.com/Mujshanan/Tessera/pulls) — canonical graph/runtime, project-bound structural workflow, reusable nodes, typed contracts, units and execution/evidence fingerprints.

**Action:** Preserve one canonical runtime. Graph/runtime PRs do not complete the engineer-facing dashboard, model/document viewer, evidence review and approval workspace.

## M6 — Agents and governance
- [PR #29](https://github.com/Mujshanan/Tessera/pull/29) — first AI engineering agent vertical slice.
- [PR #25](https://github.com/Mujshanan/Tessera/pull/25) — detached hash-bound engineering approval.
- [PR #28](https://github.com/Mujshanan/Tessera/pull/28) — manifest policy and CAL admission boundary.
- [PRs #22–#24](https://github.com/Mujshanan/Tessera/pulls) — CAL assurance context, adapter run binding and CAL/IFC foundation.

**Action:** Agent implementation has already started. Review authority separation, tool permissions, provenance, failure/abstention and CAL admission before expanding the agent set.

## Documentation overlap
- [PR #59](https://github.com/Mujshanan/Tessera/pull/59) — detailed product development plan. Reconcile its contents with this directory before merging duplicate roadmap documentation.

## Reconciliation rules
1. Inspect changed files, CI, dependencies and review state.
2. Link accepted PRs to the corresponding task issue.
3. Split unrelated PRs where necessary.
4. Do not merge solely to reduce open-PR count.
5. Update roadmap status only after acceptance criteria are evidenced.

## Reconciliation execution — 2026-12-15

The following stack was reviewed by diff, dependency order and commit-specific GitHub Actions status, then merged into `main` using merge commits:

- [PR #70](https://github.com/Mujshanan/Tessera/pull/70) — CandidateManifest 0.1 contract; merge commit `5b1e74a28ec5b30a3c2005c2f46bf7a3bc89aa3a`.
- [PR #71](https://github.com/Mujshanan/Tessera/pull/71) — immutable execution-to-manifest lifecycle binding and cache invalidation; merge commit `be15823a40bd95df76a5449eb592866959f4302d`.
- [PR #72](https://github.com/Mujshanan/Tessera/pull/72) — execution-envelope / CandidateManifest binding and fail-closed failed-run persistence; merge commit `f50a04e3f3c590b68424f5d8d82763d57a6e757d`.
- [PR #73](https://github.com/Mujshanan/Tessera/pull/73) — isolated 1D axial-bar r-adaptivity / CRE research benchmark; merge commit `6dcdb73a666a462e8b4e5fec15c27f83a719aa2f`.

The three CandidateManifest PRs were merged in dependency order. PR #71 and #72 were retargeted to `main` after their parent PRs merged, preserving the incremental stack. The benchmark remains a research prototype: floating-point quadrature, fixed topology, no ML proposer, no interval arithmetic and no production CAL Verify integration.

CI observed successful on the exact heads before merge:
- PR #70: run 49486820326.
- PR #71: run 49537363035.
- PR #72: run 49500207500.
- PR #73: run 49629202041.

### Still open / deliberately not merged

- PR #65–#67: universal node contract, unit-aware ports and execution envelopes remain a separate dependency stack based on the structural-node-library branch; do not merge piecemeal into `main`.
- PR #68: adversarial M3 hardening requires its own current-head CI and integration review.
- Earlier graph/runtime, IFC, structural-template and approval PRs remain subject to the original reconciliation gates above.
- The merged CandidateManifest contract consumes a trusted dependency closure; it does not implement the scanner, runtime attestation, CAL verification or engineer approval.
