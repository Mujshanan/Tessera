"""Trusted bootstrap for Tessera's CAL external-assurance child process."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from cal import AuthorizationGrant, AuthorizationService, EvidenceLedger
from cal.external_assurance import ExternalAssuranceService, serve_stdio

from tessera_adapters.cal_truss_verifier import TrussVerifier
from tessera_adapters.cal_aci318_column_verifier import ACI318NominalCloudVerifier
from tessera_adapters.cal_aci318_phi_verifier import ACI318PointwisePhiVerifier
from tessera_adapters.cal_rc_column_slenderness_screen_verifier import RCColumnSlendernessScreenVerifier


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
    truss = TrussVerifier()
    column = ACI318NominalCloudVerifier()
    pointwise_phi = ACI318PointwisePhiVerifier()
    slenderness_screen = RCColumnSlendernessScreenVerifier()
    digests = config.get("verifier_sha256_by_id", {})
    truss.verifier_sha256 = digests.get(truss.verifier_id, config.get("verifier_sha256", ""))
    column.verifier_sha256 = digests.get(column.verifier_id, "")
    pointwise_phi.verifier_sha256 = digests.get(pointwise_phi.verifier_id, "")
    slenderness_screen.verifier_sha256 = digests.get(slenderness_screen.verifier_id, "")
    verifiers = {truss.verifier_id: truss, column.verifier_id: column,
                 pointwise_phi.verifier_id: pointwise_phi,
                 slenderness_screen.verifier_id: slenderness_screen}
    ledger = EvidenceLedger(config["ledger_path"])
    service = ExternalAssuranceService(
        ledger=ledger,
        authorization=authorization,
        principal_id=config["principal_id"],
        artifact_roots=tuple(config["artifact_roots"]),
        verifiers=verifiers,
    )
    try:
        serve_stdio(service)
    finally:
        ledger.close()


if __name__ == "__main__":
    main()
