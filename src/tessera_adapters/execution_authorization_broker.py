"""Trusted-host execution authorization broker contract.

This module does not authenticate users or sign JWTs. The caller must supply a
principal established by trusted server-side authentication middleware. Policy
evaluation and token issuance are injected dependencies so a deployment can
use a reviewed Keycloak extension or authorization broker without coupling the
Tessera execution engine to a particular identity provider.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
import re
import uuid
from typing import Any


_BINDING_CLAIMS = (
    "project_id",
    "revision_id",
    "source_ifc_sha256",
    "structural_ir_hash",
    "pre_authorization_input_hash",
    "implementation_hashes_hash",
    "runtime_environment_hash",
    "run_id",
    "operation",
    "authorization_scope",
)
_HASH_CLAIMS = frozenset({
    "source_ifc_sha256",
    "structural_ir_hash",
    "pre_authorization_input_hash",
    "implementation_hashes_hash",
    "runtime_environment_hash",
})
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class ExecutionAuthorizationBroker:
    """Evaluate one exact execution request and ask a trusted issuer for a token.

    Args:
        policy_evaluator: Trusted policy function called with keyword arguments
            principal_id and context. It must return an allow decision with a
            durable decision_id.
        token_issuer: Trusted issuer function called with keyword arguments
            principal_id, claims and expires_in_seconds. It must return a
            short-lived signed access-token string. A Keycloak extension or
            trusted token broker must enforce the claims and sign the token.
        audience: Exact audience for the Tessera execution API.
        allowed_operations: Explicit operation allowlist.
        token_lifetime_seconds: Short token lifetime, bounded to 30..900 seconds.
        audit_sink: Optional trusted audit callback. If configured, it must
            durably record the allow decision before token issuance; failure
            blocks issuance. Production deployments should configure it.
    """

    def __init__(
        self,
        *,
        policy_evaluator: Callable[..., Mapping[str, Any]],
        token_issuer: Callable[..., str],
        audience: str,
        client_id: str,
        allowed_operations: frozenset[str] = frozenset({"structural.reconcile"}),
        token_lifetime_seconds: int = 300,
        audit_sink: Callable[[Mapping[str, Any]], Any] | None = None,
    ) -> None:
        if not callable(policy_evaluator) or not callable(token_issuer):
            raise TypeError("Trusted policy_evaluator and token_issuer are required")
        if not isinstance(audience, str) or not audience.strip():
            raise ValueError("A non-empty execution API audience is required")
        if not isinstance(client_id, str) or not client_id.strip():
            raise ValueError("A trusted broker client_id is required")
        if (
            isinstance(token_lifetime_seconds, bool)
            or not isinstance(token_lifetime_seconds, int)
            or not 30 <= token_lifetime_seconds <= 900
        ):
            raise ValueError("Token lifetime must be between 30 and 900 seconds")
        if (
            not isinstance(allowed_operations, (set, frozenset))
            or not allowed_operations
            or any(not isinstance(item, str) or not item.strip() for item in allowed_operations)
        ):
            raise ValueError("An explicit operation allowlist is required")
        if audit_sink is not None and not callable(audit_sink):
            raise TypeError("audit_sink must be callable")
        self.policy_evaluator = policy_evaluator
        self.token_issuer = token_issuer
        self.audience = audience
        self.client_id = client_id
        self.allowed_operations = frozenset(allowed_operations)
        self.token_lifetime_seconds = token_lifetime_seconds
        self.audit_sink = audit_sink

    def _validate_request(
        self, principal_id: Any, context: Any
    ) -> tuple[str, dict[str, str]] | None:
        if not isinstance(principal_id, str) or not principal_id.strip():
            return None
        if not isinstance(context, Mapping) or set(context) != set(_BINDING_CLAIMS):
            return None

        normalized: dict[str, str] = {}
        for name in _BINDING_CLAIMS:
            value = context.get(name)
            if not isinstance(value, str) or not value.strip():
                return None
            normalized[name] = value

        for name in _HASH_CLAIMS:
            if _SHA256.fullmatch(normalized[name]) is None:
                return None
        if normalized["authorization_scope"] != "execute":
            return None
        if normalized["operation"] not in self.allowed_operations:
            return None
        return principal_id.strip(), normalized

    def authorize(
        self, *, principal_id: str, context: Mapping[str, Any]
    ) -> dict[str, Any]:
        """Return a short-lived bearer token only after exact policy approval.

        The method emits stable denial codes and never returns exception text,
        provider responses, secrets or partial token material.
        """
        validated = self._validate_request(principal_id, context)
        if validated is None:
            return {"authorized": False, "reason": "EXECUTION_REQUEST_INVALID"}
        subject, bound_context = validated
        try:
            decision = self.policy_evaluator(
                principal_id=subject,
                context=dict(bound_context),
            )
        except Exception:
            return {"authorized": False, "reason": "POLICY_EVALUATION_FAILED"}

        if (
            not isinstance(decision, Mapping)
            or decision.get("allowed") is not True
            or not isinstance(decision.get("decision_id"), str)
            or not decision["decision_id"].strip()
        ):
            return {"authorized": False, "reason": "EXECUTION_POLICY_DENIED"}

        authorization_id = str(uuid.uuid4())
        claims = {
            **bound_context,
            "sub": subject,
            "jti": authorization_id,
            "aud": self.audience,
            "client_id": self.client_id,
            "scope": "execute",
            "policy_decision_id": decision["decision_id"],
        }
        audit_event = {
            "event": "execution_authorization_allowed",
            "authorization_id": authorization_id,
            "principal_id": subject,
            "policy_decision_id": decision["decision_id"],
            "execution_context": dict(bound_context),
            "audience": self.audience,
            "expires_in_seconds": self.token_lifetime_seconds,
        }
        if self.audit_sink is not None:
            try:
                self.audit_sink(audit_event)
            except Exception:
                return {"authorized": False, "reason": "AUTHORIZATION_AUDIT_UNAVAILABLE"}

        try:
            token = self.token_issuer(
                principal_id=subject,
                claims=claims,
                expires_in_seconds=self.token_lifetime_seconds,
            )
        except Exception:
            return {"authorized": False, "reason": "ACCESS_TOKEN_ISSUANCE_FAILED"}

        if not isinstance(token, str) or not token.strip():
            return {"authorized": False, "reason": "ACCESS_TOKEN_ISSUANCE_FAILED"}

        return {
            "authorized": True,
            "authorization_id": authorization_id,
            "principal_id": subject,
            "access_token": token,
            "token_type": "Bearer",
            "expires_in": self.token_lifetime_seconds,
        }


class BrokerBackedTokenSupplier:
    """Adapt the broker to OIDCExecutionAuthorizationVerifier.token_supplier.

    principal_provider must read the authenticated principal from trusted
    server-side request/session context. It must never parse a principal from
    the execution payload or project files.
    """

    def __init__(
        self,
        broker: ExecutionAuthorizationBroker,
        *,
        principal_provider: Callable[[], str],
    ) -> None:
        if not isinstance(broker, ExecutionAuthorizationBroker):
            raise TypeError("broker must be an ExecutionAuthorizationBroker")
        if not callable(principal_provider):
            raise TypeError("principal_provider must be callable")
        self.broker = broker
        self.principal_provider = principal_provider

    def __call__(self, context: Mapping[str, Any]) -> str:
        try:
            principal_id = self.principal_provider()
            result = self.broker.authorize(
                principal_id=principal_id,
                context=context,
            )
        except Exception as exc:
            raise RuntimeError("Trusted execution authorization unavailable") from exc
        if result.get("authorized") is not True:
            reason = result.get("reason", "EXECUTION_POLICY_DENIED")
            raise RuntimeError(f"Execution authorization denied: {reason}")
        token = result.get("access_token")
        if not isinstance(token, str) or not token.strip():
            raise RuntimeError("Trusted execution authorization returned no token")
        return token
