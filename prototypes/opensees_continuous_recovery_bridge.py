"""Bounded bridge from registered OpenSeesPy capture to continuous 2D recovery.

This adapter joins three distinct evidence sources: a hash-verified native
capture, a declared model/geometry/load description, and independently supplied
signed end-action evidence. It does not infer distributed loads from solver
samples, and it does not infer action signs from raw localForce values.

Only one 2D elasticBeamColumn element representing one complete straight member
is supported. The returned recovery remains PENDING review.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import re
from collections.abc import Mapping, Sequence
from typing import Any

from prototypes.continuous_moment_envelope import (
    LoadInterval,
    MomentEnvelopeAbstain,
    MomentEnvelopeResult,
    RecoveryProvenance,
    recover_continuous_moment_envelope,
)
from prototypes.opensees_native_force_capture import verify_capture_artifact
from prototypes.opensees_response_layout_registry import (
    ResponseLayoutError,
    map_raw_response_slots,
    resolve_response_layout,
)

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_CAPTURE_SCHEMA = "TESSERA-OPENSEES-NATIVE-ELEMENT-FORCE-CAPTURE-0.1"
_LOAD_SCHEMA = "TESSERA-MEMBER-DISTRIBUTED-LOAD-0.1"
_END_ACTIONS_SCHEMA = "TESSERA-MEMBER-END-ACTIONS-0.1"
_LAYOUT_ID = "OPENSEES-ELASTICBEAMCOLUMN-2D-LOCALFORCE-0.1"
_UNITS = {"force": "N", "length": "m", "moment": "N*m"}


class NativeRecoveryBridgeAbstain(ValueError):
    """Raised when native capture cannot be safely bound to recovery inputs."""


@dataclass(frozen=True)
class NativeRecoveryBridgeResult:
    recovery: MomentEnvelopeResult
    capture_sha256: str
    recovery_evidence_sha256: str
    member_id: str
    element_tag: int
    node_i: int
    node_j: int
    sign_mapping_status: str = "CROSS_CHECKED_AGAINST_SIGNED_END_ACTION_EVIDENCE"
    reviewer_disposition: str = "PENDING"
    engineering_status: str = "RECOVERY_ONLY_NOT_DESIGN_VERIFIED"


def _object(value: Any, field: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or not value:
        raise NativeRecoveryBridgeAbstain(f"{field}_MUST_BE_NONEMPTY_OBJECT")
    return value


def _text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise NativeRecoveryBridgeAbstain(f"{field}_MISSING")
    return value


def _digest(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise NativeRecoveryBridgeAbstain(f"{field}_INVALID_SHA256")
    return value


def _finite(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise NativeRecoveryBridgeAbstain(f"{field}_NOT_NUMERIC")
    result = float(value)
    if not math.isfinite(result):
        raise NativeRecoveryBridgeAbstain(f"{field}_NONFINITE")
    return result


def _close(actual: float, expected: float, *, atol: float, rtol: float) -> bool:
    return abs(actual - expected) <= atol + rtol * max(1.0, abs(actual), abs(expected))


def _require_equal(actual: Any, expected: Any, field: str) -> None:
    if actual != expected:
        raise NativeRecoveryBridgeAbstain(f"{field}_MISMATCH")


def recover_from_opensees_native_capture(
    capture_artifact: Mapping[str, Any],
    *,
    expected_capture_sha256: str,
    model_artifact: Mapping[str, Any],
    geometry_artifact: Mapping[str, Any],
    load_artifact: Mapping[str, Any],
    end_actions_artifact: Mapping[str, Any],
    member_id: str,
    element_tag: int,
    absolute_tolerance: float = 1e-8,
    relative_tolerance: float = 1e-8,
) -> NativeRecoveryBridgeResult:
    """Bind one native 2D beam capture to load/end-action evidence and recover M(x).

    Signed end actions are supplied independently. Their absolute magnitudes
    must agree with the registered native i/j response slots. The adapter does
    not invent or normalize OpenSees signs. The signed end-action payload and
    load payload are hashed into RecoveryProvenance, but their source
    authenticity remains a separate review obligation.
    """
    capture = _object(capture_artifact, "CAPTURE_ARTIFACT")
    model = _object(model_artifact, "MODEL_ARTIFACT")
    geometry = _object(geometry_artifact, "GEOMETRY_ARTIFACT")
    load = _object(load_artifact, "LOAD_ARTIFACT")
    ends = _object(end_actions_artifact, "END_ACTIONS_ARTIFACT")

    expected_capture = _digest(expected_capture_sha256, "EXPECTED_CAPTURE")
    if not verify_capture_artifact(capture):
        raise NativeRecoveryBridgeAbstain("CAPTURE_ARTIFACT_INTEGRITY_FAILED")
    capture_hash = capture.get("artifact_sha256")
    _require_equal(capture_hash, expected_capture, "CAPTURE_DIGEST")
    _require_equal(capture.get("schema"), _CAPTURE_SCHEMA, "CAPTURE_SCHEMA")
    _require_equal(capture.get("capture_kind"), "RAW_ELEMENT_LOCAL_FORCE_RESPONSE", "CAPTURE_KIND")

    solver = _object(capture.get("solver"), "CAPTURE_SOLVER")
    _require_equal(solver.get("name"), "OpenSeesPy", "CAPTURE_SOLVER_NAME")
    solver_version = _text(solver.get("version"), "CAPTURE_SOLVER_VERSION")
    result_hash = _digest(capture.get("analysis_result_sha256"), "ANALYSIS_RESULT")
    model_fingerprint = _digest(capture.get("model_fingerprint_sha256"), "MODEL_FINGERPRINT")
    load_case_id = _text(capture.get("load_case_id"), "LOAD_CASE_ID")
    capture_units = _object(capture.get("units"), "CAPTURE_UNITS")
    _require_equal(dict(capture_units), _UNITS, "CAPTURE_UNITS")

    rows = capture.get("elements")
    if not isinstance(rows, Sequence) or isinstance(rows, (str, bytes)) or len(rows) != 1:
        raise NativeRecoveryBridgeAbstain("BRIDGE_REQUIRES_EXACTLY_ONE_CAPTURED_ELEMENT")
    row = _object(rows[0], "CAPTURE_ELEMENT")
    if isinstance(element_tag, bool) or not isinstance(element_tag, int) or element_tag <= 0:
        raise NativeRecoveryBridgeAbstain("ELEMENT_TAG_INVALID")
    _require_equal(row.get("element_tag"), element_tag, "ELEMENT_TAG")
    _require_equal(row.get("element_type"), "elasticBeamColumn", "ELEMENT_FORMULATION")
    _require_equal(row.get("response_query"), "localForce", "RESPONSE_QUERY")
    _require_equal(row.get("response_layout_id"), _LAYOUT_ID, "RESPONSE_LAYOUT_ID")

    try:
        layout = resolve_response_layout(
            layout_id=_LAYOUT_ID,
            solver="OpenSeesPy",
            element_type="elasticBeamColumn",
            response_query="localForce",
            ndm=2,
            ndf_per_node=3,
            response_length=6,
        )
        mapped = map_raw_response_slots(layout, row.get("raw_response"))
    except (ResponseLayoutError, TypeError, ValueError) as exc:
        raise NativeRecoveryBridgeAbstain(f"REGISTERED_RESPONSE_LAYOUT_REJECTED:{exc}") from exc
    if row.get("registered_components") is not None:
        _require_equal(dict(row["registered_components"]), mapped, "REGISTERED_COMPONENTS")

    _require_equal(model.get("model_fingerprint_sha256"), model_fingerprint, "MODEL_FINGERPRINT")
    model_solver = _object(model.get("solver"), "MODEL_SOLVER")
    _require_equal(model_solver.get("name"), "OpenSeesPy", "MODEL_SOLVER_NAME")
    _require_equal(model_solver.get("version"), solver_version, "MODEL_SOLVER_VERSION")
    model_elements = model.get("elements")
    if not isinstance(model_elements, Sequence) or isinstance(model_elements, (str, bytes)):
        raise NativeRecoveryBridgeAbstain("MODEL_ELEMENTS_INVALID")
    matches = [item for item in model_elements if isinstance(item, Mapping) and item.get("element_tag") == element_tag]
    if len(matches) != 1:
        raise NativeRecoveryBridgeAbstain("MODEL_ELEMENT_MAPPING_NOT_UNIQUE")
    model_element = _object(matches[0], "MODEL_ELEMENT")
    _require_equal(model_element.get("element_type"), "elasticBeamColumn", "MODEL_ELEMENT_FORMULATION")
    _require_equal(model_element.get("member_id"), member_id, "MODEL_MEMBER_ID")

    _require_equal(geometry.get("schema"), "TESSERA-MEMBER-GEOMETRY-0.1", "GEOMETRY_SCHEMA")
    _require_equal(geometry.get("member_id"), member_id, "GEOMETRY_MEMBER_ID")
    _require_equal(geometry.get("element_tag"), element_tag, "GEOMETRY_ELEMENT_TAG")
    node_i, node_j = geometry.get("node_i"), geometry.get("node_j")
    for node, field in ((node_i, "NODE_I"), (node_j, "NODE_J")):
        if isinstance(node, bool) or not isinstance(node, int) or node <= 0:
            raise NativeRecoveryBridgeAbstain(f"{field}_INVALID")
    _require_equal(model_element.get("node_i"), node_i, "MODEL_NODE_I")
    _require_equal(model_element.get("node_j"), node_j, "MODEL_NODE_J")
    _require_equal(geometry.get("coordinate"), "ELEMENT_I_TO_J", "GEOMETRY_COORDINATE")
    local_axis_id = _text(geometry.get("local_axis_id"), "LOCAL_AXIS_ID")
    _require_equal(row.get("local_axes_id"), local_axis_id, "CAPTURE_LOCAL_AXIS")
    length = _finite(geometry.get("length_m"), "MEMBER_LENGTH")
    if length <= 0:
        raise NativeRecoveryBridgeAbstain("MEMBER_LENGTH_NOT_POSITIVE")

    _require_equal(load.get("schema"), _LOAD_SCHEMA, "LOAD_SCHEMA")
    for field, value in (
        ("member_id", member_id),
        ("element_tag", element_tag),
        ("load_case_id", load_case_id),
        ("local_axis_id", local_axis_id),
        ("model_fingerprint_sha256", model_fingerprint),
    ):
        _require_equal(load.get(field), value, f"LOAD_{field.upper()}")
    load_combination_id = _text(load.get("load_combination_id"), "LOAD_COMBINATION_ID")
    _require_equal(dict(_object(load.get("units"), "LOAD_UNITS")), _UNITS, "LOAD_UNITS")
    raw_intervals = load.get("intervals")
    if not isinstance(raw_intervals, Sequence) or isinstance(raw_intervals, (str, bytes)) or not raw_intervals:
        raise NativeRecoveryBridgeAbstain("LOAD_INTERVALS_MISSING")
    intervals = []
    for index, item in enumerate(raw_intervals):
        interval = _object(item, f"LOAD_INTERVAL_{index}")
        if set(interval) != {"x_start_m", "x_end_m", "q_coefficients_n_per_m"}:
            raise NativeRecoveryBridgeAbstain("LOAD_INTERVAL_FIELDS_INVALID")
        coeffs = interval["q_coefficients_n_per_m"]
        if not isinstance(coeffs, Sequence) or isinstance(coeffs, (str, bytes)):
            raise NativeRecoveryBridgeAbstain("LOAD_COEFFICIENTS_INVALID")
        intervals.append(LoadInterval(
            x_start=_finite(interval["x_start_m"], "LOAD_X_START"),
            x_end=_finite(interval["x_end_m"], "LOAD_X_END"),
            q_coefficients=tuple(_finite(c, "LOAD_COEFFICIENT") for c in coeffs),
        ))

    _require_equal(ends.get("schema"), _END_ACTIONS_SCHEMA, "END_ACTIONS_SCHEMA")
    for field, value in (
        ("member_id", member_id),
        ("element_tag", element_tag),
        ("load_case_id", load_case_id),
        ("load_combination_id", load_combination_id),
        ("local_axis_id", local_axis_id),
        ("model_fingerprint_sha256", model_fingerprint),
        ("analysis_result_sha256", result_hash),
    ):
        _require_equal(ends.get(field), value, f"END_ACTIONS_{field.upper()}")
    _require_equal(dict(_object(ends.get("units"), "END_ACTIONS_UNITS")), _UNITS, "END_ACTIONS_UNITS")

    start_shear = _finite(ends.get("start_shear_n"), "START_SHEAR")
    start_moment = _finite(ends.get("start_moment_nm"), "START_MOMENT")
    terminal_shear = _finite(ends.get("terminal_shear_n"), "TERMINAL_SHEAR")
    terminal_moment = _finite(ends.get("terminal_moment_nm"), "TERMINAL_MOMENT")
    atol = _finite(absolute_tolerance, "ABSOLUTE_TOLERANCE")
    rtol = _finite(relative_tolerance, "RELATIVE_TOLERANCE")
    if atol < 0 or rtol < 0:
        raise NativeRecoveryBridgeAbstain("TOLERANCES_INVALID")

    native_to_declared = (
        ("V_i", start_shear),
        ("M_i", start_moment),
        ("V_j", terminal_shear),
        ("M_j", terminal_moment),
    )
    for slot, declared in native_to_declared:
        observed = _finite(mapped[slot], f"NATIVE_{slot}")
        if not _close(abs(observed), abs(declared), atol=atol, rtol=rtol):
            raise NativeRecoveryBridgeAbstain(f"NATIVE_END_ACTION_MAGNITUDE_MISMATCH:{slot}")

    provenance = RecoveryProvenance.from_artifacts(
        model_artifact=model,
        geometry_artifact=geometry,
        load_artifact=load,
        end_actions_artifact=ends,
        model_fingerprint_sha256=model_fingerprint,
        analysis_result_sha256=result_hash,
        solver="OpenSeesPy",
        solver_version=solver_version,
        member_id=member_id,
        load_combination_id=load_combination_id,
        moment_component="LOCAL_MAJOR_AXIS_MX",
        units="N,m",
        local_axis_id=local_axis_id,
    )
    try:
        recovery = recover_continuous_moment_envelope(
            member_length=length,
            intervals=intervals,
            start_shear=start_shear,
            start_moment=start_moment,
            expected_end_shear=terminal_shear,
            expected_end_moment=terminal_moment,
            provenance=provenance,
            absolute_tolerance=atol,
            relative_tolerance=rtol,
        )
    except MomentEnvelopeAbstain as exc:
        raise NativeRecoveryBridgeAbstain(f"CONTINUOUS_RECOVERY_REJECTED:{exc}") from exc

    evidence_payload = {
        "schema": "TESSERA-OPENSEES-CONTINUOUS-RECOVERY-EVIDENCE-0.1",
        "capture_sha256": capture_hash,
        "model_artifact_sha256": provenance.model_artifact_sha256,
        "geometry_sha256": provenance.geometry_sha256,
        "load_sha256": provenance.load_sha256,
        "end_actions_sha256": provenance.end_actions_sha256,
        "analysis_result_sha256": result_hash,
        "model_fingerprint_sha256": model_fingerprint,
        "member_id": member_id,
        "element_tag": element_tag,
        "node_i": node_i,
        "node_j": node_j,
        "load_combination_id": load_combination_id,
        "local_axis_id": local_axis_id,
        "member_length_m": length,
        "maximum_absolute_moment_nm": recovery.maximum_absolute_moment,
        "x_at_maximum_m": recovery.x_at_maximum,
        "reviewer_disposition": "PENDING",
        "sign_mapping_status": "CROSS_CHECKED_BY_MAGNITUDE_ONLY_SIGNED_ACTIONS_SUPPLIED_SEPARATELY",
    }
    from prototypes.continuous_moment_envelope import canonical_artifact_sha256
    evidence_hash = canonical_artifact_sha256(evidence_payload)
    return NativeRecoveryBridgeResult(
        recovery=recovery,
        capture_sha256=capture_hash,
        recovery_evidence_sha256=evidence_hash,
        member_id=member_id,
        element_tag=element_tag,
        node_i=node_i,
        node_j=node_j,
    )
