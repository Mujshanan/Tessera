"""Fail-closed capture of native OpenSeesPy element local-force responses.

Preserves raw solver responses; does not infer force-vector ordering, section
stations, moment diagrams, or design actions from an element tag alone.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Mapping, Sequence

SCHEMA = "TESSERA-OPENSEES-NATIVE-ELEMENT-FORCE-CAPTURE-0.1"
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class ForceCaptureError(ValueError):
    """Raised when native force capture is incomplete or ambiguous."""


def _sha256(value: str, field: str) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise ForceCaptureError(f"{field} must be a lowercase SHA-256 hex digest")
    return value


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def canonical_sha256(value: object) -> str:
    return hashlib.sha256(_canonical_bytes(value)).hexdigest()


def _finite_vector(value: object, *, expected_length: int, element_tag: int) -> list[float]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise ForceCaptureError(f"ELEMENT_RESPONSE_INVALID: element {element_tag}")
    if len(value) != expected_length:
        raise ForceCaptureError(
            f"ELEMENT_RESPONSE_LENGTH_MISMATCH: element {element_tag}; "
            f"expected {expected_length}, received {len(value)}"
        )
    result = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            raise ForceCaptureError(f"ELEMENT_RESPONSE_NON_NUMERIC: element {element_tag}")
        number = float(item)
        if not math.isfinite(number):
            raise ForceCaptureError(f"ELEMENT_RESPONSE_NONFINITE: element {element_tag}")
        result.append(number)
    return result


def capture_local_force_responses(
    ops,
    *,
    solver_version: str,
    analysis_result_sha256: str,
    model_fingerprint_sha256: str,
    load_case_id: str,
    units: Mapping[str, str],
    elements: Sequence[Mapping[str, object]],
) -> dict:
    """Capture eleResponse(tag, 'localForce') without interpreting it.

    Each element declaration includes element_tag, element_type,
    response_length, response_layout_id, and local_axes_id.

    The caller supplies immutable source identities and an externally
    established analysis-result digest. This function does not authenticate
    that digest or independently validate the solver's numerical solution.
    """
    if not isinstance(solver_version, str) or not solver_version.strip():
        raise ForceCaptureError("SOLVER_VERSION_MISSING")
    analysis_digest = _sha256(analysis_result_sha256, "analysis_result_sha256")
    model_digest = _sha256(model_fingerprint_sha256, "model_fingerprint_sha256")
    if not isinstance(load_case_id, str) or not load_case_id.strip():
        raise ForceCaptureError("LOAD_CASE_ID_MISSING")
    if not isinstance(units, Mapping) or not units:
        raise ForceCaptureError("UNITS_MISSING")
    if any(not isinstance(k, str) or not isinstance(v, str) or not v.strip()
           for k, v in units.items()):
        raise ForceCaptureError("UNITS_INVALID")
    if not isinstance(elements, Sequence) or isinstance(elements, (str, bytes)) or not elements:
        raise ForceCaptureError("ELEMENT_DECLARATIONS_MISSING")

    seen = set()
    rows = []
    for declaration in elements:
        if not isinstance(declaration, Mapping):
            raise ForceCaptureError("ELEMENT_DECLARATION_INVALID")
        required = {
            "element_tag", "element_type", "response_length",
            "response_layout_id", "local_axes_id",
        }
        if set(declaration) != required:
            raise ForceCaptureError("ELEMENT_DECLARATION_FIELDS_INVALID")
        tag = declaration["element_tag"]
        length = declaration["response_length"]
        if isinstance(tag, bool) or not isinstance(tag, int) or tag <= 0:
            raise ForceCaptureError("ELEMENT_TAG_INVALID")
        if tag in seen:
            raise ForceCaptureError(f"ELEMENT_TAG_DUPLICATE: {tag}")
        seen.add(tag)
        if isinstance(length, bool) or not isinstance(length, int) or length <= 0:
            raise ForceCaptureError(f"ELEMENT_RESPONSE_LENGTH_INVALID: {tag}")
        for field in ("element_type", "response_layout_id", "local_axes_id"):
            if not isinstance(declaration[field], str) or not declaration[field].strip():
                raise ForceCaptureError(f"{field.upper()}_MISSING: element {tag}")

        response = ops.eleResponse(tag, "localForce")
        if response is None:
            raise ForceCaptureError(f"ELEMENT_RESPONSE_UNAVAILABLE: element {tag}")
        vector = _finite_vector(response, expected_length=length, element_tag=tag)
        rows.append({
            "element_tag": tag,
            "element_type": declaration["element_type"],
            "response_query": "localForce",
            "response_layout_id": declaration["response_layout_id"],
            "local_axes_id": declaration["local_axes_id"],
            "raw_response": vector,
        })

    rows.sort(key=lambda row: row["element_tag"])
    payload = {
        "schema": SCHEMA,
        "solver": {"name": "OpenSeesPy", "version": solver_version},
        "analysis_result_sha256": analysis_digest,
        "model_fingerprint_sha256": model_digest,
        "load_case_id": load_case_id,
        "units": dict(sorted(units.items())),
        "capture_kind": "RAW_ELEMENT_LOCAL_FORCE_RESPONSE",
        "interpretation_status": "NOT_INTERPRETED",
        "elements": rows,
        "limitations": [
            "Raw localForce ordering is element-formulation-specific.",
            "No local-to-global transformation or sign interpretation is performed.",
            "Element-end responses do not establish an interior moment diagram.",
            "No section-force station sampling or distributed-load reconstruction is performed.",
            "The supplied analysis digest is provenance metadata, not independently authenticated here.",
        ],
    }
    payload["artifact_sha256"] = canonical_sha256(payload)
    return payload


def verify_capture_artifact(artifact: Mapping[str, object]) -> bool:
    """Verify canonical artifact integrity and basic structural invariants."""
    if not isinstance(artifact, Mapping):
        return False
    claimed = artifact.get("artifact_sha256")
    if not isinstance(claimed, str) or not _SHA256.fullmatch(claimed):
        return False
    payload = dict(artifact)
    payload.pop("artifact_sha256", None)
    try:
        return canonical_sha256(payload) == claimed
    except (TypeError, ValueError):
        return False
