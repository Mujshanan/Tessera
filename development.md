# Tessera — Development Roadmap

## P0 — Release gate
- [ ] Reconcile open CAL integration and Tessera adapter PRs against current main heads.
- [ ] Close revision-transfer and dependency-closure exceptions.
- [ ] Pin CAL schemas/protocol and dependencies.
- [ ] Complete TRUSS-001 using actual CAL; prohibit local assurance fallback for protected execution.
- [ ] Demonstrate clean-checkout execution and evidence reproduction.

## P1 — Correctness and lifecycle
- [ ] Add stale revision, artifact substitution, replay, missing evidence and verifier failure tests.
- [ ] Implement dependency-aware evidence invalidation and re-verification.
- [ ] Add independent solver/reference differential checks.
- [ ] Produce reviewable calculation/report artifacts with explicit scope and limitations.

## P1 — Adapter discipline
- [ ] Stabilize OpenSeesPy adapter first.
- [ ] Add IFC identity/staging only after schema and acceptance tests.
- [ ] Keep ETABS/SAP2000/Tekla and additional solvers as plugins, not core dependencies.

## P2 — Product expansion
- [ ] Expand templates, node editor, 3D workspace and proposer agents only after P0.
- [ ] Maintain deterministic fallback and ABSTAIN behavior.

## Acceptance
A clean checkout reproduces a revision-bound engineering execution, independent reference and real CAL verdict; engineer approval remains separate.