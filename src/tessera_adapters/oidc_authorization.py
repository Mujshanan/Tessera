"""Provider-neutral OIDC/OAuth2 authorization for CAL-governed execution.

The verifier accepts signed JWT access tokens, validates them against an
explicit issuer/audience/JWKS configuration, and requires RFC 7662
introspection to confirm that the token is still active. A trusted host-side
token supplier is injected; tokens are never read from project files or
returned in evidence.

This module does not create users, issue tokens, or implement engineer
release approval. Keycloak can be used as an issuer without changing this
contract.
"""
from __future__ import annotations

import base64
import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from typing import Any
from urllib.parse import urlparse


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


class OAuth2TokenIntrospector:
    """RFC 7662 token introspection using confidential-client authentication."""

    def __init__(
        self,
        endpoint: str,
        *,
        client_id: str,
        client_secret: str,
        timeout_seconds: float = 5.0,
    ) -> None:
        parsed = urlparse(endpoint)
        if parsed.scheme != "https" or not parsed.netloc:
            raise ValueError("Token introspection endpoint must use HTTPS")
        if not client_id.strip() or not client_secret:
            raise ValueError("Introspection client credentials are required")
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        self.endpoint = endpoint
        self.client_id = client_id
        self._client_secret = client_secret
        self.timeout_seconds = float(timeout_seconds)

    def __call__(self, token: str) -> Mapping[str, Any]:
        body = urllib.parse.urlencode({"token": token}).encode("ascii")
        credentials = base64.b64encode(
            f"{self.client_id}:{self._client_secret}".encode("utf-8")
        ).decode("ascii")
        request = urllib.request.Request(
            self.endpoint,
            data=body,
            headers={
                "Authorization": f"Basic {credentials}",
                "Content-Type": "application/x-www-form-urlencoded",
                "Accept": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, ValueError, UnicodeDecodeError) as exc:
            raise RuntimeError("OAuth2 token introspection request failed") from exc
        if not isinstance(payload, Mapping):
            raise RuntimeError("OAuth2 token introspection response is not an object")
        return payload


class OIDCExecutionAuthorizationVerifier:
    """Callable verifier compatible with execute_ifc_ir_with_cal.

    The token supplier is a trusted host integration, such as a workload
    identity broker or an authenticated backend session. The token must be a
    signed JWT access token issued for the configured audience. A separate
    introspection endpoint is mandatory so revoked/disabled tokens are not
    accepted solely because their JWT signature remains valid.
    """

    def __init__(
        self,
        *,
        issuer: str,
        audience: str,
        jwks_uri: str,
        token_supplier: Callable[[Mapping[str, Any]], str],
        introspector: Callable[[str], Mapping[str, Any]],
        required_scope: str = "execute",
        allowed_algorithms: tuple[str, ...] = ("RS256", "PS256", "ES256"),
        allowed_client_ids: frozenset[str] | None = None,
        leeway_seconds: int = 0,
    ) -> None:
        issuer_url = urlparse(issuer)
        jwks_url = urlparse(jwks_uri)
        if issuer_url.scheme != "https" or not issuer_url.netloc:
            raise ValueError("OIDC issuer must be an HTTPS URL")
        if jwks_url.scheme != "https" or not jwks_url.netloc:
            raise ValueError("OIDC JWKS URI must be an HTTPS URL")
        if not audience.strip() or not required_scope.strip():
            raise ValueError("OIDC audience and required scope are required")
        if not callable(token_supplier) or not callable(introspector):
            raise TypeError("token_supplier and introspector must be callable")
        if not allowed_algorithms or any(
            algorithm not in {"RS256", "RS384", "RS512", "PS256", "PS384", "PS512", "ES256", "ES384", "ES512"}
            for algorithm in allowed_algorithms
        ):
            raise ValueError("Only explicitly allowed asymmetric JWT algorithms are supported")
        if leeway_seconds < 0:
            raise ValueError("leeway_seconds cannot be negative")
        self.issuer = issuer.rstrip("/")
        self.audience = audience
        self.jwks_uri = jwks_uri
        self.token_supplier = token_supplier
        self.introspector = introspector
        self.required_scope = required_scope
        self.allowed_algorithms = tuple(allowed_algorithms)
        self.allowed_client_ids = allowed_client_ids
        self.leeway_seconds = leeway_seconds

    @staticmethod
    def _scope_set(value: Any) -> set[str]:
        if isinstance(value, str):
            return set(value.split())
        if isinstance(value, (list, tuple, set, frozenset)):
            return {item for item in value if isinstance(item, str)}
        return set()

    def __call__(self, **context: Any) -> Mapping[str, Any]:
        try:
            return self._verify(context)
        except Exception:
            # Do not return raw tokens, decoder errors, introspection bodies,
            # or provider secrets to CAL evidence or caller-facing output.
            return {"valid": False, "reason": "OIDC_AUTHENTICATION_OR_AUTHORIZATION_FAILED"}

    def _verify(self, context: Mapping[str, Any]) -> Mapping[str, Any]:
        if any(not isinstance(context.get(name), str) or not context[name] for name in _BINDING_CLAIMS):
            return {"valid": False, "reason": "OIDC_CONTEXT_INCOMPLETE"}

        token = self.token_supplier(context)
        if not isinstance(token, str) or not token.strip():
            return {"valid": False, "reason": "OIDC_ACCESS_TOKEN_UNAVAILABLE"}

        try:
            import jwt
        except ImportError as exc:
            raise RuntimeError("Install Tessera's optional auth dependencies") from exc

        signing_key = jwt.PyJWKClient(self.jwks_uri).get_signing_key_from_jwt(token).key
        claims = jwt.decode(
            token,
            signing_key,
            algorithms=list(self.allowed_algorithms),
            audience=self.audience,
            issuer=self.issuer,
            leeway=self.leeway_seconds,
            options={"require": ["exp", "iat", "iss", "aud", "sub", "jti"]},
        )
        if not isinstance(claims, Mapping):
            return {"valid": False, "reason": "OIDC_JWT_CLAIMS_INVALID"}

        principal_id = claims.get("sub")
        authorization_id = claims.get("jti")
        if not isinstance(principal_id, str) or not principal_id.strip():
            return {"valid": False, "reason": "OIDC_SUBJECT_MISSING"}
        if not isinstance(authorization_id, str) or not authorization_id.strip():
            return {"valid": False, "reason": "OIDC_TOKEN_ID_MISSING"}

        if any(claims.get(name) != context[name] for name in _BINDING_CLAIMS):
            return {"valid": False, "reason": "OIDC_EXECUTION_BINDING_MISMATCH"}
        if self.required_scope not in self._scope_set(claims.get("scope")):
            return {"valid": False, "reason": "OIDC_REQUIRED_SCOPE_MISSING"}

        client_id = claims.get("client_id")
        if self.allowed_client_ids is not None and client_id not in self.allowed_client_ids:
            return {"valid": False, "reason": "OIDC_CLIENT_NOT_ALLOWED"}

        introspection = self.introspector(token)
        if not isinstance(introspection, Mapping) or introspection.get("active") is not True:
            return {"valid": False, "reason": "OIDC_TOKEN_INACTIVE_OR_REVOKED"}

        # If the introspection provider returns these standard claims, they
        # must agree with the cryptographically verified JWT.
        for name, expected in (
            ("sub", principal_id),
            ("jti", authorization_id),
            ("iss", self.issuer),
            ("client_id", client_id),
        ):
            if name in introspection and introspection[name] != expected:
                return {"valid": False, "reason": "OIDC_INTROSPECTION_MISMATCH"}

        if "scope" in introspection and self.required_scope not in self._scope_set(introspection["scope"]):
            return {"valid": False, "reason": "OIDC_INTROSPECTION_SCOPE_MISSING"}

        for name in _BINDING_CLAIMS:
            if name in introspection and introspection[name] != context[name]:
                return {"valid": False, "reason": "OIDC_INTROSPECTION_BINDING_MISMATCH"}

        return {
            "valid": True,
            "authorization_id": authorization_id,
            "principal_id": principal_id,
            **dict(context),
        }
