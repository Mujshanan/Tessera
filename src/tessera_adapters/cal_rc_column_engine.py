"""Process-isolated CAL gate for RC-column nominal-cloud parity only."""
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

from cal import TaskSpec
from tessera_adapters.cal_engine import _canonical_json, _content_hash, _file_digest, _json_value

_OPERATION = "rc_column.nominal_cloud.reconcile"
_VERIFIER = "tessera.rc-column.nominal-cloud-independent-parity"
_PHI_OPERATION = "rc_column.pointwise_phi.reconcile"
_PHI_VERIFIER = "tessera.rc-column.pointwise-phi-independent-parity"
_UNIT_VERIFIER = "tessera.rc-column.slenderness-unit-boundary"
_SLENDERNESS_OPERATION = "rc_column.slenderness.screen.reconcile"
_SLENDERNESS_VERIFIER = "tessera.rc-column.slenderness-screen-independent-parity"
_ADAPTER_ID = "tessera.rc-column-nominal-cloud"
_ADAPTER_VERSION = "0.1.0"


class CALRCColumnNominalGate:
    """Two-phase CAL admission and verification for a bounded nominal-cloud task."""

    def __init__(self, ledger_path, *, authorization_service: Any, principal_id: str,
                 sidecar_timeout_seconds: float = 30.0) -> None:
        grants = getattr(authorization_service, "grants", None)
        if not isinstance(grants, Mapping):
            raise TypeError("host AuthorizationService with a grants snapshot is required")
        if not isinstance(principal_id, str) or not principal_id.strip():
            raise ValueError("principal_id must not be empty")
        self.ledger_path = Path(ledger_path).resolve()
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        self.principal_id = principal_id
        self.grants = dict(grants)
        self.timeout = float(sidecar_timeout_seconds)
        if not math.isfinite(self.timeout) or self.timeout <= 0:
            raise ValueError("sidecar timeout must be positive and finite")
        self.adapter_dir = Path(__file__).resolve().parent
        core_dir = self.adapter_dir.parent / "tessera_core"
        # CAL-010's artifact attestation contract is intentionally exactly four roles.
        self.artifact_files = {
            "solver": core_dir / "aci318_interaction.py",
            "verifier": self.adapter_dir / "cal_aci318_column_verifier.py",
            "policy": self.adapter_dir / "cal_rc_column_policy.json",
            "configuration": self.adapter_dir / "cal_rc_column_integration.json",
        }
        # Additional local code dependencies are bound into VersionManifest.software_version.
        # The same fingerprint is rechecked before verification, so mid-run code changes
        # cannot silently reuse an admission created under a different execution basis.
        import cal
        import cal.attestation
        import cal.contracts
        import cal.external_assurance
        import cal.governance
        import cal.ledger

        self.dependency_files = {
            # Recheck the four CAL-attested roles at verification time as well.
            "solver": self.artifact_files["solver"],
            "verifier": self.artifact_files["verifier"],
            "policy": self.artifact_files["policy"],
            "configuration": self.artifact_files["configuration"],
            # Tessera's complete local execution/verification chain.
            "section_kernel": core_dir / "aci318_section.py",
            "design_input_contract": core_dir / "rc_column.py",
            "precheck_engine": core_dir / "rc_column_precheck.py",
            "precheck_reference": core_dir / "rc_column_precheck_verifier.py",
            "geometric_slenderness_engine": core_dir / "rc_column_slenderness.py",
            "geometric_slenderness_reference": core_dir / "rc_column_slenderness_verifier.py",
            "slenderness_unit_contract": core_dir / "rc_column_slenderness_units.py",
            "slenderness_unit_cal_verifier": self.adapter_dir / "cal_rc_column_slenderness_unit_verifier.py",
            "slenderness_unit_workflow": self.adapter_dir / "rc_column_slenderness_unit_workflow.py",
            "slenderness_screen_engine": core_dir / "rc_column_slenderness_screen.py",
            "slenderness_screen_reference": core_dir / "rc_column_slenderness_screen_verifier.py",
            "slenderness_screen_workflow": self.adapter_dir / "rc_column_slenderness_screen_workflow.py",
            "slenderness_screen_cal_verifier": self.adapter_dir / "cal_rc_column_slenderness_screen_verifier.py",
            "independent_reference": core_dir / "aci318_section_verifier.py",
            # Pointwise candidate-phi chain and independent evidence verifier.
            "balanced_phi_inputs": core_dir / "aci318_balanced.py",
            "table_phi_candidate": core_dir / "aci318_table_phi.py",
            "axial_phi_cap_candidate": core_dir / "aci318_phi.py",
            "pointwise_phi_composition": core_dir / "aci318_design_phi.py",
            "pointwise_phi_independent_evidence": core_dir / "aci318_phi_evidence.py",
            "pointwise_phi_cal_verifier": self.adapter_dir / "cal_aci318_phi_verifier.py",
            "gate_adapter": self.adapter_dir / "cal_rc_column_engine.py",
            "workflow_orchestrator": self.adapter_dir / "rc_column_workflow.py",
            "shared_cal_adapter": self.adapter_dir / "cal_engine.py",
            "sidecar_host": self.adapter_dir / "cal_sidecar_host.py",
            # Actual installed CAL protocol and attestation implementation.
            "cal_package": Path(cal.__file__),
            "cal_attestation": Path(cal.attestation.__file__),
            "cal_contracts": Path(cal.contracts.__file__),
            "cal_external_assurance": Path(cal.external_assurance.__file__),
            "cal_governance": Path(cal.governance.__file__),
            "cal_ledger": Path(cal.ledger.__file__),
            "dependency_manifest": self.adapter_dir.parent.parent / "pyproject.toml",
        }
        for role, path in {**self.artifact_files, **self.dependency_files}.items():
            if not path.is_file() or path.is_symlink():
                raise FileNotFoundError(f"CAL RC-column {role} artifact unavailable: {path}")

    def _grant_payload(self):
        return [{"principal_id": g.principal_id, "operations": sorted(g.operations),
                 "scopes": sorted(g.scopes)}
                for g in sorted(self.grants.values(), key=lambda item: item.principal_id)]

    def _request(self, request: dict[str, Any]) -> dict[str, Any]:
        hashes = {}
        for verifier_id, path in (
            ("tessera.truss-independent-reconciliation", self.adapter_dir / "cal_truss_verifier.py"),
            (_VERIFIER, self.artifact_files["verifier"]),
            (_PHI_VERIFIER, self.adapter_dir / "cal_aci318_phi_verifier.py"),
            (_UNIT_VERIFIER, self.adapter_dir / "cal_rc_column_slenderness_unit_verifier.py"),
            (_SLENDERNESS_VERIFIER, self.adapter_dir / "cal_rc_column_slenderness_screen_verifier.py"),
        ):
            hashes[verifier_id] = _file_digest(path)[0]
        config = {
            "ledger_path": str(self.ledger_path), "principal_id": self.principal_id,
            "grants": self._grant_payload(), "artifact_roots": [str(self.adapter_dir.parent)],
            "verifier_sha256_by_id": hashes,
        }
        fd, name = tempfile.mkstemp(prefix="tessera-cal-rc-", suffix=".json",
                                    dir=self.ledger_path.parent)
        config_path = Path(name)
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(config, stream, sort_keys=True, separators=(",", ":"), allow_nan=False)
            completed = subprocess.run(
                [sys.executable, "-m", "tessera_adapters.cal_sidecar_host", str(config_path)],
                input=_canonical_json(request) + "\n", text=True, capture_output=True,
                timeout=self.timeout, check=False,
            )
            if completed.returncode != 0 or completed.stderr.strip():
                return {"ok": False, "decision": "ABSTAIN", "error_code": "SIDECAR_PROCESS_FAILURE"}
            lines = completed.stdout.splitlines()
            if len(lines) != 1:
                return {"ok": False, "decision": "ABSTAIN", "error_code": "SIDECAR_PROTOCOL_FRAMING_ERROR"}
            response = json.loads(lines[0])
            if response.get("protocol") != "cal.external-assurance/1" or response.get("request_id") != request["request_id"]:
                return {"ok": False, "decision": "ABSTAIN", "error_code": "SIDECAR_RESPONSE_IDENTITY_MISMATCH"}
            return response
        except (OSError, subprocess.TimeoutExpired, ValueError, TypeError):
            return {"ok": False, "decision": "ABSTAIN", "error_code": "SIDECAR_UNAVAILABLE"}
        finally:
            config_path.unlink(missing_ok=True)

    def admit(self, *, project_id: str, revision_id: str, run_id: str,
              design: Mapping[str, Any], parameters: Mapping[str, Any],
              grid: Mapping[str, Any], absolute_tolerance: float = 1e-8,
              relative_tolerance: float = 1e-9, operation: str = _OPERATION,
              verifier_id: str = _VERIFIER, task_suffix: str = "rc-column-nominal-cloud",
              extra_inputs: Mapping[str, Any] | None = None) -> dict[str, Any]:
        task_id = f"{project_id}:{revision_id}:{run_id}:{task_suffix}"
        try:
            if operation == _OPERATION and task_suffix != "rc-column-slenderness-unit-boundary":
                supplied_extra = dict(extra_inputs or {})
                required_cc001_evidence = {
                    "precheck_result", "precheck_reference", "effective_length_evidence",
                    "geometric_slenderness", "geometric_slenderness_reference",
                }
                if not required_cc001_evidence.issubset(supplied_extra):
                    raise ValueError("CC-001 nominal-cloud admission requires independent precheck and geometric slenderness evidence")
            if verifier_id == _UNIT_VERIFIER and "axis_input" not in dict(extra_inputs or {}):
                raise ValueError("unit-boundary admission requires axis_input")
            inputs = _json_value({
                "design": design, "parameters": parameters, "grid": grid,
                "absolute_tolerance": absolute_tolerance,
                "relative_tolerance": relative_tolerance,
                **dict(extra_inputs or {}),
            })
            if any(not isinstance(x, str) or not x.strip() for x in (project_id, revision_id, run_id)):
                raise ValueError("project, revision and run identities are required")
            if (not math.isfinite(float(absolute_tolerance)) or absolute_tolerance < 0
                    or not math.isfinite(float(relative_tolerance)) or relative_tolerance < 0):
                raise ValueError("tolerances must be finite and non-negative")
            input_hash = _content_hash(inputs)
            policy_hash = _file_digest(self.artifact_files["policy"])[0]
            verifier_path = ({_PHI_VERIFIER: self.adapter_dir / "cal_aci318_phi_verifier.py", _UNIT_VERIFIER: self.adapter_dir / "cal_rc_column_slenderness_unit_verifier.py", _SLENDERNESS_VERIFIER: self.adapter_dir / "cal_rc_column_slenderness_screen_verifier.py"}.get(verifier_id, self.artifact_files["verifier"]))
            verifier_hash = _file_digest(verifier_path)[0]
            dependency_hashes = {
                role: _file_digest(path)[0]
                for role, path in sorted(self.dependency_files.items())
            }
            dependency_fingerprint = _content_hash(dependency_hashes)
            manifest = {
                "contract_version": "tessera-cal-rc-column-0.1",
                "task_version": task_suffix + "-0.1",
                "model_version": _content_hash(design),
                "software_version": dependency_fingerprint,
                "policy_version": policy_hash, "verifier_version": verifier_hash,
            }
            manifest_hash = _content_hash(manifest)
            attested_files = dict(self.artifact_files)
            if verifier_id == _PHI_VERIFIER:
                attested_files["verifier"] = self.adapter_dir / "cal_aci318_phi_verifier.py"
            elif verifier_id == _UNIT_VERIFIER:
                attested_files["verifier"] = self.adapter_dir / "cal_rc_column_slenderness_unit_verifier.py"
            elif verifier_id == _SLENDERNESS_VERIFIER:
                attested_files["verifier"] = self.adapter_dir / "cal_rc_column_slenderness_screen_verifier.py"
                attested_files["solver"] = self.adapter_dir.parent / "tessera_core" / "rc_column_slenderness_screen.py"
            descriptors = []
            for role, path in sorted(attested_files.items()):
                digest, size = _file_digest(path)
                descriptors.append({"role": role, "path": str(path.resolve()),
                                    "sha256": digest, "size_bytes": size})
            attestation_payload = {
                "manifest_hash": manifest_hash,
                "artifacts": [{"role": x["role"], "sha256": x["sha256"],
                               "size_bytes": x["size_bytes"]} for x in descriptors],
            }
            attestation_hash = _content_hash(attestation_payload)
            task = TaskSpec(task_id, operation, inputs)
            if task.input_hash != input_hash:
                raise ValueError("CAL task input hash mismatch")
        except (TypeError, ValueError, OverflowError) as exc:
            return {"status": "VERIFICATION_ABSTAINED", "cal_verdict": "ABSTAIN",
                    "cal_reason": f"RC-column admission rejected: {type(exc).__name__}: {exc}"}
        request = {
            "protocol": "cal.external-assurance/1", "request_id": str(uuid.uuid4()),
            "operation": "admit_execution",
            "payload": {
                "schema_version": 1,
                "execution": {
                    "project_id": project_id, "revision_id": revision_id, "run_id": run_id,
                    "external_system": "Tessera", "adapter_id": _ADAPTER_ID,
                    "adapter_version": _ADAPTER_VERSION, "operation": operation,
                    "input": inputs, "input_hash": input_hash,
                    "model_fingerprint": _content_hash(design),
                },
                "cal_binding": {
                    "task": {"task_id": task_id, "operation": operation,
                             "inputs": inputs, "input_hash": input_hash},
                    "version_manifest": manifest,
                    "artifact_attestation": {
                        "manifest_hash": manifest_hash, "attestation_hash": attestation_hash,
                        "artifacts": descriptors,
                    },
                },
                "verifier": {"verifier_id": verifier_id,
                             "verifier_version": verifier_hash,
                             "verifier_sha256": verifier_hash},
            },
        }
        response = self._request(request)
        if response.get("decision") != "ADMIT":
            return {"status": "VERIFICATION_ABSTAINED", "cal_verdict": "ABSTAIN",
                    "cal_reason": response.get("error_code", response.get("decision")),
                    "cal_ledger_valid": response.get("ledger", {}).get("integrity_valid", False)}
        return {"status": "ADMITTED", "cal_verdict": "ADMIT",
                "cal_task_id": task_id, "cal_admission_id": response["admission_id"],
                "cal_binding_hash": response["binding_hash"], "run_id": run_id,
                "cal_dependency_fingerprint": dependency_fingerprint,
                "task_suffix": task_suffix, "operation": operation, "verifier_id": verifier_id,
                "cal_ledger_valid": True}

    def verify(self, *, admission: Mapping[str, Any], nominal_cloud: Mapping[str, Any] | None = None,
               solver_succeeded: bool = True, result_key: str = "nominal_cloud",
               result_payload: Mapping[str, Any] | None = None) -> dict[str, Any]:
        current_dependency_fingerprint = _content_hash({
            role: _file_digest(path)[0]
            for role, path in sorted(self.dependency_files.items())
        })
        if current_dependency_fingerprint != admission.get("cal_dependency_fingerprint"):
            return {
                "status": "VERIFICATION_ABSTAINED",
                "cal_verdict": "ABSTAIN",
                "cal_reason": "RC-column execution dependency fingerprint changed after admission",
                "cal_task_id": admission.get("cal_task_id"),
                "cal_binding_hash": admission.get("cal_binding_hash"),
                "cal_ledger_valid": False,
                "cal_closure_valid": False,
                "calculation_status": ("CANDIDATE_NOT_CODE_APPROVED" if admission.get("task_suffix") == "rc-column-pointwise-phi" else "NOMINAL_ONLY_NOT_CODE_APPROVED"),
                "aci_code_compliance": "NOT_ASSESSED",
                "engineer_approval": "REQUIRED",
            }
        output = _json_value(dict(result_payload) if result_payload is not None else {result_key: nominal_cloud})
        request = {
            "protocol": "cal.external-assurance/1", "request_id": str(uuid.uuid4()),
            "operation": "verify_external_result",
            "payload": {
                "schema_version": 1, "admission_id": admission["cal_admission_id"],
                "binding_hash": admission["cal_binding_hash"],
                "execution_result": {
                    "external_system": "Tessera", "adapter_id": _ADAPTER_ID,
                    "run_id": admission["run_id"],
                    "status": "SUCCEEDED" if solver_succeeded else "FAILED",
                    "return_code": 0 if solver_succeeded else 1,
                    "output": output, "result_payload_sha256": _content_hash(output),
                    "adapter_diagnostics_sha256": _content_hash({}),
                },
            },
        }
        response = self._request(request)
        decision = response.get("decision", "ABSTAIN")
        ledger = response.get("ledger", {})
        verdict = response.get("verdict", {})
        return {
            "status": {"PASS": "VERIFICATION_PASSED", "FAIL": "VERIFICATION_FAILED",
                       "ABSTAIN": "VERIFICATION_ABSTAINED"}.get(decision, "VERIFICATION_ABSTAINED"),
            "cal_verdict": decision, "cal_reason": verdict.get("reason", response.get("error_code")),
            "cal_task_id": admission.get("cal_task_id"),
            "cal_binding_hash": admission.get("cal_binding_hash"),
            "cal_ledger_valid": ledger.get("closure_valid", ledger.get("integrity_valid", False)),
            "cal_closure_valid": ledger.get("closure_valid", False),
            "evidence": verdict.get("evidence", {}),
            "calculation_status": ("CANDIDATE_NOT_CODE_APPROVED" if admission.get("task_suffix") == "rc-column-pointwise-phi" else "NOMINAL_ONLY_NOT_CODE_APPROVED"),
            "aci_code_compliance": "NOT_ASSESSED",
            "engineer_approval": "REQUIRED",
        }

    def close(self) -> None:
        return None
