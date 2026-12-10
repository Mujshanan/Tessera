"""Trusted bootstrap for Tessera's CAL external-assurance child process."""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

from cal import AuthorizationGrant, AuthorizationService, EvidenceLedger
from cal.external_assurance import ExternalAssuranceService, serve_stdio

from tessera_adapters.cal_truss_verifier import TrussVerifier


class UniqueRunExternalAssuranceService(ExternalAssuranceService):
    """Reject replayed run IDs, including across sidecar process restarts.

    The SQLite reservation table serializes competing sidecar processes. The
    CAL event ledger remains the audit record; the reservation table is an
    operational uniqueness guard, not evidence or a trust anchor.
    """

    def _admit(self, request_id: str, payload: dict) -> dict:
        execution = payload.get("execution", {})
        if not isinstance(execution, dict):
            return super()._admit(request_id, payload)
        run_id = execution.get("run_id")
        project_id = execution.get("project_id")
        revision_id = execution.get("revision_id")
        if not all(isinstance(value, str) and value.strip() for value in (
            run_id, project_id, revision_id
        )):
            return super()._admit(request_id, payload)

        for event in self.ledger.replay():
            if event.event_type == "cal.external.admitted":
                binding = event.payload.get("binding", {})
                if binding.get("run_id") == run_id:
                    return {
                        "ok": False, "decision": "ABSTAIN",
                        "error_code": "RUN_ID_ALREADY_USED",
                    }

        reserved = False
        with sqlite3.connect(self.ledger.path, timeout=5.0) as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """CREATE TABLE IF NOT EXISTS tessera_run_id_reservations (
                    run_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    revision_id TEXT NOT NULL
                )"""
            )
            try:
                connection.execute(
                    "INSERT INTO tessera_run_id_reservations "
                    "(run_id, project_id, revision_id) VALUES (?, ?, ?)",
                    (run_id, project_id, revision_id),
                )
                reserved = True
            except sqlite3.IntegrityError:
                connection.rollback()
                return {
                    "ok": False, "decision": "ABSTAIN",
                    "error_code": "RUN_ID_ALREADY_USED",
                }

        response = super()._admit(request_id, payload)
        if reserved and response.get("decision") != "ADMIT":
            with sqlite3.connect(self.ledger.path, timeout=5.0) as connection:
                connection.execute(
                    "DELETE FROM tessera_run_id_reservations WHERE run_id = ?",
                    (run_id,),
                )
        return response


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
    service = UniqueRunExternalAssuranceService(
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
