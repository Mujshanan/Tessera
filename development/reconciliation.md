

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

