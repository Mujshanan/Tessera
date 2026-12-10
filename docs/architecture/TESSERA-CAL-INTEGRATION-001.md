# TESSERA-CAL-INTEGRATION-001

Status: **Draft implementation — narrow IFC4/CAL bridge present; graph-source reconciliation and production gates remain pending**

Target: consolidate the graph-native Tessera workflow with the existing CAL external-assurance sidecar without replacing the M3 baseline or changing the pinned MovingSpace dependency.

## Baseline

- Base branch: `main`
- Base commit at branch creation: `14767bfd4c3b9a501ab68f59a93774c01ef446cd`
- Existing Tessera M3 workflow remains the canonical structural baseline.
- Existing CAL sidecar protocol remains NDJSON over stdio.
- Existing MovingSpace dependency pin remains `466d234358b5191636ee3a7625cbd2ec0891e88b`.
- The narrow IFC4-to-Structural-IR-to-M3 numerical path and CAL-governed execution bridge are implemented on this branch.
- The graph-source PR reconciliation described below is still pending; no source changes from PRs #19, #22 and #23 have been merged as independent PRs.

## Reconciliation sources

| Source | Intended use | Required treatment |
|---|---|---|
| Tessera PR #19 | Typed graph contract and graph runtime | Principal graph foundation; review mutable nested configuration and fingerprint stability |
| Tessera PR #22 | Assurance-context schema and graph binding | Port context validation and binding onto the selected graph foundation |
| Tessera PR #23 | CAL adapter and full run binding | Preserve adapter transport, request/response validation, release modes and run binding; integrate assurance context |
| Tessera PR #1 | CAL-TRUSS-001 | Align acceptance fixture with existing M3 truss |

Do not merge #19, #22 and #23 independently in their current divergent state.

## Contract requirements

1. **Project revision:** immutable project/revision identity and canonical content hash.
2. **Graph contract:** typed nodes, ports, edges and deterministic execution fingerprint. Presentation-only layout must not affect the fingerprint.
3. **Run identity:** run ID, project/revision hash, graph fingerprint, assurance-context hash, solver manifest hash, environment identity and protocol version.
4. **Assurance context:** explicit design basis, code edition, units, load cases, structural scope, assumptions, applicability limits and required checks.
5. **Solver result:** solver/version, input/output hashes, execution and convergence status, diagnostics and units.
6. **Evidence package:** primary and independent results, reconciliation, CAL disposition, ledger closure, invalidation status and separate engineer approval.

## Provider-neutral OIDC execution authorization

The execution-authorization verifier is implemented as an optional adapter in
`tessera_adapters.oidc_authorization`. It is designed to plug into the existing
`execution_authorization_verifier(**context)` boundary without changing the
CAL admission or solver-dispatch protocol.

The adapter requires:

- An HTTPS OIDC issuer and HTTPS JWKS URI obtained from that issuer's
  `.well-known/openid-configuration` metadata.
- An explicit token audience identifying the Tessera structural execution API.
- An injected trusted-host token supplier; project files, graph nodes and
  untrusted client payloads must never supply execution credentials.
- A signed JWT access token with required issuer, audience, subject, token ID,
  issue/expiry times, the `execute` scope and exact execution-binding claims.
- RFC 7662 introspection over HTTPS. The token must be reported active at
  authorization time; an inactive or unavailable introspection result fails
  closed.
- An explicit asymmetric signing-algorithm allowlist. HMAC and unsigned
  algorithms are rejected.
- An optional/production-required client-ID allowlist.

The JWT must bind these exact values: project ID, revision ID, source IFC
hash, Structural IR hash, pre-authorization input hash, implementation-hashes
hash, runtime-environment hash, run ID, operation and authorization scope.
The adapter returns only the authorization ID, principal ID and validated
context to Tessera; it never returns the bearer token.

The optional dependency is installed with `pip install -e ".[auth]"`.
CI installs this extra and exercises signature validation, issuer/audience,
expiry, scope, client allowlisting, exact input binding and active/revoked
introspection behavior.

### Initial deployment profile: Keycloak

The detailed deployment contract, environment-variable profile, realm/client setup, dynamic-claim trust boundary, acceptance tests and operational controls are specified in [`docs/deployment/KEYCLOAK-EXECUTION-AUTH-001.md`](../deployment/KEYCLOAK-EXECUTION-AUTH-001.md). This remains a specification only; no live realm or trusted per-run authorization broker has been provisioned.

Keycloak is the first self-hosted candidate, not a hard dependency. Configure a
realm issuer, a confidential introspection client, an audience for the
Tessera execution API, an asymmetric signing key, and protocol mappers for the
execution-binding claims. Supply the client secret through the deployment
secret manager only. Configure the verifier with the realm issuer, JWKS URI,
audience, introspection endpoint and allowed backend client IDs.

The deployment must provision a trusted token supplier and an authorization
policy that issues the exact per-run claims only after checking the engineer or
service principal's permissions. A generic user login token without these
claims is not sufficient. The OIDC adapter validates identity and token
authorization; it does not itself decide whether a person is qualified to
approve a structural design.

No live Keycloak realm, credentials, issuer URL or production policy has been
configured in this repository. Provider wiring and deployment acceptance
remain pending. Token introspection is checked for active status and for
identity/scope/binding consistency when those claims are returned by the
provider. The introspection endpoint must be reachable and trusted by the
execution host.

## Runtime provenance binding

The governed IFC execution path records a runtime environment manifest containing the Python implementation and full version string, operating-system identity, machine architecture, libc identity, and installed versions (or explicit absence) of OpenSeesPy, NumPy, SciPy, IfcOpenShell and the CAL distribution.

The canonical hash of this manifest is included in the pre-authorization input hash, external authorization context, CAL load-case binding and analysis-input hash. A runtime change therefore changes the authorized input identity and prevents evidence reuse across those environments.

This is a local runtime description, not remote attestation. It does not prove host integrity, container immutability, dependency provenance or reproducible binary builds. CI must still verify the exact commit on its declared Python matrix, and deployment must use a controlled, recorded environment.

## Assurance modes

### LOCAL_DEMO

- May execute without an authoritative CAL sidecar.
- Must be labeled local/unverified.
- Must not produce a CAL PASS or releaseable evidence.
- Must not be represented as engineer-approved.

### CAL_REQUIRED

- Requires a configured and reachable authoritative CAL gate.
- Requires valid admission before solver dispatch.
- Requires verification of primary and independent results.
- Requires CAL PASS, valid ledger and valid closure before downstream evidence/report creation.
- Missing, malformed, stale or inconsistent responses fail closed to ABSTAIN/escalation.
- Engineer approval remains separate from CAL disposition.

## Provenance restriction

Until cryptographic signature verification and trusted-key management are implemented, assurance context provenance must not claim externally authenticated or signed status. Hash integrity alone proves content integrity, not source authenticity or engineering applicability.

## Required implementation changes

- Reconcile graph contract/runtime and graph-native production workflow from #19.
- Port strict assurance-context validation and bind its fingerprint to admission and verification.
- Reconcile the #23 CAL adapter with the context contract while preserving the existing sidecar protocol.
- Ensure assurance mode, context fingerprint and run identity participate in cache keys and evidence binding.
- Freeze graph configuration before execution or use defensive deep copies/canonical snapshots; a frozen dataclass with mutable nested dictionaries is not sufficient immutability.
- Ensure LOCAL_DEMO output is explicitly non-releaseable.
- Preserve the existing M3 production workflow and tests.

## CAL-TRUSS-001A acceptance

Use the existing M3 three-member truss fixture. Do not create a duplicate baseline.

Required cases:

- Valid model and boundary conditions admit execution.
- Invalid geometry is rejected.
- Missing mandatory context or boundary conditions abstains.
- Primary solver and independent direct-stiffness results reconcile under predeclared tolerances.
- Solver failure is ABSTAIN, not an engineering FAIL.
- Numerical disagreement is escalated.
- Changed project revision, graph, assurance context, solver artifact or relevant environment invalidates affected evidence.
- Runtime manifest changes alter the authorization and analysis-input binding; tests must demonstrate this invalidation behavior.
- Missing evidence or invalid ledger closure cannot produce PASS.
- Replayed or stale run responses are rejected.
- Human approval is recorded separately.

CAL-TRUSS-001B (design resistance, buckling, code checks and design selection) is explicitly out of scope for this integration.

## Required tests and gates

1. Contract/schema tests and canonical-hash tests.
2. Graph validation, typed-port, dependency-cycle and implementation-registry tests.
3. Assurance-context validation, binding and invalidation tests.
4. Sidecar framing, request/response identity, timeout and unavailable-state tests.
5. CAL_REQUIRED fail-closed and LOCAL_DEMO non-releaseability tests.
6. Independent numerical reconciliation and solver-failure classification tests.
7. Evidence closure, replay, stale-run and revision invalidation tests.
8. Full repository suite on the exact integration commit.
9. Clean-environment installation, project persistence, reopen and rerun test.

## Explicit non-goals

- No MovingSpace dependency upgrade.
- No merge of the source PRs as independent changes.
- No LangGraph migration.
- No broad UI rewrite.
- No IFC round-trip implementation in this milestone.
- No optimization/surrogate rollout.
- No claim of OS sandboxing, remote attestation, WORM storage or external authentication unless separately implemented and verified.

## Completion criteria

This PR must remain draft until the source changes are reconciled, all required tests pass on its exact head commit, and the clean-environment workflow is reproducible. A documentation-only commit does not satisfy the integration milestone.
