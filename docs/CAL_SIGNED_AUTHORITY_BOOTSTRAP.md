# CAL signed-authority bootstrap

Tessera's CAL adapter is a consumer of the CAL external-assurance protocol. It does not implement or own authorization policy, event signing, signature verification, or the evidence ledger.

## Host configuration

The trusted host supplies three values when constructing `CALStructuralGate`:

- an `AuthorizationService`-compatible grant snapshot with an explicit `authority_id` and trusted Ed25519 public-key map;
- the corresponding raw 32-byte Ed25519 private key encoded as strict base64 in `authority_private_key_b64`;
- the host-configured principal ID.

The sidecar host constructs CAL's `AuthorizationService`, signs the event, and verifies it against the independently supplied public-key pin. CAL rejects a mismatched signer and trust pin.

## Secret handling

The private key is not written to the temporary JSON sidecar configuration or sent in the request payload. The Tessera host passes it to the child process through `CAL_AUTHORITY_PRIVATE_KEY_B64`. The sidecar host decodes it and creates the CAL signing service.

Production callers must source this value from a host secret manager, protected service environment, or hardware-backed key service. Do not put it in a project manifest, repository, agent prompt, solver input, or ordinary config file. The current environment-variable bootstrap is a prototype host integration; HSM-backed signing, rotation and revocation remain deployment work.

## Example test setup

The integration test uses deterministic test-only key bytes. This is solely to make the cross-process signature tests reproducible. Never reuse those keys outside tests.

## Dependency status

The `cal` optional dependency currently points to the CAL signed-authorization PR branch for cross-repository integration testing. After CAL PR #52 is merged and released, update this dependency to the approved CAL mainline tag or immutable commit.
