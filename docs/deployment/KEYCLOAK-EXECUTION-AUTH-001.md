# KEYCLOAK-EXECUTION-AUTH-001

Status: **Deployment profile specification — not provisioned**

Target: deploy the existing provider-neutral Tessera OIDC execution verifier against a self-hosted Keycloak realm, without making Keycloak a runtime dependency of Tessera.

This document specifies the integration contract. It does not create a realm, issue credentials, configure a live authorization policy, or establish production readiness.

## 1. Trust boundary

Use three distinct roles:

1. **Keycloak realm** — authenticates users and service accounts, signs access tokens, publishes signing keys, and answers token-introspection requests.
2. **Tessera authorization broker** — trusted server-side component that evaluates whether a principal may execute a specific project revision/run and obtains a short-lived token carrying the exact execution-binding claims.
3. **Tessera execution host** — obtains the token only through an injected trusted `token_supplier(context)`, validates it with `OIDCExecutionAuthorizationVerifier`, persists CAL admission, claims the one-shot dispatch guard, and only then dispatches solvers.

The browser, project files, IFC payload, graph nodes and user-controlled request fields are not trusted token suppliers and must not choose or overwrite authorization claims.

**Important:** ordinary static Keycloak protocol mappers are not, by themselves, a per-run authorization policy. Do not map client-supplied project/run values directly into privileged token claims. Dynamic claims must be issued only by a trusted authorization component after it has independently checked the requested operation and all binding values. This may be implemented with a controlled Keycloak extension or a trusted broker/token-issuance design. The exact issuance mechanism is a deployment decision and remains unimplemented here.

## 2. Keycloak realm profile

Create a dedicated realm for the Tessera deployment. Do not use the master realm for application execution.

Configure:

- HTTPS externally, with a stable issuer URL.
- An asymmetric realm signing key. Keep private signing keys under Keycloak's supported key-management controls; never export them into Tessera configuration.
- A confidential client for the Tessera execution host's token introspection calls.
- A resource-server audience representing the Tessera execution API.
- A distinct client identity for the trusted authorization broker.
- A narrowly scoped execution permission (scope name: `execute`) and explicit role/policy checks.
- Short-lived access tokens appropriate to the expected run duration; define an explicit renewal/revalidation policy for long-running runs.
- Audit events for authentication, token issuance, introspection, policy denial and administrative changes.

Do not enable Direct Access Grants or Implicit Flow for this integration unless a separate reviewed requirement justifies them. Prefer a server-side authorization-code flow for interactive user authentication and a separately controlled service-to-service mechanism for the broker.

## 3. Required endpoints

Derive endpoints from the realm's OIDC discovery document at:

```text
https://<keycloak-host>/realms/<realm>/.well-known/openid-configuration
```

The deployed verifier is configured explicitly with the discovered values; it does not currently perform discovery automatically.

Expected endpoint patterns (verify against the live discovery document):

- Issuer: `https://<keycloak-host>/realms/<realm>`
- JWKS: `https://<keycloak-host>/realms/<realm>/protocol/openid-connect/certs`
- Introspection: `https://<keycloak-host>/realms/<realm>/protocol/openid-connect/token/introspect`

The introspection endpoint is called by a confidential client. The introspection client must be authorized to introspect tokens intended for the Tessera execution audience. Keep audience validation enabled; do not solve an audience mismatch by globally weakening introspection checks.

## 4. Environment/configuration contract

The deployment wrapper may read the following values from its environment or secret manager and pass them to the existing adapter:

| Variable | Required | Meaning |
|---|---:|---|
| `TESSERA_OIDC_ISSUER` | yes | Exact realm issuer URL |
| `TESSERA_OIDC_AUDIENCE` | yes | Exact execution API audience |
| `TESSERA_OIDC_JWKS_URI` | yes | Realm signing-key endpoint |
| `TESSERA_OIDC_INTROSPECTION_URL` | yes | Realm token-introspection endpoint |
| `TESSERA_OIDC_INTROSPECTION_CLIENT_ID` | yes | Confidential introspection client ID |
| `TESSERA_OIDC_INTROSPECTION_CLIENT_SECRET` | yes | Secret-manager supplied client secret |
| `TESSERA_OIDC_ALLOWED_CLIENT_IDS` | production | Comma-separated allowlist of broker client IDs |
| `TESSERA_OIDC_REQUIRED_SCOPE` | no | Defaults to `execute` |
| `TESSERA_OIDC_ALLOWED_ALGORITHMS` | no | Explicit asymmetric allowlist; default adapter list is RS256, PS256, ES256 |
| `TESSERA_OIDC_LEEWAY_SECONDS` | no | Defaults to zero; any nonzero allowance requires security review |

Never commit a populated environment file, client secret, access token, private key, refresh token or live realm export containing credentials. The introspection secret belongs only to the execution host's secret manager. Do not expose it to the browser or workflow graph.

The `token_supplier(context)` is a separate trusted-host dependency. It must authenticate to the authorization broker using a deployment-approved workload identity or equivalent mechanism, request authorization for the exact supplied context, and return only the resulting access token. It must not accept a bearer token from the user-facing request as a substitute.

## 5. Access-token claim contract

The verifier requires these standard claims:

- `iss`, `aud`, `sub`, `jti`, `iat`, `exp`
- `scope` containing `execute`
- `client_id` when a client allowlist is enforced (ensure the deployed Keycloak token format and verifier agree on the issuing-client claim; do not assume that `azp` and `client_id` are interchangeable without a tested mapping).

It also requires exact equality for every execution-binding claim:

| Claim | Bound value |
|---|---|
| `project_id` | Tessera project identity |
| `revision_id` | Immutable project revision |
| `source_ifc_sha256` | Source IFC bytes hash |
| `structural_ir_hash` | Canonical Structural IR hash |
| `pre_authorization_input_hash` | Pre-authorization model/input hash |
| `implementation_hashes_hash` | Hash of implementation artifact hashes |
| `runtime_environment_hash` | Runtime manifest hash |
| `run_id` | Unique execution run |
| `operation` | Exact requested operation |
| `authorization_scope` | Exact policy scope for this run |

These values are per-run facts, not static user profile attributes. The broker must derive them from the execution request it independently validates and authorize only the exact tuple. It must reject missing, stale, malformed or conflicting values. A generic login token, broad role membership or a token with only the `execute` scope is insufficient.

Where introspection returns standard identity, scope or binding claims, the current adapter checks them for consistency with the signed JWT/context. Verify actual Keycloak introspection output in an integration test before deployment, including the client identifier field and custom-claim visibility.

## 5A. Tessera broker implementation boundary

The provider-neutral broker contract is implemented in `src/tessera_adapters/execution_authorization_broker.py`, with tests in `tests/test_execution_authorization_broker.py`. It validates the exact ten-claim execution context, evaluates an injected policy, optionally requires a successful audit write before issuance, and delegates token creation to an injected issuer. `BrokerBackedTokenSupplier` adapts it to the existing OIDC verifier.

See [EXECUTION-AUTH-BROKER-001](EXECUTION-AUTH-BROKER-001.md) for the interface and deployment contract.

This is not a live token issuer or policy engine. The production `policy_evaluator`, durable `audit_sink`, authenticated `principal_provider` and signed-token `token_issuer` still need to be implemented and provisioned. The token issuer must be a reviewed Keycloak extension or trusted broker capable of issuing the exact per-run claims after policy evaluation; the ordinary Keycloak token endpoint with static mappers is not sufficient.

## 6. Keycloak configuration sequence

1. Create the dedicated realm and configure its HTTPS public issuer.
2. Configure and verify an asymmetric active signing key and JWKS publication.
3. Create the Tessera execution API resource/audience identity.
4. Create the confidential introspection client. Store its secret only in the deployment secret manager.
5. Create the trusted authorization broker client/service identity. Give it only the permissions needed to evaluate execution authorization and obtain the narrowly scoped token.
6. Define the `execute` scope and role/policy requirements. Separate permission to execute from permission to approve/release engineering output.
7. Implement the trusted per-run claim issuance path. Do not use browser-supplied claims or static user attributes as proof of project/run authorization.
8. Configure only the required protocol mappers/client scopes. Ensure the access token contains the execution audience, required standard claims and broker identity claim; ensure introspection exposes the claims the adapter expects.
9. Use Keycloak's client-scope evaluation/token preview to inspect the effective access token before wiring Tessera.
10. Configure the Tessera host environment and injected token supplier. Restrict network access to the issuer, JWKS and introspection endpoints.
11. Run the integration acceptance tests below against the actual realm before enabling CAL_REQUIRED execution.

Keycloak's audience mapper and introspection behavior are version/configuration sensitive. Use the official documentation for the exact deployed Keycloak release and verify the discovery document and token output from that realm.

## 7. Acceptance tests required before production

- Valid token for the exact run is accepted.
- Wrong issuer, audience, signing key or algorithm is rejected.
- Expired token and not-yet-valid token are rejected.
- Missing subject, token ID, `execute` scope or required binding claim is rejected.
- Every one of the ten binding claims is independently mutated and rejected.
- Disallowed broker client is rejected.
- Inactive/revoked token is rejected by introspection.
- Introspection timeout, TLS failure, invalid credentials, malformed JSON and non-object response all fail closed.
- Introspection subject, token ID, issuer, client ID, scope and returned binding claims are checked when present.
- Token supplier failure, empty token and broker policy denial block solver dispatch.
- A token for run A cannot authorize run B, a changed IFC, changed IR, changed implementation or changed runtime.
- The actual Keycloak-issued access token and introspection response are captured in redacted test fixtures; no bearer token or secret is stored in repository artifacts.
- Revocation behavior is tested during a long-running execution. Current verifier checks active status at authorization time; it does not continuously re-introspect mid-run.
- Engineer approval is separately authenticated and recorded; execution authorization must never imply design approval.

## 8. Operational controls and limitations

- Use TLS with certificate verification. Do not set insecure TLS options or bypass issuer/JWKS endpoint validation.
- Keep the introspection client secret out of logs, traces, exception messages, CAL evidence and browser state.
- Restrict outbound network access from the execution host to approved identity endpoints.
- Rotate signing keys and client secrets under a documented overlap/rollback procedure; test JWKS cache/key-rotation behavior.
- Set token lifetime and maximum run duration together. For long jobs, define whether to revalidate at checkpoints or require a bounded execution lease.
- Monitor and alert on authorization denials, introspection errors, unusual broker clients and repeated run-binding failures.
- Keep human approval in a distinct authenticated workflow with its own role, event, evidence and revision binding.
- The OIDC adapter authenticates a principal and validates token authorization; it does not establish professional competence, engineer-of-record status, design correctness or code compliance.
- OIDC/JWT validation is not host attestation. Runtime manifest hashing is not remote attestation. The local SQLite dispatch guard is not a distributed lock. The CAL ledger is tamper-evident, not WORM storage.

## 9. Deployment status

Not yet done:

- No Keycloak realm or tenant has been created.
- No issuer, audience, client IDs, secrets, service accounts or signing-key policy has been configured.
- No trusted token supplier or per-run authorization broker has been implemented.
- No live-realm token/introspection integration tests have been run.
- No production deployment or engineer-approval workflow has been established.

Therefore this profile is a deployment specification only. Keep PR #24 in draft and keep CAL_REQUIRED production execution disabled until the acceptance tests pass against the actual deployment.
