import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from tessera_adapters.oidc_authorization import (
    OIDCExecutionAuthorizationVerifier,
    OAuth2TokenIntrospector,
)


ISSUER = "https://identity.example.test/realms/engineering"
AUDIENCE = "tessera-structural-execution"
JWKS_URI = ISSUER + "/protocol/openid-connect/certs"
CONTEXT = {
    "project_id": "PROJECT-001",
    "revision_id": "REV-007",
    "source_ifc_sha256": "a" * 64,
    "structural_ir_hash": "b" * 64,
    "pre_authorization_input_hash": "c" * 64,
    "implementation_hashes_hash": "d" * 64,
    "runtime_environment_hash": "e" * 64,
    "run_id": "RUN-009",
    "operation": "structural.reconcile",
    "authorization_scope": "execute",
}


@pytest.fixture
def signing_keys(monkeypatch):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()

    class SigningKey:
        key = public_key

    class FakeJWKClient:
        def __init__(self, uri):
            assert uri == JWKS_URI

        def get_signing_key_from_jwt(self, token):
            return SigningKey()

    monkeypatch.setattr(jwt, "PyJWKClient", FakeJWKClient)
    return private_key


def make_verifier(private_key, *, active=True, claims_override=None, introspection_override=None):
    now = int(time.time())
    claims = {
        **CONTEXT,
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": "engineer-42",
        "jti": "grant-123",
        "client_id": "tessera-backend",
        "scope": "openid execute",
        "iat": now,
        "exp": now + 300,
    }
    claims.update(claims_override or {})
    token = jwt.encode(claims, private_key, algorithm="RS256")

    def introspector(received):
        assert received == token
        return {"active": active, "sub": claims["sub"], "jti": claims["jti"], **(introspection_override or {})}

    verifier = OIDCExecutionAuthorizationVerifier(
        issuer=ISSUER,
        audience=AUDIENCE,
        jwks_uri=JWKS_URI,
        token_supplier=lambda context: token,
        introspector=introspector,
        allowed_client_ids=frozenset({"tessera-backend"}),
    )
    return verifier, token


def test_oidc_verifier_accepts_exact_scoped_active_execution(signing_keys):
    verifier, _ = make_verifier(signing_keys)
    result = verifier(**CONTEXT)
    assert result["valid"] is True
    assert result["principal_id"] == "engineer-42"
    assert result["authorization_id"] == "grant-123"
    assert all(result[key] == value for key, value in CONTEXT.items())


def test_oidc_verifier_rejects_revoked_token(signing_keys):
    verifier, _ = make_verifier(signing_keys, active=False)
    assert verifier(**CONTEXT)["valid"] is False


def test_oidc_verifier_rejects_wrong_execution_binding(signing_keys):
    verifier, _ = make_verifier(
        signing_keys,
        claims_override={"run_id": "OTHER-RUN"},
    )
    assert verifier(**CONTEXT)["valid"] is False


def test_oidc_verifier_rejects_missing_execute_scope(signing_keys):
    verifier, _ = make_verifier(
        signing_keys,
        claims_override={"scope": "openid profile"},
    )
    assert verifier(**CONTEXT)["valid"] is False


def test_oidc_verifier_rejects_unapproved_client(signing_keys):
    verifier, _ = make_verifier(
        signing_keys,
        claims_override={"client_id": "unknown-client"},
    )
    assert verifier(**CONTEXT)["valid"] is False


def test_oidc_verifier_rejects_introspection_identity_mismatch(signing_keys):
    verifier, _ = make_verifier(
        signing_keys,
        introspection_override={"sub": "different-principal"},
    )
    assert verifier(**CONTEXT)["valid"] is False


def test_oidc_verifier_rejects_incomplete_context(signing_keys):
    verifier, _ = make_verifier(signing_keys)
    incomplete = dict(CONTEXT)
    incomplete.pop("runtime_environment_hash")
    assert verifier(**incomplete)["valid"] is False


def test_introspection_endpoint_requires_https():
    with pytest.raises(ValueError):
        OAuth2TokenIntrospector(
            "http://identity.example.test/introspect",
            client_id="tessera",
            client_secret="not-a-real-secret",
        )

def test_oidc_verifier_rejects_expired_token(signing_keys):
    verifier, _ = make_verifier(
        signing_keys,
        claims_override={"exp": int(time.time()) - 60},
    )
    assert verifier(**CONTEXT)["valid"] is False


def test_oidc_verifier_rejects_wrong_issuer(signing_keys):
    verifier, _ = make_verifier(
        signing_keys,
        claims_override={"iss": "https://untrusted.example.test"},
    )
    assert verifier(**CONTEXT)["valid"] is False


def test_oidc_verifier_rejects_wrong_audience(signing_keys):
    verifier, _ = make_verifier(
        signing_keys,
        claims_override={"aud": "another-service"},
    )
    assert verifier(**CONTEXT)["valid"] is False


def test_oidc_verifier_rejects_introspection_scope_mismatch(signing_keys):
    verifier, _ = make_verifier(
        signing_keys,
        introspection_override={"scope": "openid profile"},
    )
    assert verifier(**CONTEXT)["valid"] is False

def test_oidc_verifier_rejects_invalid_signature(signing_keys):
    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa

    verifier, _ = make_verifier(signing_keys)
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = int(time.time())
    forged = jwt.encode(
        {
            **CONTEXT,
            "iss": ISSUER,
            "aud": AUDIENCE,
            "sub": "engineer-42",
            "jti": "forged-grant",
            "client_id": "tessera-backend",
            "scope": "execute",
            "iat": now,
            "exp": now + 300,
        },
        other_key,
        algorithm="RS256",
    )
    verifier.token_supplier = lambda context: forged
    assert verifier(**CONTEXT)["valid"] is False



def test_broker_supplier_and_oidc_verifier_integrate_end_to_end(signing_keys, monkeypatch):
    from tessera_adapters.execution_authorization_broker import (
        BrokerBackedTokenSupplier,
        ExecutionAuthorizationBroker,
    )

    now = int(time.time())

    def policy_evaluator(*, principal_id, context):
        assert principal_id == "engineer-42"
        assert context == CONTEXT
        return {"allowed": True, "decision_id": "policy-001"}

    def token_issuer(*, principal_id, claims, expires_in_seconds):
        payload = {
            **claims,
            "iss": ISSUER,
            "iat": now,
            "exp": now + expires_in_seconds,
        }
        return jwt.encode(payload, signing_keys, algorithm="RS256")

    broker = ExecutionAuthorizationBroker(
        policy_evaluator=policy_evaluator,
        token_issuer=token_issuer,
        audience=AUDIENCE,
        client_id="tessera-authorization-broker",
    )
    supplier = BrokerBackedTokenSupplier(
        broker,
        principal_provider=lambda: "engineer-42",
    )

    class SigningKey:
        key = signing_keys.public_key()

    class FakeJWKClient:
        def __init__(self, uri):
            assert uri == JWKS_URI

        def get_signing_key_from_jwt(self, token):
            return SigningKey()

    monkeypatch.setattr(jwt, "PyJWKClient", FakeJWKClient)

    def introspector(token):
        claims = jwt.decode(
            token,
            options={"verify_signature": False},
            algorithms=["RS256"],
            audience=AUDIENCE,
            issuer=ISSUER,
        )
        return {
            "active": True,
            "sub": claims["sub"],
            "jti": claims["jti"],
            "iss": claims["iss"],
            "client_id": claims["client_id"],
            "scope": claims["scope"],
            **{name: claims[name] for name in CONTEXT},
        }

    verifier = OIDCExecutionAuthorizationVerifier(
        issuer=ISSUER,
        audience=AUDIENCE,
        jwks_uri=JWKS_URI,
        token_supplier=supplier,
        introspector=introspector,
        allowed_client_ids=frozenset({"tessera-authorization-broker"}),
    )
    result = verifier(**CONTEXT)

    assert result["valid"] is True
    assert result["principal_id"] == "engineer-42"
    assert all(result[name] == value for name, value in CONTEXT.items())
