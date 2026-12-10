from copy import deepcopy

import pytest

from tessera_adapters.execution_authorization_broker import (
    ExecutionAuthorizationBroker,
)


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


def make_broker(*, allowed=True, issuer_token="signed-test-token", **kwargs):
    calls = {"policy": [], "issuer": [], "audit": []}

    def policy_evaluator(*, principal_id, context):
        calls["policy"].append((principal_id, dict(context)))
        return {
            "allowed": allowed,
            "decision_id": "policy-decision-001",
        }

    def token_issuer(*, principal_id, claims, expires_in_seconds):
        calls["issuer"].append({
            "principal_id": principal_id,
            "claims": dict(claims),
            "expires_in_seconds": expires_in_seconds,
        })
        return issuer_token

    broker = ExecutionAuthorizationBroker(
        policy_evaluator=policy_evaluator,
        token_issuer=token_issuer,
        audience="tessera-structural-execution",
        client_id="tessera-authorization-broker",
        audit_sink=lambda event: calls["audit"].append(dict(event)),
        **kwargs,
    )
    return broker, calls


def test_broker_issues_token_only_for_exact_policy_approved_context():
    broker, calls = make_broker()
    result = broker.authorize(principal_id="engineer-42", context=CONTEXT)

    assert result["authorized"] is True
    assert result["access_token"] == "signed-test-token"
    assert result["token_type"] == "Bearer"
    assert result["expires_in"] == 300
    assert len(calls["policy"]) == len(calls["issuer"]) == len(calls["audit"]) == 1

    issued = calls["issuer"][0]
    assert issued["principal_id"] == "engineer-42"
    assert issued["claims"]["sub"] == "engineer-42"
    assert issued["claims"]["aud"] == "tessera-structural-execution"
    assert issued["claims"]["client_id"] == "tessera-authorization-broker"
    assert issued["claims"]["scope"] == "execute"
    assert all(issued["claims"][key] == value for key, value in CONTEXT.items())
    assert issued["claims"]["jti"] == result["authorization_id"]


def test_broker_rejects_missing_or_extra_context_fields_before_policy():
    broker, calls = make_broker()
    missing = dict(CONTEXT)
    missing.pop("run_id")
    extra = {**CONTEXT, "user_supplied_role": "admin"}

    assert broker.authorize(principal_id="engineer-42", context=missing)["authorized"] is False
    assert broker.authorize(principal_id="engineer-42", context=extra)["authorized"] is False
    assert calls["policy"] == []
    assert calls["issuer"] == []


@pytest.mark.parametrize("claim", [
    "source_ifc_sha256",
    "structural_ir_hash",
    "pre_authorization_input_hash",
    "implementation_hashes_hash",
    "runtime_environment_hash",
])
def test_broker_rejects_malformed_sha256_claims(claim):
    broker, calls = make_broker()
    context = deepcopy(CONTEXT)
    context[claim] = "not-a-sha256"

    result = broker.authorize(principal_id="engineer-42", context=context)
    assert result == {"authorized": False, "reason": "EXECUTION_REQUEST_INVALID"}
    assert calls["policy"] == [] and calls["issuer"] == []


def test_broker_rejects_untrusted_or_missing_principal():
    broker, calls = make_broker()
    result = broker.authorize(principal_id="", context=CONTEXT)
    assert result["authorized"] is False
    assert calls["policy"] == [] and calls["issuer"] == []


def test_broker_policy_denial_never_calls_token_issuer():
    broker, calls = make_broker(allowed=False)
    result = broker.authorize(principal_id="engineer-42", context=CONTEXT)

    assert result == {"authorized": False, "reason": "EXECUTION_POLICY_DENIED"}
    assert calls["issuer"] == []


def test_broker_policy_exception_fails_closed_without_leaking_exception():
    def broken_policy(**kwargs):
        raise RuntimeError("sensitive policy backend detail")

    broker, calls = make_broker()
    broker.policy_evaluator = broken_policy
    result = broker.authorize(principal_id="engineer-42", context=CONTEXT)

    assert result == {"authorized": False, "reason": "POLICY_EVALUATION_FAILED"}
    assert calls["issuer"] == []


def test_broker_audit_failure_blocks_token_issuance():
    broker, calls = make_broker()
    broker.audit_sink = lambda event: (_ for _ in ()).throw(RuntimeError("audit offline"))
    result = broker.authorize(principal_id="engineer-42", context=CONTEXT)

    assert result == {"authorized": False, "reason": "AUTHORIZATION_AUDIT_UNAVAILABLE"}
    assert calls["issuer"] == []


def test_broker_issuer_failure_fails_closed():
    broker, calls = make_broker()
    broker.token_issuer = lambda **kwargs: (_ for _ in ()).throw(RuntimeError("secret detail"))
    result = broker.authorize(principal_id="engineer-42", context=CONTEXT)

    assert result == {"authorized": False, "reason": "ACCESS_TOKEN_ISSUANCE_FAILED"}
    assert "secret detail" not in repr(result)


def test_broker_rejects_empty_token():
    broker, calls = make_broker(issuer_token=" ")
    result = broker.authorize(principal_id="engineer-42", context=CONTEXT)
    assert result == {"authorized": False, "reason": "ACCESS_TOKEN_ISSUANCE_FAILED"}


@pytest.mark.parametrize("lifetime", [0, 29, 901, True, 300.0])
def test_broker_rejects_unsafe_token_lifetime(lifetime):
    with pytest.raises(ValueError):
        make_broker(token_lifetime_seconds=lifetime)


def test_broker_audit_event_does_not_contain_access_token():
    broker, calls = make_broker()
    broker.authorize(principal_id="engineer-42", context=CONTEXT)
    assert "access_token" not in calls["audit"][0]



def test_broker_backed_supplier_uses_trusted_principal_and_returns_only_token():
    from tessera_adapters.execution_authorization_broker import BrokerBackedTokenSupplier

    broker, calls = make_broker()
    supplier = BrokerBackedTokenSupplier(
        broker,
        principal_provider=lambda: "authenticated-backend-principal",
    )
    token = supplier(CONTEXT)

    assert token == "signed-test-token"
    assert calls["policy"][0][0] == "authenticated-backend-principal"


def test_broker_backed_supplier_fails_closed_on_policy_denial():
    from tessera_adapters.execution_authorization_broker import BrokerBackedTokenSupplier

    broker, calls = make_broker(allowed=False)
    supplier = BrokerBackedTokenSupplier(
        broker,
        principal_provider=lambda: "authenticated-backend-principal",
    )
    with pytest.raises(RuntimeError, match="EXECUTION_POLICY_DENIED"):
        supplier(CONTEXT)
    assert calls["issuer"] == []
