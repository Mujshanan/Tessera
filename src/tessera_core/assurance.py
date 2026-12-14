"""Headless verification and evidence primitives for Tessera's early CAL core.

These functions demonstrate independent numerical reconciliation, evidence
integrity and hash-linked audit records. They are not a general structural
design-code checker or a digital-signature system.
"""
from hashlib import sha256
import json
import math


def stable_digest(payload):
    encoded = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), allow_nan=False,
        default=str,
    ).encode("utf-8")
    return sha256(encoded).hexdigest()


def _max_mapping_error(actual, reference, section):
    if set(actual) != set(reference):
        raise ValueError(f"{section}: result identity sets differ")
    errors = []
    for key in actual:
        a_values = actual[key]
        r_values = reference[key]
        if len(a_values) != len(r_values):
            raise ValueError(f"{section}: result dimensions differ for {key}")
        for index, (a_value, r_value) in enumerate(zip(a_values, r_values)):
            a_value, r_value = float(a_value), float(r_value)
            if not math.isfinite(a_value) or not math.isfinite(r_value):
                raise ValueError(f"{section}: non-finite result for {key}")
            errors.append(abs(a_value - r_value))
    return max(errors, default=0.0)


def verify_structural_results(
    solver_result,
    reference_result,
    *,
    displacement_tolerance_m=1e-10,
    reaction_tolerance_N=1e-5,
    axial_force_tolerance_N=1e-5,
):
    """Compare solver output with a separately computed reference result."""
    tolerances = {
        "displacement_m": float(displacement_tolerance_m),
        "reaction_N": float(reaction_tolerance_N),
        "axial_force_N": float(axial_force_tolerance_N),
    }
    if any(not math.isfinite(v) or v < 0 for v in tolerances.values()):
        raise ValueError("Verification tolerances must be finite and non-negative")

    max_errors = {
        "displacement_m": _max_mapping_error(
            solver_result["displacements"], reference_result["displacements"],
            "displacements",
        ),
        "reaction_N": _max_mapping_error(
            solver_result["reactions"], reference_result["reactions"],
            "reactions",
        ),
        "axial_force_N": max(
            (
                abs(float(solver_result["axial_forces"][key]) -
                    float(reference_result["axial_forces"][key]))
                for key in solver_result["axial_forces"]
            ),
            default=0.0,
        ),
    }
    if set(solver_result["axial_forces"]) != set(reference_result["axial_forces"]):
        raise ValueError("axial forces: element identity sets differ")
    if not all(math.isfinite(value) for value in max_errors.values()):
        raise ValueError("Verification produced a non-finite error")

    checks = {
        name: {
            "max_abs_error": max_errors[name],
            "tolerance": tolerances[name],
            "passed": max_errors[name] <= tolerances[name],
        }
        for name in tolerances
    }
    passed = all(item["passed"] for item in checks.values())
    return {
        "status": "VERIFICATION_PASSED" if passed else "VERIFICATION_FAILED",
        "method": "independent_direct_stiffness_reconciliation",
        "checks": checks,
        "max_errors": max_errors,
        "tolerances": tolerances,
    }


def create_evidence_record(
    *, project_id, revision_id, model_fingerprint, solver_identity,
    verification, run_id, context_fingerprints=None, execution_fingerprints=None,
):
    payload = {
        "schema": "TESSERA-CAL-EVIDENCE-0.1",
        "project_id": project_id,
        "revision_id": revision_id,
        "model_fingerprint": model_fingerprint,
        "solver_identity": solver_identity,
        "run_id": run_id,
        "verification": verification,
        "context_fingerprints": context_fingerprints or {},
        "execution_fingerprints": execution_fingerprints or {},
    }
    return {**payload, "integrity_sha256": stable_digest(payload)}


def verify_evidence_record(record):
    if "integrity_sha256" not in record:
        return False
    payload = {key: value for key, value in record.items() if key != "integrity_sha256"}
    return stable_digest(payload) == record["integrity_sha256"]


def make_audit_event(sequence, event, previous_hash):
    payload = {
        "sequence": int(sequence),
        "event": event,
        "previous_hash": previous_hash,
    }
    return {**payload, "event_hash": stable_digest(payload)}


def verify_audit_chain(events):
    previous = "GENESIS"
    for sequence, event in enumerate(events, start=1):
        payload = {key: value for key, value in event.items() if key != "event_hash"}
        if event.get("sequence") != sequence:
            return False
        if event.get("previous_hash") != previous:
            return False
        if stable_digest(payload) != event.get("event_hash"):
            return False
        previous = event["event_hash"]
    return True
