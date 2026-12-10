"""CAL-governed execution of a supported IFC-derived Structural IR truss.

Admission is persisted before solver dispatch. The source IFC hash, canonical
Structural IR hash, translated analysis model, load case and tolerances are
bound into the CAL admission input. A solver failure is reported to CAL and
cannot produce evidence PASS. CAL closure is required independently of the
numerical verdict. Engineer approval remains a separate downstream action.
"""
from __future__ import annotations

import hashlib
import importlib.metadata
import json
import math
import platform
import sys
from pathlib import Path
from typing import Any, Callable, Mapping

from tessera_adapters.opensees_truss import direct_stiffness, run_opensees
from tessera_core.structural_ir import StructuralIR
from tessera_ifc.opensees_truss import to_opensees_2d_truss


DEFAULT_TOLERANCES = {
    "displacement_m": 1e-10,
    "reaction_N": 1e-5,
    "axial_force_N": 1e-5,
}


def _canonical_hash(value: Any) -> str:
    payload = json.dumps(
        value, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False, allow_nan=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _implementation_hashes() -> dict[str, str]:
    """Hash the code that interprets IFC, builds IR and maps it to the solver."""
    root = Path(__file__).resolve().parents[1]
    paths = {
        "ifc_reader": root / "tessera_ifc" / "reader.py",
        "ir_converter": root / "tessera_ifc" / "structural_ir.py",
        "ir_contract": root / "tessera_core" / "structural_ir.py",
        "ir_solver_adapter": root / "tessera_ifc" / "opensees_truss.py",
        "cal_orchestrator": Path(__file__).resolve(),
        "solver_adapter": root / "tessera_adapters" / "opensees_truss.py",
        # CAL's client, child-process bootstrap, verifier and policy are part
        # of the trusted execution path and must be covered by the same
        # authorization binding as the IFC and solver adapters.
        "cal_sidecar_client": root / "tessera_adapters" / "cal_engine.py",
        "cal_sidecar_host": root / "tessera_adapters" / "cal_sidecar_host.py",
        "cal_verifier": root / "tessera_adapters" / "cal_truss_verifier.py",
        "cal_policy": root / "tessera_adapters" / "cal_structural_policy.json",
        "cal_configuration": root / "tessera_adapters" / "cal_structural_integration.json",
        "oidc_authorization": root / "tessera_adapters" / "oidc_authorization.py",
        "execution_authorization_broker": root / "tessera_adapters" / "execution_authorization_broker.py",
    }
    result = {}
    for role, path in sorted(paths.items()):
        if not path.is_file() or path.is_symlink():
            raise FileNotFoundError(f"Implementation artifact unavailable: {role}")
        result[role] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result



def _runtime_environment() -> dict[str, Any]:
    """Return a deterministic description of the runtime affecting this run.

    Missing optional distributions are recorded explicitly rather than silently
    omitted. This is provenance, not remote attestation of the host.
    """
    distributions = (
        "openseespy",
        "numpy",
        "scipy",
        "ifcopenshell",
        "cal-certified-automation-loop",
        "PyJWT",
        "cryptography",
    )
    versions: dict[str, str | None] = {}
    for name in distributions:
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    return {
        "python_implementation": platform.python_implementation(),
        "python_version": sys.version,
        "platform_system": platform.system(),
        "platform_release": platform.release(),
        "platform_machine": platform.machine(),
        "libc": list(platform.libc_ver()),
        "distributions": versions,
    }


def _abstained(reason: str, *, admission: Mapping[str, Any] | None = None) -> dict[str, Any]:
    return {
        "status": "VERIFICATION_ABSTAINED",
        "cal_verdict": "ABSTAIN",
        "cal_reason": reason,
        "cal_closure_valid": False,
        "cal_ledger_valid": False,
        "admission": dict(admission or {}),
        "solver_dispatched": False,
        "approval_status": "AWAITING_ENGINEER",
        "release_status": "BLOCKED",
    }


def execute_ifc_ir_with_cal(
    ir: StructuralIR,
    *,
    cal_gate: Any,
    revision_id: str,
    run_id: str,
    execution_authorization_verifier: Callable[..., Mapping[str, Any]] | None = None,
    tolerances: Mapping[str, float] | None = None,
) -> dict[str, Any]:
    """Admit, execute, independently verify and close one IFC-derived IR run.

    A scoped, identity-bound execution authorization is checked before CAL
    admission. Final engineering/design release approval remains a separate
    downstream decision. This is not a generic solver dispatcher.
    """
    if not isinstance(ir, StructuralIR):
        raise TypeError("ir must be a validated StructuralIR")
    if cal_gate is None:
        return _abstained("CAL_GATE_REQUIRED")
    if not isinstance(revision_id, str) or not revision_id.strip():
        return _abstained("PROJECT_REVISION_REQUIRED")
    if not isinstance(run_id, str) or not run_id.strip():
        return _abstained("UNIQUE_RUN_ID_REQUIRED")
    if not callable(execution_authorization_verifier):
        return _abstained("EXECUTION_AUTHORIZATION_VERIFIER_REQUIRED")

    selected_tolerances = dict(DEFAULT_TOLERANCES if tolerances is None else tolerances)
    if set(selected_tolerances) != set(DEFAULT_TOLERANCES):
        return _abstained("TOLERANCE_SCHEMA_MISMATCH")
    for key, value in selected_tolerances.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return _abstained(f"INVALID_TOLERANCE:{key}")
        if not math.isfinite(float(value)) or value <= 0:
            return _abstained(f"INVALID_TOLERANCE:{key}")
        selected_tolerances[key] = float(value)

    try:
        preflight = ir.solver_admissibility_issues()
        # Approval flags are not structural admissibility evidence. They are
        # handled by the scoped external execution-authorization verifier and
        # the separate final-release gate below.
        approval_flags = {
            "ENGINEERING_INTERPRETATION_NOT_APPROVED",
            "UNAUTHENTICATED_ENGINEERING_APPROVAL_FLAG",
            "UNAUTHENTICATED_ENGINEER_APPROVAL_PROVENANCE",
        }
        structural_issues = sorted(set(preflight) - approval_flags)
        if structural_issues:
            return _abstained("STRUCTURAL_IR_NOT_ADMISSIBLE:" + ",".join(structural_issues))
        translated = to_opensees_2d_truss(ir)
    except (TypeError, ValueError) as exc:
        return _abstained(f"IR_TRANSLATION_BLOCKED:{type(exc).__name__}:{exc}")

    model = translated["model"]
    try:
        implementation_hashes = _implementation_hashes()
    except OSError as exc:
        return _abstained(f"IMPLEMENTATION_ATTESTATION_UNAVAILABLE:{type(exc).__name__}")

    runtime_environment = _runtime_environment()
    runtime_environment_hash = _canonical_hash(runtime_environment)
    pre_authorization_input_hash = _canonical_hash({
        "model": model,
        "implementation_hashes": implementation_hashes,
        "runtime_environment": runtime_environment,
        "load_N": translated["load_N"],
        "load_case_id": translated["load_case_id"],
        "source_ifc_sha256": ir.source.file_sha256,
        "structural_ir_hash": translated["structural_ir_hash"],
        "tolerances": selected_tolerances,
    })
    authorization_context = {
        "project_id": ir.project.project_id,
        "revision_id": revision_id,
        "source_ifc_sha256": ir.source.file_sha256,
        "structural_ir_hash": translated["structural_ir_hash"],
        "pre_authorization_input_hash": pre_authorization_input_hash,
        "implementation_hashes_hash": _canonical_hash(implementation_hashes),
        "runtime_environment_hash": runtime_environment_hash,
        "run_id": run_id,
        "operation": "structural.reconcile",
        "authorization_scope": "execute",
    }
    try:
        authorization = execution_authorization_verifier(**authorization_context)
    except Exception as exc:
        return _abstained(f"EXECUTION_AUTHORIZATION_VERIFICATION_EXCEPTION:{type(exc).__name__}")
    if not isinstance(authorization, Mapping) or authorization.get("valid") is not True:
        return _abstained("EXECUTION_AUTHORIZATION_NOT_AUTHENTICATED")
    if (
        not isinstance(authorization.get("authorization_id"), str)
        or not authorization["authorization_id"].strip()
        or not isinstance(authorization.get("principal_id"), str)
        or not authorization["principal_id"].strip()
        or any(authorization.get(key) != value for key, value in authorization_context.items())
    ):
        return _abstained("EXECUTION_AUTHORIZATION_BINDING_MISMATCH")

    execution_authorization = {
        "authorization_id": authorization["authorization_id"],
        "principal_id": authorization["principal_id"],
        "authorization_context_hash": _canonical_hash(authorization_context),
    }
    load_case = {
        "load_case_id": translated["load_case_id"],
        "implementation_hashes": implementation_hashes,
        "runtime_environment": runtime_environment,
        "runtime_environment_hash": runtime_environment_hash,
        "load_N": translated["load_N"],
        "load_node": model["load_node"],
        "direction": "GLOBAL_Y_NEGATIVE",
        "source_ifc_sha256": ir.source.file_sha256,
        "structural_ir_hash": translated["structural_ir_hash"],
        "pre_authorization_input_hash": pre_authorization_input_hash,
        "execution_authorization": execution_authorization,
        "analysis_input_hash": _canonical_hash({
            "pre_authorization_input_hash": pre_authorization_input_hash,
            "execution_authorization": execution_authorization,
        }),
    }
    model_fingerprint = _canonical_hash({
        "model": model,
        "load_case": load_case,
        "tolerances": selected_tolerances,
    })

    try:
        admission = cal_gate.admit(
            project_id=ir.project.project_id,
            revision_id=revision_id,
            run_id=run_id,
            model_fingerprint=model_fingerprint,
            model=model,
            load_case=load_case,
            tolerances=selected_tolerances,
        )
    except Exception as exc:
        return _abstained(f"CAL_ADMISSION_EXCEPTION:{type(exc).__name__}")
    if not isinstance(admission, Mapping):
        return _abstained("CAL_ADMISSION_RESPONSE_INVALID")
    if admission.get("status") != "ADMITTED" or admission.get("cal_verdict") != "ADMIT":
        return _abstained(
            admission.get("cal_reason", "CAL_ADMISSION_REJECTED"),
            admission=admission,
        )
    expected_task_id = f"{ir.project.project_id}:{revision_id}:{run_id}:structural-reconciliation"
    if (
        admission.get("run_id") != run_id
        or admission.get("cal_task_id") != expected_task_id
        or not isinstance(admission.get("cal_admission_id"), str)
        or not admission.get("cal_admission_id")
        or not isinstance(admission.get("cal_binding_hash"), str)
        or not admission.get("cal_binding_hash")
    ):
        return _abstained("CAL_ADMISSION_BINDING_MISMATCH", admission=admission)

    claim_method = getattr(cal_gate, "claim_dispatch", None)
    if not callable(claim_method):
        return _abstained("CAL_ONE_SHOT_DISPATCH_GUARD_REQUIRED", admission=admission)
    try:
        dispatch_claim = claim_method(
            project_id=ir.project.project_id,
            revision_id=revision_id,
            run_id=run_id,
            model_fingerprint=model_fingerprint,
            admission=admission,
        )
    except Exception as exc:
        return _abstained(
            f"CAL_DISPATCH_CLAIM_FAILED:{type(exc).__name__}", admission=admission
        )
    if (
        not isinstance(dispatch_claim, Mapping)
        or dispatch_claim.get("claimed") is not True
        or not isinstance(dispatch_claim.get("claim_id"), str)
        or not dispatch_claim.get("claim_id")
    ):
        reason = (
            dispatch_claim.get("reason", "CAL_DISPATCH_CLAIM_REJECTED")
            if isinstance(dispatch_claim, Mapping) else "CAL_DISPATCH_CLAIM_RESPONSE_INVALID"
        )
        return _abstained(reason, admission=admission)

    # Solver dispatch occurs only after durable CAL admission and an atomic,
    # persistent one-shot claim for this exact project/revision/run binding.
    solver_result: dict[str, Any] = {}
    reference_result: dict[str, Any] = {}
    solver_succeeded = False
    solver_error = None
    try:
        solver_result = run_opensees(model, translated["load_N"])
        solver_succeeded = True
    except Exception as exc:
        solver_error = f"{type(exc).__name__}:{exc}"

    try:
        reference_result = direct_stiffness(model, translated["load_N"])
    except Exception as exc:
        if solver_error is None:
            solver_error = f"REFERENCE:{type(exc).__name__}:{exc}"
        solver_succeeded = False

    try:
        verification = cal_gate.verify(
            admission=admission,
            solver_result=solver_result,
            reference_result=reference_result,
            tolerances=selected_tolerances,
            solver_succeeded=solver_succeeded,
        )
    except Exception as exc:
        failed = _abstained(
            f"CAL_VERIFICATION_EXCEPTION:{type(exc).__name__}",
            admission=admission,
        )
        failed.update({
            "solver_dispatched": True,
            "solver_succeeded": solver_succeeded,
            "solver_error": solver_error,
            "dispatch_claim_id": dispatch_claim["claim_id"],
            "source_ifc_sha256": ir.source.file_sha256,
            "structural_ir_hash": translated["structural_ir_hash"],
            "analysis_input_hash": load_case["analysis_input_hash"],
            "solver_result": solver_result,
            "reference_result": reference_result,
            "dispatch_claim_id": dispatch_claim["claim_id"],
            "execution_authorization": dict(authorization),
            "execution_authorization_status": "AUTHENTICATED",
            "approval_status": "AWAITING_ENGINEER",
            "release_status": "BLOCKED",
        })
        return failed
    if not isinstance(verification, Mapping):
        failed = _abstained("CAL_VERIFICATION_RESPONSE_INVALID", admission=admission)
        failed.update({
            "solver_dispatched": True,
            "solver_succeeded": solver_succeeded,
            "source_ifc_sha256": ir.source.file_sha256,
            "structural_ir_hash": translated["structural_ir_hash"],
            "analysis_input_hash": load_case["analysis_input_hash"],
            "dispatch_claim_id": dispatch_claim["claim_id"],
            "execution_authorization": dict(authorization),
            "execution_authorization_status": "AUTHENTICATED",
            "approval_status": "AWAITING_ENGINEER",
            "release_status": "BLOCKED",
        })
        return failed

    closure_valid = verification.get("cal_closure_valid") is True
    ledger_valid = verification.get("cal_ledger_valid") is True
    passed = (
        solver_succeeded
        and verification.get("cal_verdict") == "PASS"
        and verification.get("status") == "VERIFICATION_PASSED"
        and closure_valid
        and ledger_valid
    )
    if not passed:
        return {
            **verification,
            "status": (
                verification.get("status")
                if verification.get("cal_verdict") == "FAIL"
                else "VERIFICATION_ABSTAINED"
            ),
            "cal_verdict": (
                "FAIL" if verification.get("cal_verdict") == "FAIL" and closure_valid and ledger_valid
                else "ABSTAIN"
            ),
            "cal_reason": solver_error or verification.get("cal_reason", "CAL_CLOSURE_OR_VERIFICATION_INVALID"),
            "admission": admission,
            "solver_dispatched": True,
            "solver_succeeded": solver_succeeded,
            "solver_error": solver_error,
            "source_ifc_sha256": ir.source.file_sha256,
            "structural_ir_hash": translated["structural_ir_hash"],
            "analysis_input_hash": load_case["analysis_input_hash"],
            "execution_authorization_status": "AUTHENTICATED",
            "execution_authorization": dict(authorization),
            "approval_status": "AWAITING_ENGINEER",
            "release_status": "BLOCKED",
        }

    release_issues = ir.release_admissibility_issues()
    unauthenticated_assertion = "UNAUTHENTICATED_ENGINEER_APPROVAL_ASSERTION" in release_issues
    return {
        **verification,
        "admission": admission,
        "execution_authorization": dict(authorization),
        "execution_authorization_status": "AUTHENTICATED",
        "dispatch_claim_id": dispatch_claim["claim_id"],
        "solver_dispatched": True,
        "solver_succeeded": True,
        "solver_error": None,
        "source_ifc_sha256": ir.source.file_sha256,
        "structural_ir_hash": translated["structural_ir_hash"],
        "analysis_input_hash": load_case["analysis_input_hash"],
        "implementation_hashes": implementation_hashes,
        "runtime_environment": runtime_environment,
        "runtime_environment_hash": runtime_environment_hash,
        "solver_result": solver_result,
        "reference_result": reference_result,
        "release_admissibility_issues": release_issues,
        "approval_status": (
            "UNAUTHENTICATED_ASSERTION" if unauthenticated_assertion else "AWAITING_ENGINEER"
        ),
        "release_status": (
            "BLOCKED" if unauthenticated_assertion else "READY_FOR_ENGINEER_REVIEW"
        ),
    }
