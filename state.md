# Tessera Project State

**Last updated:** 2026-12-15  
**Purpose:** Durable handover and single-page status snapshot. Update this file at the end of every engineering session.

## 1. One-line status

Tessera is an AI-operated engineering production platform. Its M1–M3 baseline is on `main`; the next critical release gate is a genuinely CAL-governed, reproducible engineering vertical slice. The W-column/CAL integration is in review, not a merged production release.

**Operating rule:** AI proposes and coordinates. Deterministic engineering systems calculate. CAL independently verifies. Engineers approve.

## 2. Current architecture and ownership

- **Tessera:** projects, immutable project revisions, workflow orchestration, engineering adapters, solver invocation, independent reference calculations, quantities, reports and UI.
- **CAL (MovingSpace repository):** authorization, admission, verifier identity, independent verification, evidence governance and authoritative `PASS / FAIL / ABSTAIN`.
- **AI agents and proposers:** create untrusted candidates; they cannot issue authoritative CAL verdicts.
- **Engineer:** retains professional judgement and approval authority.

Do not duplicate the CAL engine inside Tessera or translate local numerical agreement into CAL PASS.

## 3. Repository state (verified 2026-12-15)

### Tessera — `Mujshanan/Tessera`

- M1–M3 baseline is described as integrated on `main` in the repository README.
- M4.1 IFC identity/staging import is under review in PRs [#30](https://github.com/Mujshanan/Tessera/pull/30) and [#32](https://github.com/Mujshanan/Tessera/pull/32), per the current README.
- [PR #51](https://github.com/Mujshanan/Tessera/pull/51) is the W-column + CAL sidecar vertical slice. Its recorded validation: Python 3.12 (138 passed, 2 skipped), Python 3.13 (138 passed, 2 skipped), dedicated IFC integration (140 passed). The two standard-job skips are optional IFC tests; the dedicated IFC job passed. Treat this as PR evidence, not merged-main status.
- [Issue #20 — TRUSS-001](https://github.com/Mujshanan/Tessera/issues/20) remains the integration acceptance tracker. It requires actual CAL, exact revision/run binding, negative tests, reproducible evidence and separate engineer approval.
- [Issue #10 — sidecar boundary](https://github.com/Mujshanan/Tessera/issues/10) records the process-isolated NDJSON-over-stdio design and its acceptance requirements.
- [Issue #4 — ML-OPT-001](https://github.com/Mujshanan/Tessera/issues/4) is a separate SHS reference-pipeline benchmark, not proof of production ML generalization.

### MovingSpace / CAL — `Mujshanan/MovingSpace`

- [PR #71](https://github.com/Mujshanan/MovingSpace/pull/71): mainline-based CAL package integration. Recorded commit `d18f388ba643e7bc58a5b1b186c6b23bff662df2`; CAL tests and Ruff passed on Python 3.11 and 3.12; full MovingSpace test workflow also passed.
- [PR #72](https://github.com/Mujshanan/MovingSpace/pull/72): supports additional attested engineering dependency artifacts while retaining mandatory core roles. Recorded commit `0c4015d60886028e974e8e2b4c5385527a6ac4e1`; Python 3.11 and 3.12 CI passed.
- These are open review branches, not merged to `main`. PR #71 currently reports non-mergeable; PR #72 remains open and draft.
- [PR #74 — signed CRT revision-transfer guard](https://github.com/Mujshanan/MovingSpace/pull/74) is open/draft, based on the CAL integration branch. Its prior head passed Python 3.11/3.12 tests and Ruff; current head `214a601a823f14ee25f025d9614cdeb7179066fa` adds public-constructor validation and regression tests; Actions run [#49618135299](https://github.com/Mujshanan/MovingSpace/actions/runs/49618135299) passed on that exact SHA with 119 tests passed on Python 3.11 and 119 on Python 3.12, plus Ruff in both jobs.
- [Issue #73 — CAL-ADV-001](https://github.com/Mujshanan/MovingSpace/issues/73): adversarial evidence-integrity benchmark. Open; implementation remains outstanding.

## 4. What is implemented vs not yet established

### Implemented or evidenced in reviewed branches

- M1–M3 Tessera baseline on main.
- Revision-aware workflow and structural production primitives.
- OpenSeesPy solver plus independent direct-stiffness reference in the truss vertical slice.
- CAL sidecar admission/verification prototype and durable SQLite ledger.
- Registered verifier identity and artifact binding in the CAL integration branch.
- W-column compression-only template with a separately implemented E3 verifier and golden vectors in PR #51.
- CI evidence listed above.

### Not yet established as production capabilities

- CAL PRs #71/#72 and Tessera PR #51 merged, released and pinned as a supported release.
- Hardened OS sandbox or remote cryptographic attestation.
- WORM evidence storage (SQLite is not WORM).
- Independent verification of stdout/stderr contents from caller-supplied hashes alone.
- Completed CAL license decision.
- General solver qualification, broad IFC model validation, complete building analysis or code compliance.
- Professional engineer approval automation (approval must remain human and explicit).
- General ML performance or generalization from the small SHS sweep.

## 5. Current priority queue

### P0 — Release-blocking

1. Close PR #74's exact-head CI and review its public-constructor validation; then expand frozen cross-language negative vectors and Rust/sidecar ledger-closure parity. The previous handover's `CandidateManifest` target is not present in the inspected CAL integration branch; the related existing type is `ArtifactAttestation`, and PR #72's extensible artifact-role change must be reconciled with the PR #71 base.
2. Implement CAL-ADV-001: fixtures for commit drift, environment drift, hidden diagnostics, incomplete pipelines, proof-status overclaim, benchmark-scope overclaim and flake masking.
3. Review and reconcile MovingSpace PRs #71 and #72; resolve dependency compatibility, security boundaries and license decision.
4. Complete TRUSS-001 using the actual CAL engine; preserve exact revision/run/artifact/verifier identity.
5. Review Tessera PR #51 clause-to-code mapping, independent verifier, provenance and limitations.
6. Demonstrate clean-checkout end-to-end execution and evidence reproduction.

### P1 — Engineering qualification

1. Complete IFC4 → engineering identity → solver → independent reference → CAL → evidence/report workflow.
2. Add stale revision, artifact substitution, replay, missing evidence, solver failure and verifier failure tests.
3. Add geometry/mesh candidate proposals with fixed-connectivity G-adaptivity as an initial invalidation benchmark.
4. Add deterministic classical fallback and explicit ABSTAIN behavior.
5. Connect formal contracts to executable runtime checks without claiming tests prove theorems.

### P2 — Product expansion (defer until P0)

1. Expand Proposal Engine and specialist engineering agents.
2. Add Mesh-ML proposer, candidate evaluation and governance.
3. Expand Dify/LFX workflow editor and visual workspace.
4. Add further engineering templates only after the first vertical slice is accepted.

## 6. Shipping progress — evidence-based estimate

These are planning estimates, not measured facts or a claim of certification. They are recalculated against acceptance gates, not task counts.

| Release target | Estimated completion | What remains |
|---|---:|---|
| Tessera engineering automation MVP (bounded workflows) | **40%** | Merge/reconcile M4.1 and CAL integration; clean-checkout acceptance; usability and release packaging |
| CAL assurance MVP (controlled prototype) | **52%** | Finish cross-language CRT vectors and ledger-closure parity; implement CAL-ADV-001; reconcile/merge integration branches; recovery/replay and evidence-integrity acceptance |
| Integrated engineering pilot (one bounded template) | **35%** | TRUSS-001 end-to-end acceptance; engineering review; reproducible evidence; pilot operating procedure |
| Production-ready commercial release | **15%** | Licensing, hardened isolation, storage/attestation, operational security, broader qualification, support and release governance |

**How to interpret:** The MVP and pilot percentages are weighted estimates of required acceptance evidence. They are not additive. A green PR CI run does not count as a merged release, a solver qualification or professional approval. Confidence is medium for the current CAL PR #74 head because exact-SHA CI passed; overall shipping estimates remain provisional because the branch is draft/unmerged and the integrated pilot gates remain open.

## 7. Definition of a shippable controlled pilot

- [ ] Clean checkout installs from pinned dependencies.
- [ ] A bounded engineering input creates an immutable project revision.
- [ ] Tessera executes the declared solver and independent reference.
- [ ] CAL admits and verifies the exact execution through the real CAL boundary.
- [ ] Verdict is bound to source, inputs, artifacts, verifier and environment.
- [ ] PASS, FAIL and ABSTAIN cases are demonstrated.
- [ ] Stale/replayed/altered evidence cannot produce PASS.
- [ ] Evidence package can be independently reproduced.
- [ ] Report clearly states scope and limitations.
- [ ] Engineer approval remains separate and explicit.
- [ ] License and pilot-use terms are resolved.

## 8. Session handover format

At the end of every work session, update this file with:

1. **Completed:** exact files, commits, PRs and issues changed.
2. **Tested:** exact commit SHA, commands/workflows, environment, test counts and results.
3. **Not done:** outstanding acceptance criteria and blockers.
4. **Next action:** one concrete next task, with repository and target file/issue.
5. **Shipping percentages:** update all four estimates above and explain any change.
6. **Confidence:** high/medium/low, with reason.

Never mark an item complete because it was discussed, drafted, or locally attempted. Require a commit and relevant passing evidence. Keep merged-main status separate from open PR status.

## 9. Next action

**First:** implement and test CandidateManifest's 500-dependency cap, commit it, then add the corresponding adversarial cases to CAL-ADV-001. Do not expand agent features until the CAL/Tessera vertical-slice release gate is satisfied.


## Consolidation register update — 2026-12-22

The repository now has companion `consolidate.md` and `development.md` documents. This state file remains the repository's status source; earlier dated evidence above is preserved and must not be mistaken for a fresh 2026-12-22 CI run. The account-wide inventory contains 24 accessible repositories. Cross-repository interfaces remain pinned/versioned contracts; repositories are not being merged. See the companion documents for ownership boundaries and next milestones.
