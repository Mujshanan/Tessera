"""Bridge Tessera's structural reconciliation into the separate CAL kernel.

This adapter uses CAL's version-bound authorization, artifact/runtime attestation,
CALEngine verifier boundary and append-only EvidenceLedger. It does not turn the
service principal into a human identity or provide professional approval.
"""
from __future__ import annotations

from hashlib import sha256
import math
from pathlib import Path
from typing import Any, Mapping

from cal import (
    ArtifactAttestation,
    AuthorizationService,
    CALEngine,
    EvidenceLedger,
    ExecutionStatus,
    RegistryExecutor,
    TaskSpec,
    Verdict,
    VerificationResult,
    VersionManifest,
)

from tessera_core.assurance import verify_structural_results


_OPERATION = "structural.reconcile"
_SCOPE = "execute"


def _json_value(value: Any) -> Any:
    """Convert solver mappings/tuples to CAL's strict JSON value contract."""
    if isinstance(value, Mapping):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("CAL input floats must be finite")
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    raise TypeError(f"Unsupported CAL input value: {type(value).__name__}")


def _file_sha256(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


class _TrussVerifier:
    verifier_id = "tessera.truss-independent-reconciliation"

    def verify(self, task: TaskSpec, output: Mapping[str, Any]) -> VerificationResult:
        try:
            result = verify_structural_results(
                output["solver_result"],
                output["reference_result"],
                displacement_tolerance_m=output["tolerances"]["displacement_m"],
                reaction_tolerance_N=output["tolerances"]["reaction_N"],
                axial_force_tolerance_N=output["tolerances"]["axial_force_N"],
            )
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            return VerificationResult(
                verdict=Verdict.ABSTAIN,
                verifier_id=self.verifier_id,
                reason=f"Required structural verification input is invalid: {type(exc).__name__}: {exc}",
                evidence={"task_input_hash": task.input_hash},
            )
        verdict = (
            Verdict.PASS
            if result["status"] == "VERIFICATION_PASSED"
            else Verdict.FAIL
        )
        return VerificationResult(
            verdict=verdict,
            verifier_id=self.verifier_id,
            reason=(
                "Independent OpenSeesPy/direct-stiffness reconciliation passed."
                if verdict is Verdict.PASS
                else "Independent structural result reconciliation failed."
            ),
            evidence=result,
        )


class CALStructuralGate:
    """Run each Tessera truss reconciliation through CAL and persist its evidence."""

    def __init__(
        self,
        ledger_path: str | Path,
        *,
        authorization_service: AuthorizationService,
        principal_id: str,
    ) -> None:
        if not principal_id.strip():
            raise ValueError("principal_id must not be empty")
        if not isinstance(authorization_service, AuthorizationService):
            raise TypeError("authorization_service must be supplied by the host")
        self.ledger = EvidenceLedger(ledger_path)
        self.principal_id = principal_id
        self.authorization = authorization_service
        self.executor = RegistryExecutor(handlers={_OPERATION: lambda inputs: dict(inputs)})
        self.verifier = _TrussVerifier()
        self.engine = CALEngine(self.executor, self.ledger)
        adapter_dir = Path(__file__).resolve().parent
        core_dir = adapter_dir.parent / "tessera_core"
        self.artifact_files = {
            "solver": adapter_dir / "opensees_truss.py",
            "verifier": core_dir / "assurance.py",
            "policy": adapter_dir / "cal_structural_policy.json",
            "configuration": adapter_dir / "cal_structural_integration.json",
        }
        for role, path in self.artifact_files.items():
            if not path.is_file() or path.is_symlink():
                self.ledger.close()
                raise FileNotFoundError(f"CAL {role} artifact is missing or not a regular file: {path}")

    def evaluate(
        self,
        *,
        project_id: str,
        revision_id: str,
        run_id: str,
        model_fingerprint: str,
        solver_result: Mapping[str, Any],
        reference_result: Mapping[str, Any],
        tolerances: Mapping[str, float],
    ) -> dict[str, Any]:
        if not all(isinstance(value, str) and value.strip() for value in (
            project_id, revision_id, run_id, model_fingerprint
        )):
            raise ValueError("project, revision, run and model identities are required")
        task_id = f"{project_id}:{revision_id}:{run_id}:structural-reconciliation"
        try:
            inputs = _json_value({
                "project_id": project_id,
                "revision_id": revision_id,
                "tessera_run_id": run_id,
                "model_fingerprint": model_fingerprint,
                "solver_result": solver_result,
                "reference_result": reference_result,
                "tolerances": tolerances,
            })
            task = TaskSpec(task_id=task_id, operation=_OPERATION, inputs=inputs)
        except (TypeError, ValueError) as exc:
            self.ledger.append(
                event_type="cal.input.abstained",
                aggregate_id=task_id,
                payload={
                    "project_id": project_id,
                    "revision_id": revision_id,
                    "tessera_run_id": run_id,
                    "reason": f"CAL task input rejected: {type(exc).__name__}: {exc}",
                },
            )
            ledger_integrity = self.ledger.verify()
            return {
                "status": "VERIFICATION_ABSTAINED",
                "cal_verdict": Verdict.ABSTAIN.value,
                "cal_reason": f"CAL task input rejected: {type(exc).__name__}: {exc}",
                "cal_task_id": task_id,
                "cal_ledger_valid": ledger_integrity.valid,
                "cal_ledger_head": ledger_integrity.last_hash,
                "cal_ledger_event_count": ledger_integrity.event_count,
                "cal_closure_valid": False,
            }
        policy_hash = _file_sha256(self.artifact_files["policy"])
        verifier_hash = _file_sha256(self.artifact_files["verifier"])
        manifest = VersionManifest(
            contract_version="tessera-cal-bridge-0.1",
            task_version="truss-reconciliation-0.1",
            model_version=model_fingerprint,
            software_version="tessera-engineering-0.1.0",
            policy_version=policy_hash,
            verifier_version=verifier_hash,
        )
        attestation = ArtifactAttestation.create(manifest, self.artifact_files)
        authorization_event = self.authorization.authorize(
            task_id=task.task_id,
            operation=task.operation,
            input_hash=task.input_hash,
            manifest=manifest,
            principal_id=self.principal_id,
            action="execute",
            scope=_SCOPE,
        )
        if not authorization_event.authorized:
            self.ledger.append_authorization_event(authorization_event)
            ledger_integrity = self.ledger.verify()
            return {
                "status": "VERIFICATION_ABSTAINED",
                "cal_verdict": Verdict.ABSTAIN.value,
                "cal_reason": authorization_event.reason,
                "cal_task_id": task_id,
                "cal_manifest_hash": manifest.manifest_hash,
                "cal_ledger_valid": ledger_integrity.valid,
                "cal_ledger_head": ledger_integrity.last_hash,
                "cal_ledger_event_count": ledger_integrity.event_count,
                "cal_closure_valid": False,
            }
        record = self.engine.run(
            task,
            self.verifier,
            version_manifest=manifest,
            authorization_event=authorization_event,
            artifact_attestation=attestation,
        )
        completion = [
            event for event in self.ledger.replay(aggregate_id=task_id)
            if event.event_type == "cal.run.completed"
        ]
        if not completion:
            return {
                "status": "VERIFICATION_ABSTAINED",
                "reason": "CAL run completion event is missing.",
                "cal_verdict": Verdict.ABSTAIN.value,
                "cal_reason": "CAL run completion event is missing.",
                "cal_task_id": task_id,
                "cal_closure_valid": False,
            }
        cal_run_id = completion[-1].payload.get("run_id")
        closure = self.ledger.verify_run_closure(cal_run_id)
        ledger_integrity = self.ledger.verify()
        verdict = record.verification.verdict
        valid = (
            record.execution.status is ExecutionStatus.SUCCEEDED
            and verdict is Verdict.PASS
            and closure.valid
            and ledger_integrity.valid
        )
        status = (
            "VERIFICATION_PASSED" if valid
            else "VERIFICATION_ABSTAINED"
            if not closure.valid or not ledger_integrity.valid
            or record.execution.status is not ExecutionStatus.SUCCEEDED
            or verdict is Verdict.ABSTAIN
            else "VERIFICATION_FAILED"
        )
        reason = record.verification.reason
        if not closure.valid or not ledger_integrity.valid:
            reason = "CAL evidence ledger or run closure failed verification."
        elif record.execution.status is not ExecutionStatus.SUCCEEDED:
            reason = "CAL execution failed; verification cannot be accepted."
        return {
            "status": status,
            "method": record.verification.verifier_id,
            "cal_verdict": verdict.value,
            "cal_reason": reason,
            "cal_task_id": task_id,
            "cal_run_id": cal_run_id,
            "cal_input_hash": record.input_hash,
            "cal_output_hash": record.output_hash,
            "cal_manifest_hash": manifest.manifest_hash,
            "cal_artifact_attestation_hash": attestation.attestation_hash,
            "cal_ledger_head": ledger_integrity.last_hash,
            "cal_ledger_event_count": ledger_integrity.event_count,
            "cal_ledger_valid": ledger_integrity.valid,
            "cal_closure_valid": closure.valid,
            "cal_closure_errors": list(closure.errors),
            "checks": dict(record.verification.evidence.get("checks", {})),
            "max_errors": dict(record.verification.evidence.get("max_errors", {})),
            "tolerances": dict(record.verification.evidence.get("tolerances", {})),
        }

    def close(self) -> None:
        self.ledger.close()
