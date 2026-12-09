"""Trusted bootstrap for Tessera's CAL external-assurance child process."""
from __future__ import annotations

import json
import sys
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
    authorization = AuthorizationService(grants)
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
