"""Tessera client for the process-isolated CAL external-assurance sidecar.

Tessera owns solver execution. This adapter sends an admission request before
solver dispatch, then submits the solver and independent-reference outputs to
CAL. It preserves CAL's disposition and fails closed on incomplete responses.
It does not import or reproduce the CAL kernel.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any, Mapping
import uuid


_OPERATION = "structural.reconcile"
_PROTOCOL = "cal.external-assurance/1"
_ADAPTER_ID = "tessera.openseespy"
_ADAPTER_VERSION = "0.3.0"
_VERIFIER_ID = "tessera.truss-independent-reconciliation"
_DECISIONS = {"PASS", "FAIL", "ABSTAIN"}
_HEX = set("0123456789abcdef")


def _json_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("CAL input floats must be finite")
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    raise TypeError(f"Unsupported CAL input value: {type(value).__name__}")


def _canonical_json(value: Any) -> str:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )


def _content_hash(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()


def _file_digest(path: Path) -> tuple[str, int]:
    raw = path.read_bytes()
    return hashlib.sha256(raw).hexdigest(), len(raw)


def _is_sha256(value: Any) -> bool:
    return (
        isinstance(value, str) and len(value) == 64
        and all(character in _HEX for character in value)
    )


def _valid_sequence(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _response_envelope(response: Any, request_id: str) -> bool:
    """Validate transport identity; operation success is checked by each caller."""
    return (
        isinstance(response, Mapping)
        and response.get("protocol") == _PROTOCOL
        and response.get("request_id") == request_id
    )


def _abstain(reason: str, **context: Any) -> dict[str, Any]:
    return {
        "status": "VERIFICATION_ABSTAINED",
        "cal_verdict": "ABSTAIN",
        "cal_reason": reason,
        "cal_ledger_valid": False,
        "cal_closure_valid": False,
        **context,
    }


class CALStructuralGate:
    """Two-phase CAL gate: durable admission before solver, verification after."""

    def __init__(
        self,
        ledger_path: str | Path,
        *,
        authorization_service: Any,
        principal_id: str,
        sidecar_timeout_seconds: float = 30.0,
    ) -> None:
        if not isinstance(principal_id, str) or not principal_id.strip():
            raise ValueError("principal_id must not be empty")
        grants = getattr(authorization_service, "grants", None)
        if not isinstance(grants, Mapping):
            raise TypeError("host AuthorizationService with a grants snapshot is required")
        self.ledger_path = Path(ledger_path).resolve()
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        self.principal_id = principal_id
        self.grants = dict(grants)
        self.timeout = float(sidecar_timeout_seconds)
        if not math.isfinite(self.timeout) or self.timeout <= 0:
            raise ValueError("sidecar timeout must be positive and finite")
        self.adapter_dir = Path(__file__).resolve().parent
        self.artifact_files = {
            "solver": self.adapter_dir / "opensees_truss.py",
            "verifier": self.adapter_dir / "cal_truss_verifier.py",
            "policy": self.adapter_dir / "cal_structural_policy.json",
            "configuration": self.adapter_dir / "cal_structural_integration.json",
        }
        for role, path in self.artifact_files.items():
            if not path.is_file() or path.is_symlink():
                raise FileNotFoundError(
                    f"CAL {role} artifact is missing or not a regular file: {path}"
                )

    def _grant_payload(self) -> list[dict[str, Any]]:
        return [
            {
                "principal_id": grant.principal_id,
                "operations": sorted(grant.operations),
                "scopes": sorted(grant.scopes),
            }
            for grant in sorted(self.grants.values(), key=lambda item: item.principal_id)
        ]

    def _request(self, request: dict[str, Any]) -> dict[str, Any]:
        config = {
            "ledger_path": str(self.ledger_path),
            "principal_id": self.principal_id,
            "grants": self._grant_payload(),
            "artifact_roots": [str(self.adapter_dir)],
            "verifier_sha256": _file_digest(self.artifact_files["verifier"])[0],
        }
        fd, config_name = tempfile.mkstemp(
            prefix="tessera-cal-sidecar-", suffix=".json", dir=self.ledger_path.parent
        )
        config_path = Path(config_name)
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(config, stream, sort_keys=True, separators=(",", ":"), allow_nan=False)
            completed = subprocess.run(
                [
                    sys.executable, "-m", "tessera_adapters.cal_sidecar_host",
                    str(config_path),
                ],
                input=_canonical_json(request) + "\n",
                text=True,
                capture_output=True,
                timeout=self.timeout,
                check=False,
            )
            if completed.returncode != 0 or completed.stderr.strip():
                return {
                    "ok": False, "decision": "ABSTAIN",
                    "error_code": "SIDECAR_PROCESS_FAILURE",
                }
            lines = completed.stdout.splitlines()
            if len(lines) != 1:
                return {
                    "ok": False, "decision": "ABSTAIN",
                    "error_code": "SIDECAR_PROTOCOL_FRAMING_ERROR",
                }
            response = json.loads(lines[0])
            if not _response_envelope(response, request["request_id"]):
                return {
                    "ok": False, "decision": "ABSTAIN",
                    "error_code": "SIDECAR_RESPONSE_IDENTITY_MISMATCH",
                }
            return dict(response)
        except (OSError, subprocess.TimeoutExpired, ValueError, TypeError):
            return {"ok": False, "decision": "ABSTAIN", "error_code": "SIDECAR_UNAVAILABLE"}
        finally:
            config_path.unlink(missing_ok=True)

    def _manifest_and_attestation(
        self, model_fingerprint: str
    ) -> tuple[dict[str, str], dict[str, Any]]:
        policy_hash, _ = _file_digest(self.artifact_files["policy"])
        verifier_hash, _ = _file_digest(self.artifact_files["verifier"])
        manifest = {
            "contract_version": "tessera-cal-sidecar-0.1",
            "task_version": "truss-reconciliation-0.3",
            "model_version": model_fingerprint,
            "software_version": "tessera-engineering-0.1.0",
            "policy_version": policy_hash,
            "verifier_version": verifier_hash,
        }
        manifest_hash = _content_hash(manifest)
        artifacts = []
        for role, path in sorted(self.artifact_files.items()):
            digest, size = _file_digest(path)
            artifacts.append({
                "role": role, "path": str(path.resolve()),
                "sha256": digest, "size_bytes": size,
            })
        attestation_payload = {
            "manifest_hash": manifest_hash,
            "artifacts": [
                {
                    "role": item["role"], "sha256": item["sha256"],
                    "size_bytes": item["size_bytes"],
                }
                for item in artifacts
            ],
        }
        return manifest, {
            "manifest_hash": manifest_hash,
            "attestation_hash": _content_hash(attestation_payload),
            "artifacts": artifacts,
        }

    def admit(
        self,
        *,
        project_id: str,
        revision_id: str,
        run_id: str,
        model_fingerprint: str,
        model: Mapping[str, Any],
        load_case: Mapping[str, Any],
        tolerances: Mapping[str, float],
    ) -> dict[str, Any]:
        task_id = f"{project_id}:{revision_id}:{run_id}:structural-reconciliation"
        try:
            inputs = _json_value({
                "model": model, "load_case": load_case, "tolerances": tolerances,
            })
            input_hash = _content_hash(inputs)
            if not all(isinstance(value, str) and value.strip() for value in (
                project_id, revision_id, run_id, model_fingerprint
            )):
                raise ValueError("project, revision, run and model identities are required")
            manifest, attestation = self._manifest_and_attestation(model_fingerprint)
        except (TypeError, ValueError, OSError) as exc:
            return _abstain(
                f"CAL admission input rejected: {type(exc).__name__}: {exc}",
                cal_task_id=task_id,
            )

        request = {
            "protocol": _PROTOCOL,
            "request_id": str(uuid.uuid4()),
            "operation": "admit_execution",
            "payload": {
                "schema_version": 1,
                "execution": {
                    "project_id": project_id, "revision_id": revision_id, "run_id": run_id,
                    "external_system": "OpenSeesPy", "adapter_id": _ADAPTER_ID,
                    "adapter_version": _ADAPTER_VERSION, "operation": _OPERATION,
                    "input": inputs, "input_hash": input_hash,
                    "model_fingerprint": model_fingerprint,
                },
                "cal_binding": {
                    "task": {
                        "task_id": task_id, "operation": _OPERATION,
                        "inputs": inputs, "input_hash": input_hash,
                    },
                    "version_manifest": manifest,
                    "artifact_attestation": attestation,
                },
                "verifier": {
                    "verifier_id": _VERIFIER_ID,
                    "verifier_version": manifest["verifier_version"],
                    "verifier_sha256": manifest["verifier_version"],
                },
            },
        }
        response = self._request(request)
        if not _response_envelope(response, request["request_id"]):
            return _abstain(
                response.get("error_code", "CAL admission response envelope invalid")
                if isinstance(response, Mapping) else "CAL admission response is not an object",
                cal_task_id=task_id,
            )

        if response.get("ok") is not True or response.get("decision") != "ADMIT":
            ledger = response.get("ledger", {})
            return {
                "status": "VERIFICATION_ABSTAINED",
                "cal_verdict": (
                    response.get("decision")
                    if response.get("decision") in {"REJECT", "ABSTAIN"}
                    else "ABSTAIN"
                ),
                "cal_reason": response.get(
                    "error_code", response.get("decision", "CAL admission rejected")
                ),
                "cal_task_id": task_id,
                "cal_manifest_hash": attestation["manifest_hash"],
                "cal_ledger_valid": ledger.get("integrity_valid") is True,
                "cal_ledger_head": ledger.get("event_hash"),
                "cal_closure_valid": False,
            }

        ledger = response.get("ledger")
        admission_id = response.get("admission_id")
        binding_hash = response.get("binding_hash")
        if (
            not isinstance(ledger, Mapping)
            or not _valid_sequence(ledger.get("sequence"))
            or not _is_sha256(ledger.get("event_hash"))
            or not isinstance(admission_id, str) or not admission_id
            or not _is_sha256(binding_hash)
        ):
            return _abstain(
                "CAL admission response omitted a valid admission, binding, or ledger reference",
                cal_task_id=task_id,
            )

        return {
            "status": "ADMITTED",
            "cal_verdict": "ADMIT",
            "cal_task_id": task_id,
            "cal_admission_id": admission_id,
            "cal_binding_hash": binding_hash,
            "cal_ledger_valid": True,
            "cal_ledger_head": ledger["event_hash"],
            "cal_manifest_hash": attestation["manifest_hash"],
            "project_id": project_id,
            "revision_id": revision_id,
            "run_id": run_id,
            "operation": _OPERATION,
            "input_hash": input_hash,
            "model_fingerprint": model_fingerprint,
            "external_system": "OpenSeesPy",
            "adapter_id": _ADAPTER_ID,
            "adapter_version": _ADAPTER_VERSION,
        }

    def verify(
        self,
        *,
        admission: Mapping[str, Any],
        solver_result: Mapping[str, Any],
        reference_result: Mapping[str, Any],
        tolerances: Mapping[str, float],
        solver_succeeded: bool = True,
    ) -> dict[str, Any]:
        required_identity = (
            "cal_admission_id", "cal_binding_hash", "project_id", "revision_id",
            "run_id", "operation", "input_hash", "model_fingerprint",
            "external_system", "adapter_id", "adapter_version",
        )
        if not isinstance(admission, Mapping) or any(
            not admission.get(key) for key in required_identity
        ):
            return _abstain("CAL admission context is incomplete")

        try:
            output = _json_value({
                "solver_result": solver_result,
                "reference_result": reference_result,
                "tolerances": tolerances,
            })
            result_hash = _content_hash(output)
        except (TypeError, ValueError) as exc:
            return _abstain(
                f"CAL verification input rejected: {type(exc).__name__}: {exc}",
                cal_task_id=admission.get("cal_task_id"),
                cal_run_id=admission.get("cal_admission_id"),
            )

        request = {
            "protocol": _PROTOCOL,
            "request_id": str(uuid.uuid4()),
            "operation": "verify_external_result",
            "payload": {
                "schema_version": 1,
                "admission_id": admission["cal_admission_id"],
                "binding_hash": admission["cal_binding_hash"],
                "execution_result": {
                    "project_id": admission["project_id"],
                    "revision_id": admission["revision_id"],
                    "run_id": admission["run_id"],
                    "external_system": admission["external_system"],
                    "adapter_id": admission["adapter_id"],
                    "adapter_version": admission["adapter_version"],
                    "operation": admission["operation"],
                    "input_hash": admission["input_hash"],
                    "model_fingerprint": admission["model_fingerprint"],
                    "status": "SUCCEEDED" if solver_succeeded else "FAILED",
                    "return_code": 0 if solver_succeeded else 1,
                    "output": output,
                    "result_payload_sha256": result_hash,
                    "adapter_diagnostics_sha256": _content_hash({}),
                },
            },
        }
        response = self._request(request)
        if not _response_envelope(response, request["request_id"]):
            return _abstain(
                response.get("error_code", "CAL verification response envelope invalid")
                if isinstance(response, Mapping) else "CAL verification response is not an object",
                cal_task_id=admission.get("cal_task_id"),
                cal_run_id=admission.get("cal_admission_id"),
            )
        if response.get("ok") is not True:
            return _abstain(
                response.get(
                    "error_code", response.get("decision", "CAL verification rejected request")
                ),
                cal_task_id=admission.get("cal_task_id"),
                cal_run_id=admission.get("cal_admission_id"),
                cal_binding_hash=admission.get("cal_binding_hash"),
            )

        decision = response.get("decision")
        ledger = response.get("ledger")
        verdict = response.get("verdict")
        if (
            decision not in _DECISIONS
            or response.get("admission_id") != admission["cal_admission_id"]
            or response.get("binding_hash") != admission["cal_binding_hash"]
            or not _is_sha256(response.get("result_hash"))
            or not isinstance(verdict, Mapping)
            or verdict.get("verifier_id") != _VERIFIER_ID
            or verdict.get("verdict") != decision
            or not isinstance(verdict.get("reason"), str)
            or not isinstance(verdict.get("evidence"), Mapping)
            or not isinstance(ledger, Mapping)
            or ledger.get("closure_valid") is not True
            or not _valid_sequence(ledger.get("sequence"))
            or not _is_sha256(ledger.get("event_hash"))
        ):
            return _abstain(
                "CAL verification response failed disposition, verifier, binding, or closure validation",
                cal_task_id=admission.get("cal_task_id"),
                cal_run_id=admission.get("cal_admission_id"),
                cal_binding_hash=admission.get("cal_binding_hash"),
            )

        evidence = verdict["evidence"]
        status = {
            "PASS": "VERIFICATION_PASSED",
            "FAIL": "VERIFICATION_FAILED",
            "ABSTAIN": "VERIFICATION_ABSTAINED",
        }[decision]
        return {
            "status": status,
            "method": verdict["verifier_id"],
            "cal_verdict": decision,
            "cal_reason": verdict["reason"],
            "cal_task_id": admission.get("cal_task_id"),
            "cal_run_id": admission.get("cal_admission_id"),
            "cal_binding_hash": admission.get("cal_binding_hash"),
            "cal_result_hash": response["result_hash"],
            "cal_ledger_head": ledger["event_hash"],
            "cal_ledger_valid": True,
            "cal_closure_valid": True,
            "checks": dict(evidence.get("checks", {})),
            "max_errors": dict(evidence.get("max_errors", {})),
            "tolerances": dict(evidence.get("tolerances", tolerances)),
        }

    def close(self) -> None:
        """No persistent CAL process or ledger handle is held by the Tessera client."""
        return None
