# TESSERA-CODE-CONSOLIDATION-001

Status: **Consolidated integration branch — draft; CI passed on recorded head**

Branch: `integration/tessera-cal-001`
Pull request: [#24](https://github.com/Mujshanan/Tessera/pull/24)
Base: `main` (unchanged by this work)

## Purpose

Record the authoritative implementation boundary for the current Tessera/CAL/IFC work. This document distinguishes code present on the integration branch from separate graph-source pull requests, and distinguishes tested prototypes from production services.

## 1. Current integrated implementation

### Structural workflow baseline

- Existing M1–M3 project, parameter, PEG/workflow, revision-store and structural production foundations remain the baseline.
- Existing M3 three-member planar truss fixture remains the numerical reference.
- OpenSeesPy is the primary solver for this fixture.
- A separately implemented direct-stiffness calculation is the independent numerical comparator.
- Numerical agreement is limited to the declared fixture and tolerances; it is not general solver validation, design-code compliance or professional approval.

### IFC4 ingestion and Structural IR

- IFC reader inventories the supported structural analysis entities, source identities and source-file digest.
- Structural IR conversion preserves source provenance and blocks unsupported or ambiguous semantics rather than guessing.
- Supported narrow path includes two-point planar truss members, explicit point supports and supported global nodal point loads with explicit unit semantics.
- Unsupported releases, eccentricities, rotated support frames, distributed/member/surface loads, nested load groups, combinations and unsupported geometry block translation.
- The current IFC4 fixture converts to Structural IR and maps to the M3/OpenSeesPy model.
- OpenSeesPy results are reconciled against the independent direct-stiffness reference.

### CAL-governed IFC execution

- `execute_ifc_ir_with_cal` validates and translates the supported IR.
- Source IFC, canonical IR, translated model, load case, tolerances, implementation artifacts and runtime manifest are hash-bound.
- External execution authorization is checked before CAL admission.
- CAL admission is persisted before solver dispatch.
- A persistent SQLite one-shot guard claims project/revision/run before dispatch; it is local single-host protection, not a distributed lock.
- OpenSeesPy and independent reference outputs are sent to CAL verification.
- PASS requires valid CAL disposition, ledger integrity and evidence closure.
- Solver failure, denial, malformed responses, missing CAL or invalid closure block release.
- Engineer approval remains separate from numerical PASS.

### OIDC authorization and broker contract

- `OIDCExecutionAuthorizationVerifier` validates signed JWTs, issuer, audience, asymmetric algorithm, expiry/issued-at, subject, token ID, execute scope, client allowlist and exact per-run binding claims.
- HTTPS RFC 7662 introspection is mandatory; inactive tokens fail closed.
- `ExecutionAuthorizationBroker` validates the exact execution context, obtains a trusted authenticated principal, evaluates an injected policy, records an optional audit event before issuance, and delegates signed-token creation to an injected issuer.
- `BrokerBackedTokenSupplier` connects that broker to the existing OIDC verifier token-supplier interface.
- The broker source is included in the execution implementation-hash manifest, so changing broker code changes the authorization binding.
- Broker policy and token-issuer callbacks are interfaces, not a production Keycloak policy engine or token-signing implementation. A live trusted broker/Keycloak extension and realm remain deployment work.

## 2. Key code locations

| Responsibility | Location |
|---|---|
| IFC inventory | `src/tessera_ifc/reader.py` |
| Structural IR and IFC normalization | `src/tessera_ifc/structural_ir.py` |
| Structural IR contract | `src/tessera_core/structural_ir.py` |
| IFC-to-M3 truss translation | `src/tessera_ifc/opensees_truss.py` |
| CAL-governed IFC orchestration | `src/tessera_ifc/governed_execution.py` |
| Primary and independent truss solvers | `src/tessera_adapters/opensees_truss.py` |
| CAL client and sidecar protocol | `src/tessera_adapters/cal_engine.py` |
| CAL child-process host | `src/tessera_adapters/cal_sidecar_host.py` |
| CAL verifier and policy | `src/tessera_adapters/cal_truss_verifier.py`, `cal_structural_policy.json` |
| OIDC/JWT verifier | `src/tessera_adapters/oidc_authorization.py` |
| Trusted authorization broker contract | `src/tessera_adapters/execution_authorization_broker.py` |
| Broker tests | `tests/test_execution_authorization_broker.py` |
| IFC/CAL tests | `tests/ifc_ir/` |
| OIDC tests | `tests/test_oidc_authorization.py` |

## 3. Dependency and provenance decisions

- Keep the MovingSpace CAL dependency pinned to commit `466d234358b5191636ee3a7625cbd2ec0891e88b`.
- Keep Python 3.12+ and the pinned OpenSeesPy version.
- IfcOpenShell remains an optional extra; PyJWT/cryptography remain the optional `auth` extra.
- Runtime manifest records Python, OS, architecture, libc and relevant package versions.
- Runtime manifest and implementation artifact hashes are local provenance bindings, not remote attestation or reproducible-build proof.
- CAL's SQLite ledger is tamper-evident, not WORM storage.
- The current one-shot dispatch guard is single-host only.
- CAL's licensing status remains a distribution constraint; do not publish/distribute the pinned dependency as a product until resolved.

## 4. Separate graph-source PRs

The graph-native source changes are not yet integrated into this branch:

| PR | Subject | Status / treatment |
|---|---|---|
| #19 | Typed graph contract and runtime | Review as the graph foundation; address mutable nested config and fingerprint stability |
| #22 | Assurance-context schema and graph binding | Port onto the selected graph foundation; retain local-hashed/unsigned provenance restriction |
| #23 | CAL adapter run binding and release modes | Preserve transport, validation and run-binding behavior while reconciling context |
| #24 | CAL/IFC integration | Current integration branch and acceptance tracker |

Do not merge #19, #22 and #23 independently in their current divergent state. Reconcile them as one graph integration after the IFC/CAL baseline is stable. The current integration branch does not claim to contain their graph runtime, assurance-context implementation or graph production path.

## 5. Verification state

Previous exact code commit `d4a54f2546cebcc4d8035323379d522e89e90ebc` had 147 passing tests on Python 3.12 and 147 on Python 3.13. Subsequent commits add documentation and the broker contract, so that result does not verify the current head.

At exact commit `e4ba13731ba677562c2a9b7a6b1fa47c37e33690`, GitHub Actions push run [#640](https://github.com/Mujshanan/Tessera/actions/runs/48645950451) passed on both supported Python versions: **169 tests passed on Python 3.12** and **169 tests passed on Python 3.13**. This verifies the broker contract and end-to-end broker → signed JWT → OIDC verifier → introspection path at that exact commit. Any later code change requires a new exact-head verification.

## 6. Explicit non-goals

- General IFC-to-FEM import or full IFC round-trip.
- General building analysis, code checks, buckling, nonlinear analysis or connection design.
- Production Keycloak realm, dynamic per-run claim issuer, authorization policy or secrets provisioning.
- Engineer-of-record approval, digital signature or construction release.
- Multi-host dispatch coordination.
- OS sandboxing, remote attestation or WORM evidence storage.
- Graph editor, LangGraph migration or broad UI rewrite.

## 7. Next gates

1. Pass the exact current branch head on Python 3.12 and 3.13.
2. Add an integration test connecting broker-backed token supplier to the OIDC verifier with signed test tokens and introspection.
3. Implement a deployment-specific trusted token issuer/broker; ordinary static Keycloak protocol mappers are not sufficient for dynamic per-run claims.
4. Reconcile graph PRs #19/#22/#23 as one reviewed change set.
5. Add a distinct authenticated engineer-approval event.
6. Replace local SQLite dispatch claims before multi-host execution.
7. Keep PR #24 draft and `main` unchanged until acceptance gates pass.
