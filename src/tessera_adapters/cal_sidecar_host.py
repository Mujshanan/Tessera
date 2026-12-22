"""Trusted bootstrap for Tessera's CAL external-assurance child process."""
from __future__ import annotations

import base64
import json
import os
import sys

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from pathlib import Path

from cal import AuthorizationGrant, AuthorizationService, EvidenceLedger
from cal.external_assurance import ExternalAssuranceService, serve_stdio

from tessera_adapters.cal_truss_verifier import TrussVerifier


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m tessera_adapters.cal_sidecar_host HOST_CONFIG.json")
    config_path = Path(sys.argv[1]).resolve(strict=True)
    config = json.loads(config_path.read_text(encoding="utf-8"))
    grants = {
        item["principal_id"]: AuthorizationGrant(
            principal_id=item["principal_id"],
            operations=frozenset(item["operations"]),
            scopes=frozenset(item["scopes"]),
        )
        for item in config["grants"]
    }
    authority_id = config.get("authority_id")
    encoded_public_keys = config.get("trusted_public_keys")
    encoded_private_key = os.environ.get("CAL_AUTHORITY_PRIVATE_KEY_B64")
    if not isinstance(authority_id, str) or not authority_id.strip():
        raise RuntimeError("trusted CAL authority_id is missing")
    if not isinstance(encoded_public_keys, dict) or authority_id not in encoded_public_keys:
        raise RuntimeError("trusted CAL authority public key is missing")
    if not isinstance(encoded_private_key, str) or not encoded_private_key:
        raise RuntimeError("host-provisioned CAL authority private key is missing")
    try:
        trusted_public_keys = {
            key: base64.b64decode(value, validate=True)
            for key, value in encoded_public_keys.items()
        }
        private_key = Ed25519PrivateKey.from_private_bytes(
            base64.b64decode(encoded_private_key, validate=True)
        )
    except (ValueError, TypeError) as exc:
        raise RuntimeError("CAL authority key configuration is malformed") from exc
    authorization = AuthorizationService(
        grants,
        authority_id=authority_id,
        signing_key=private_key,
        trusted_public_keys=trusted_public_keys,
    )
    verifier = TrussVerifier()
    verifier.verifier_sha256 = config["verifier_sha256"]
    ledger = EvidenceLedger(config["ledger_path"])
    service = ExternalAssuranceService(
        ledger=ledger,
        authorization=authorization,
        principal_id=config["principal_id"],
        artifact_roots=tuple(config["artifact_roots"]),
        verifiers={verifier.verifier_id: verifier},
    )
    try:
        serve_stdio(service)
    finally:
        ledger.close()


if __name__ == "__main__":
    main()
