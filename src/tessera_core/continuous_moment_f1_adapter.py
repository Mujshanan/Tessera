"""Exact-profile handoff from bounded equilibrium recovery to AISC F1-1.

The adapter accepts only the continuous Euler-Bernoulli recovery result shape.
It independently recomputes quarter-point ordinates and the segment-wide
absolute maximum from the retained interval polynomials before constructing
CbMomentDiagramEvidence. It does not authenticate upstream artifacts or issue
a CAL disposition; the returned SourceEvidence remains PENDING.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
import math
from typing import Any

from .w_beam_f2_contract import (
    AnalysisIdentity,
    CbMomentDiagramEvidence,
    SourceEvidence,
)


class ContinuousMomentHandoffError(ValueError):
    """Raised when profile identity, support, or independent checks fail."""


@dataclass(frozen=True)
class ContinuousCbHandoff:
    cb_evidence: CbMomentDiagramEvidence
    profile_evidence: SourceEvidence
    profile_sha256: str
    independent_profile_check: str = "EXACT_PROFILE_RECOMPUTED"


def _finite(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ContinuousMomentHandoffError(f"{field}_NOT_NUMERIC")
    result = float(value)
    if not math.isfinite(result):
        raise ContinuousMomentHandoffError(f"{field}_NONFINITE")
    return result


def _moment(interval: Any, x: float) -> float:
    s = x - _finite(interval.x_start, "INTERVAL_X_START")
    return (
        _finite(interval.start_moment, "START_MOMENT")
        + _finite(interval.start_shear, "START_SHEAR") * s
        - 0.5 * _finite(interval.q0, "Q0") * s * s
        - _finite(interval.q1, "Q1") * s * s * s / 6.0
    )


def _shear_roots(interval: Any) -> tuple[float, ...]:
    v0 = _finite(interval.start_shear, "START_SHEAR")
    q0 = _finite(interval.q0, "Q0")
    q1 = _finite(interval.q1, "Q1")
    a, b, c = -0.5 * q1, -q0, v0
    if abs(a) < 1e-14:
        return () if abs(b) < 1e-14 else (-c / b,)
    discriminant = b * b - 4.0 * a * c
    if discriminant < 0.0:
        return ()
    root = math.sqrt(discriminant)
    return ((-b - root) / (2.0 * a), (-b + root) / (2.0 * a))


def _profile_payload(result: Any) -> dict[str, Any]:
    provenance = result.provenance
    intervals = result.moment_intervals
    rows = []
    for interval in intervals:
        rows.append({
            "x_start": _finite(interval.x_start, "X_START"),
            "x_end": _finite(interval.x_end, "X_END"),
            "start_shear": _finite(interval.start_shear, "START_SHEAR"),
            "start_moment": _finite(interval.start_moment, "START_MOMENT"),
            "q0": _finite(interval.q0, "Q0"),
            "q1": _finite(interval.q1, "Q1"),
        })
    identity = {
        name: getattr(provenance, name)
        for name in (
            "model_artifact_sha256", "model_fingerprint_sha256",
            "geometry_sha256", "load_sha256", "end_actions_sha256",
            "analysis_result_sha256", "solver", "solver_version",
            "member_id", "load_combination_id", "moment_component",
            "units", "local_axis_id", "formulation_id",
        )
    }
    return {
        "schema": "tessera.continuous_moment_profile.v1",
        "member_length_m": _finite(result.member_length, "MEMBER_LENGTH"),
        "identity": identity,
        "intervals": rows,
    }


def _independent_ordinates(
    result: Any, start: float, end: float
) -> tuple[float, float, float, float]:
    intervals = tuple(result.moment_intervals)
    if not intervals:
        raise ContinuousMomentHandoffError("PROFILE_INTERVALS_EMPTY")
    full_cursor = 0.0
    for item in intervals:
        item_start = _finite(item.x_start, "INTERVAL_X_START")
        item_end = _finite(item.x_end, "INTERVAL_X_END")
        if item_end <= item_start:
            raise ContinuousMomentHandoffError("PROFILE_INTERVAL_BOUNDS_INVALID")
        if abs(item_start - full_cursor) > 1e-9:
            raise ContinuousMomentHandoffError("PROFILE_INTERVAL_PARTITION_GAP_OR_OVERLAP")
        full_cursor = item_end
    if abs(full_cursor - _finite(result.member_length, "MEMBER_LENGTH")) > 1e-9:
        raise ContinuousMomentHandoffError("PROFILE_INTERVALS_DO_NOT_COVER_MEMBER")
    cursor = start
    tol = 1e-9
    candidates = [abs(_moment_at(intervals, start)), abs(_moment_at(intervals, end))]
    for interval in intervals:
        left = _finite(interval.x_start, "INTERVAL_X_START")
        right = _finite(interval.x_end, "INTERVAL_X_END")
        if right <= start or left >= end:
            continue
        clipped_left, clipped_right = max(left, start), min(right, end)
        if clipped_left > cursor + tol:
            raise ContinuousMomentHandoffError("PROFILE_INTERVAL_GAP")
        if clipped_left < cursor - tol:
            raise ContinuousMomentHandoffError("PROFILE_INTERVAL_OVERLAP")
        if clipped_right > clipped_left:
            span = clipped_right - left
            for root in _shear_roots(interval):
                x = left + root
                if clipped_left + tol < x < clipped_right - tol:
                    candidates.append(abs(_moment(interval, x)))
            cursor = max(cursor, clipped_right)
    if cursor < end - tol:
        raise ContinuousMomentHandoffError("PROFILE_INTERVALS_DO_NOT_COVER_SEGMENT")

    length = end - start
    q1 = abs(_moment_at(intervals, start + 0.25 * length))
    mid = abs(_moment_at(intervals, start + 0.50 * length))
    q3 = abs(_moment_at(intervals, start + 0.75 * length))
    return max(candidates), q1, mid, q3


def _moment_at(intervals: tuple[Any, ...], x: float) -> float:
    for interval in intervals:
        left = _finite(interval.x_start, "INTERVAL_X_START")
        right = _finite(interval.x_end, "INTERVAL_X_END")
        if left <= x <= right:
            return _moment(interval, x)
    raise ContinuousMomentHandoffError("PROFILE_QUERY_NOT_COVERED")


def build_continuous_cb_handoff(
    result: Any,
    *,
    analysis_identity: AnalysisIdentity,
    member_id: str,
    segment_id: str,
    segment_start_m: float,
    segment_end_m: float,
    expected_local_axis_id: str,
    expected_moment_component: str = "LOCAL_MAJOR_AXIS_MX",
    expected_units: str = "N,m",
) -> ContinuousCbHandoff:
    """Validate identity and independently recompute exact F1-1 profile data.

    Supported force/moment units are N,m and kN,m; kN*m ordinates are converted
    to N*m for the F2 contract. Coordinates and segment bounds are in metres.
    """
    if getattr(result, "status", None) != "ANALYTIC_EQUILIBRIUM_RECOVERY_BOUNDED":
        raise ContinuousMomentHandoffError("RECOVERY_STATUS_UNSUPPORTED")
    provenance = getattr(result, "provenance", None)
    if provenance is None:
        raise ContinuousMomentHandoffError("RECOVERY_PROVENANCE_MISSING")
    expected = (
        analysis_identity.solver,
        analysis_identity.solver_version,
        analysis_identity.model_fingerprint_sha256,
        analysis_identity.result_sha256,
        analysis_identity.load_combination_id,
        member_id,
        expected_moment_component,
        expected_units,
        expected_local_axis_id,
    )
    actual = tuple(getattr(provenance, name, None) for name in (
        "solver", "solver_version", "model_fingerprint_sha256",
        "analysis_result_sha256", "load_combination_id", "member_id",
        "moment_component", "units", "local_axis_id",
    ))
    if actual != expected:
        raise ContinuousMomentHandoffError("ANALYSIS_MEMBER_LOAD_AXIS_OR_UNITS_MISMATCH")
    if getattr(provenance, "formulation_id", None) != "EULER_BERNOULLI_2D_EQUILIBRIUM_RECOVERY_0.1":
        raise ContinuousMomentHandoffError("RECOVERY_FORMULATION_UNSUPPORTED")
    if expected_units not in ("N,m", "kN,m"):
        raise ContinuousMomentHandoffError("UNSUPPORTED_FORCE_MOMENT_UNITS")
    start = _finite(segment_start_m, "SEGMENT_START")
    end = _finite(segment_end_m, "SEGMENT_END")
    member_length = _finite(result.member_length, "MEMBER_LENGTH")
    if not member_id or not segment_id or start < 0.0 or end <= start or end > member_length:
        raise ContinuousMomentHandoffError("SEGMENT_BOUNDS_OR_ID_INVALID")

    independently_computed = _independent_ordinates(result, start, end)
    # Cross-check the recovery API output against the independently expressed
    # polynomial evaluation; neither path is trusted as the sole source.
    reported = result.f1_1_segment_ordinates(start, end)
    reported_values = (
        _finite(reported.m_max_abs, "REPORTED_MMAX"),
        _finite(reported.m_quarter_abs, "REPORTED_MQ1"),
        _finite(reported.m_midspan_abs, "REPORTED_MMID"),
        _finite(reported.m_three_quarter_abs, "REPORTED_MQ3"),
    )
    for expected_value, actual_value in zip(independently_computed, reported_values):
        if not math.isclose(expected_value, actual_value, rel_tol=1e-9, abs_tol=1e-10):
            raise ContinuousMomentHandoffError("INDEPENDENT_PROFILE_RECOMPUTATION_MISMATCH")

    factor = 1000.0 if expected_units == "kN,m" else 1.0
    mmax, mq1, mmid, mq3 = (v * factor for v in independently_computed)
    payload = _profile_payload(result)
    payload["segment"] = {"id": segment_id, "start_m": start, "end_m": end}
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    profile_hash = sha256(encoded).hexdigest()
    cb = CbMomentDiagramEvidence(
        segment_id=segment_id,
        source_result_sha256=analysis_identity.result_sha256,
        unbraced_segment_start_m=start,
        unbraced_segment_end_m=end,
        m_max_abs_nm=mmax,
        m_quarter_abs_nm=mq1,
        m_midspan_abs_nm=mmid,
        m_three_quarter_abs_nm=mq3,
        derivation_method="AISC_F1_1_FROM_ANALYSIS_MOMENT_DIAGRAM",
    )
    source = SourceEvidence(
        source_sha256=profile_hash,
        description="Exact continuous moment profile; independently recomputed polynomial extrema and F1-1 ordinates",
        reviewer_disposition="PENDING",
    )
    handoff = ContinuousCbHandoff(
        cb_evidence=cb,
        profile_evidence=source,
        profile_sha256=profile_hash,
    )
    from .w_beam_f2_verifier import verify_continuous_cb_profile

    verification = verify_continuous_cb_profile(
        result,
        handoff,
        analysis_identity=analysis_identity,
        member_id=member_id,
        segment_id=segment_id,
        segment_start_m=start,
        segment_end_m=end,
        expected_local_axis_id=expected_local_axis_id,
        expected_units=expected_units,
    )
    if not verification["independent_profile_agrees"]:
        raise ContinuousMomentHandoffError("INDEPENDENT_VERIFIER_REJECTED_PROFILE")
    return handoff
