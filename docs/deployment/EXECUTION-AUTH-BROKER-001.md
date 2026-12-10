# EXECUTION-AUTH-BROKER-001

Status: **Trusted broker contract and test implementation present; production policy/issuer not implemented**

## Purpose

Provide the missing server-side boundary between an authenticated Tessera user/service principal, an authorization decision for one exact execution, Keycloak-compatible token issuance, and the existing OIDC verifier.

The implementation is provider-neutral. It does not authenticate users, mint JWTs, sign tokens or configure Keycloak.

## Components

- `ExecutionAuthorizationBroker`: validates the exact execution context, invokes a trusted policy evaluator, optionally writes an allow-decision audit event, then delegates token creation to a trusted issuer.
- `BrokerBackedTokenSupplier`: adapts the broker to `OIDCExecutionAuthorizationVerifier.token_supplier(context)`.
- `OIDCExecutionAuthorizationVerifier`: independently validates the issued signed token and active introspection result before CAL admission.

## Request trust model

The broker receives `principal_id` from trusted server-side authentication middleware. It must never be accepted from the IFC, project file, graph config, browser payload or caller-supplied JSON.

The execution context must contain exactly:

- project_id
- revision_id
- source_ifc_sha256
- structural_ir_hash
- pre_authorization_input_hash
- implementation_hashes_hash
- runtime_environment_hash
- run_id
- operation
- authorization_scope

All five digest fields must be lowercase 64-character SHA-256 strings. The current default operation is `structural.reconcile`; the required scope is `execute`. Unknown fields are rejected rather than ignored.

## Policy evaluator contract

The injected policy evaluator receives the authenticated principal and an immutable-by-copy context mapping. It must independently evaluate tenant/project membership, execution permission, operation, revision/run scope, and any organization-specific restrictions.

An allow result must include:

```python
{"allowed": True, "decision_id": "durable-policy-decision-id"}
```

A missing decision ID, denial, malformed response or exception blocks token issuance. The policy decision ID is included in the token claims and audit event.

## Token issuer contract

The injected token issuer receives:

- authenticated principal ID
- exact claims, including all ten binding claims
- audience
- trusted broker client_id (configured server-side, never request-supplied)
- execute scope
- unique jti/authorization ID
- policy decision ID
- requested lifetime (30–900 seconds)

It must return a signed access token with issuer, audience, subject, token ID, issue/expiry times and the exact binding claims. The existing OIDC verifier validates the signature and claims and then performs active-token introspection.

This callback is deliberately not a generic direct call to Keycloak's ordinary token endpoint. Keycloak must be extended or fronted by a trusted broker that can issue per-run claims only after policy evaluation. Static protocol mappers must not copy untrusted request values into privileged claims.

## Audit and failure behavior

If an audit sink is configured, it must durably record the allow decision before token issuance. Audit failure blocks issuance. Audit events contain the principal, decision ID, authorization ID and exact execution context, but never the bearer token or secret.

Stable denial outcomes include invalid request, policy denial/failure, audit unavailability and token-issuance failure. Provider exception text and secrets are not returned.

## Integration

Use the broker as the OIDC verifier's token supplier:

```python
broker = ExecutionAuthorizationBroker(
    policy_evaluator=trusted_policy,
    token_issuer=trusted_token_issuer,
    audience="tessera-structural-execution",
    client_id="tessera-authorization-broker",
    audit_sink=durable_audit_sink,
)

supplier = BrokerBackedTokenSupplier(
    broker,
    principal_provider=trusted_authenticated_principal,
)

verifier = OIDCExecutionAuthorizationVerifier(
    issuer=issuer_url,
    audience="tessera-structural-execution",
    jwks_uri=jwks_url,
    token_supplier=supplier,
    introspector=token_introspector,
    allowed_client_ids=frozenset({"tessera-authorization-broker"}),
)
```

The functions shown above are deployment-provided dependencies, not implementations shipped by this repository.

## Tests

The broker test suite covers exact claim binding, missing/extra fields, malformed hashes, absent principal, policy denial, policy exceptions, audit failure, issuer failure, empty token, token-lifetime bounds, audit redaction and broker-backed token-supplier behavior. An end-to-end test also exercises the broker supplier through signed JWT validation and active-token introspection.

The broker module is included in the IFC governed-execution implementation hash manifest. A broker code change therefore changes the pre-authorization binding and invalidates prior authorization/evidence reuse.

## Remaining production work

- Implement and threat-model the actual authenticated API boundary.
- Implement a trusted policy engine with tenant/project/revision/run authorization.
- Implement a Keycloak extension or trusted token broker that issues exact per-run claims.
- Configure issuer/audience/JWKS/introspection and allowed client IDs.
- Add live-realm integration tests, token rotation and revocation behavior.
- Define token revalidation/lease behavior for long-running jobs.
- Configure durable audit storage and operational monitoring.
- Keep engineer approval separate from execution authorization.
