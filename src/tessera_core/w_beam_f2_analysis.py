"""Fail-closed adapter for normalized, provenance-bound W-beam moment diagrams.

The adapter accepts a versioned piecewise-linear moment-diagram export. It does
not claim to parse arbitrary native solver files. A solver-specific exporter
must create this normalized artifact and bind it to the original result hash.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
import math
from typing import Literal, Sequence

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .w_beam_f2_contract import AnalysisIdentity, CbMomentDiagramEvidence


_SHA256_RE = __import__("re").compile(r"^[0-9a-f]{64}$")


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class MomentStation(_StrictModel):
    x_m: float
    mx_nm: float

    @model_validator(mode="after")
    def finite_values(self) -> "MomentStation":
        if not math.isfinite(self.x_m) or not math.isfinite(self.mx_nm):
            raise ValueError("MOMENT_STATION_VALUES_MUST_BE_FINITE")
        return self


class NormalizedMomentDiagram(_StrictModel):
    schema_version: Literal["tessera.member_moment_diagram.v1"]
    producer_adapter_id: str = Field(min_length=1)
    producer_adapter_version: str = Field(min_length=1)
    source_result_sha256: str
    solver: str = Field(min_length=1)
    solver_version: str = Field(min_length=1)
    model_fingerprint_sha256: str
    load_combination_id: str = Field(min_length=1)
    member_id: str = Field(min_length=1)
    moment_component: Literal["LOCAL_MAJOR_AXIS_MX"]
    interpolation: Literal["PIECEWISE_LINEAR"]
    stations: list[MomentStation] = Field(min_length=2)

    @model_validator(mode="after")
    def validate_identity_and_stations(self) -> "NormalizedMomentDiagram":
        for name in ("source_result_sha256", "model_fingerprint_sha256"):
            if not _SHA256_RE.fullmatch(getattr(self, name)):
                raise ValueError(f"{name.upper()}_MUST_BE_LOWERCASE_SHA256")
        xs = [station.x_m for station in self.stations]
        if any(b <= a for a, b in zip(xs, xs[1:])):
            raise ValueError("MOMENT_STATIONS_MUST_BE_STRICTLY_INCREASING")
        if xs[0] < 0.0:
            raise ValueError("MOMENT_STATION_COORDINATES_MUST_BE_NONNEGATIVE")
        return self


@dataclass(frozen=True)
class SegmentMomentEnvelope:
    segment_id: str
    start_m: float
    end_m: float
    m_max_abs_nm: float
    m_quarter_abs_nm: float
    m_midspan_abs_nm: float
    m_three_quarter_abs_nm: float
    cb_evidence: CbMomentDiagramEvidence | None
    adapter_artifact_sha256: str


class MomentDiagramAdapterError(ValueError):
    """Raised when moment-diagram provenance or coverage is insufficient."""


def _interpolate(stations: Sequence[MomentStation], x_m: float) -> float:
    if x_m < stations[0].x_m or x_m > stations[-1].x_m:
        raise MomentDiagramAdapterError("SEGMENT_OUTSIDE_MOMENT_DIAGRAM_DOMAIN")
    for left, right in zip(stations, stations[1:]):
        if left.x_m <= x_m <= right.x_m:
            if x_m == left.x_m:
                return left.mx_nm
            if x_m == right.x_m:
                return right.mx_nm
            fraction = (x_m - left.x_m) / (right.x_m - left.x_m)
            return left.mx_nm + fraction * (right.mx_nm - left.mx_nm)
    raise MomentDiagramAdapterError("MOMENT_INTERPOLATION_FAILED")


def extract_segment_moment_envelope(
    normalized_result: bytes,
    *,
    expected_adapter_artifact_sha256: str,
    analysis_identity: AnalysisIdentity,
    member_id: str,
    segment_id: str,
    segment_start_m: float,
    segment_end_m: float,
) -> SegmentMomentEnvelope:
    """Parse and independently reprocess one normalized result artifact.

    The artifact hash is checked before parsing. Its declared source-result
    hash and solver/model/load/member identity must match AnalysisIdentity.
    For the declared piecewise-linear representation, the absolute maximum
    occurs at a station or segment endpoint; quarter-point ordinates are
    interpolated from the same signed diagram before taking absolute values.
    """
    actual_artifact_hash = sha256(normalized_result).hexdigest()
    if not _SHA256_RE.fullmatch(expected_adapter_artifact_sha256):
        raise MomentDiagramAdapterError("ADAPTER_ARTIFACT_HASH_MALFORMED")
    if actual_artifact_hash != expected_adapter_artifact_sha256:
        raise MomentDiagramAdapterError("ADAPTER_ARTIFACT_HASH_MISMATCH")
    if not math.isfinite(segment_start_m) or not math.isfinite(segment_end_m):
        raise MomentDiagramAdapterError("SEGMENT_BOUNDS_MUST_BE_FINITE")
    if segment_start_m < 0.0 or segment_end_m <= segment_start_m:
        raise MomentDiagramAdapterError("SEGMENT_BOUNDS_INVALID")

    try:
        payload = json.loads(normalized_result)
        diagram = NormalizedMomentDiagram.model_validate(payload)
    except (ValueError, TypeError) as exc:
        raise MomentDiagramAdapterError("NORMALIZED_MOMENT_DIAGRAM_INVALID") from exc

    expected_identity = (
        analysis_identity.solver,
        analysis_identity.solver_version,
        analysis_identity.model_fingerprint_sha256,
        analysis_identity.result_sha256,
        analysis_identity.load_combination_id,
        member_id,
    )
    actual_identity = (
        diagram.solver,
        diagram.solver_version,
        diagram.model_fingerprint_sha256,
        diagram.source_result_sha256,
        diagram.load_combination_id,
        diagram.member_id,
    )
    if actual_identity != expected_identity:
        raise MomentDiagramAdapterError("ANALYSIS_RESULT_IDENTITY_MISMATCH")

    stations = diagram.stations
    if segment_start_m < stations[0].x_m or segment_end_m > stations[-1].x_m:
        raise MomentDiagramAdapterError("SEGMENT_OUTSIDE_MOMENT_DIAGRAM_DOMAIN")

    length = segment_end_m - segment_start_m
    q1_x = segment_start_m + 0.25 * length
    mid_x = segment_start_m + 0.50 * length
    q3_x = segment_start_m + 0.75 * length
    signed_q1 = _interpolate(stations, q1_x)
    signed_mid = _interpolate(stations, mid_x)
    signed_q3 = _interpolate(stations, q3_x)

    candidates = [
        abs(_interpolate(stations, segment_start_m)),
        abs(_interpolate(stations, segment_end_m)),
    ]
    candidates.extend(
        abs(station.mx_nm)
        for station in stations
        if segment_start_m < station.x_m < segment_end_m
    )
    m_max = max(candidates)
    q1, mid, q3 = abs(signed_q1), abs(signed_mid), abs(signed_q3)

    cb_evidence = None
    if m_max > 0.0:
        cb_evidence = CbMomentDiagramEvidence(
            segment_id=segment_id,
            source_result_sha256=analysis_identity.result_sha256,
            unbraced_segment_start_m=segment_start_m,
            unbraced_segment_end_m=segment_end_m,
            m_max_abs_nm=m_max,
            m_quarter_abs_nm=q1,
            m_midspan_abs_nm=mid,
            m_three_quarter_abs_nm=q3,
            derivation_method="AISC_F1_1_FROM_ANALYSIS_MOMENT_DIAGRAM",
        )
    return SegmentMomentEnvelope(
        segment_id=segment_id,
        start_m=segment_start_m,
        end_m=segment_end_m,
        m_max_abs_nm=m_max,
        m_quarter_abs_nm=q1,
        m_midspan_abs_nm=mid,
        m_three_quarter_abs_nm=q3,
        cb_evidence=cb_evidence,
        adapter_artifact_sha256=actual_artifact_hash,
    )


@dataclass(frozen=True)
class MemberSegmentDesignResult:
    member_id: str
    segment_id: str
    start_m: float
    end_m: float
    required_moment_nm: float
    available_moment_nm: float
    demand_capacity_ratio: float
    ltb_branch: str
    input_sha256: str
    analysis_identity_sha256: str
    catalog_manifest_sha256: str
    section_id: str
    material_id: str
    design_method: str
    calculation_status: str = "CALCULATION_ONLY_PENDING_INDEPENDENT_VERIFICATION"


@dataclass(frozen=True)
class MemberF2Aggregation:
    member_id: str
    segment_count: int
    governing_segment_id: str
    governing_demand_capacity_ratio: float
    segment_ids_in_order: tuple[str, ...]
    analysis_identity_sha256: str
    catalog_manifest_sha256: str
    section_id: str
    material_id: str
    design_method: str
    aggregation_input_sha256: str
    aggregation_status: str = "AGGREGATED_PENDING_INDEPENDENT_VERIFICATION"


def aggregate_member_segment_results(
    *,
    member_id: str,
    member_start_m: float,
    member_end_m: float,
    segments: Sequence[MemberSegmentDesignResult],
    coordinate_tolerance_m: float = 1e-9,
) -> MemberF2Aggregation:
    """Aggregate every contiguous unbraced segment; never silently omit gaps."""
    if not member_id or not math.isfinite(member_start_m) or not math.isfinite(member_end_m):
        raise ValueError("MEMBER_ID_AND_FINITE_MEMBER_BOUNDS_REQUIRED")
    if member_end_m <= member_start_m or not segments:
        raise ValueError("MEMBER_SPAN_AND_SEGMENTS_REQUIRED")
    if not math.isfinite(coordinate_tolerance_m) or coordinate_tolerance_m < 0.0:
        raise ValueError("COORDINATE_TOLERANCE_INVALID")

    ordered = sorted(segments, key=lambda item: (item.start_m, item.end_m, item.segment_id))
    if len({item.segment_id for item in ordered}) != len(ordered):
        raise ValueError("DUPLICATE_SEGMENT_ID")
    common_identity = (
        ordered[0].analysis_identity_sha256,
        ordered[0].catalog_manifest_sha256,
        ordered[0].section_id,
        ordered[0].material_id,
        ordered[0].design_method,
    )
    cursor = member_start_m
    for item in ordered:
        values = (
            item.start_m, item.end_m, item.required_moment_nm,
            item.available_moment_nm, item.demand_capacity_ratio,
        )
        if item.member_id != member_id:
            raise ValueError("SEGMENT_MEMBER_ID_MISMATCH")
        identity = (
            item.analysis_identity_sha256,
            item.catalog_manifest_sha256,
            item.section_id,
            item.material_id,
            item.design_method,
        )
        if identity != common_identity:
            raise ValueError("SEGMENT_DESIGN_IDENTITY_MISMATCH")
        if (
            not _SHA256_RE.fullmatch(item.input_sha256)
            or not _SHA256_RE.fullmatch(item.analysis_identity_sha256)
            or not _SHA256_RE.fullmatch(item.catalog_manifest_sha256)
            or not item.segment_id
            or not item.section_id
            or not item.material_id
            or item.design_method not in ("LRFD", "ASD")
        ):
            raise ValueError("SEGMENT_DESIGN_IDENTITY_INVALID")
        if not all(math.isfinite(value) for value in values):
            raise ValueError("SEGMENT_RESULT_NONFINITE")
        if item.end_m <= item.start_m or item.available_moment_nm <= 0.0:
            raise ValueError("SEGMENT_RESULT_INVALID_BOUNDS_OR_CAPACITY")
        if item.required_moment_nm < 0.0 or item.demand_capacity_ratio < 0.0:
            raise ValueError("SEGMENT_RESULT_NEGATIVE_DEMAND_OR_DCR")
        expected_dcr = item.required_moment_nm / item.available_moment_nm
        if not math.isclose(item.demand_capacity_ratio, expected_dcr, rel_tol=1e-9, abs_tol=1e-12):
            raise ValueError("SEGMENT_DCR_DOES_NOT_MATCH_DEMAND_AND_CAPACITY")
        if item.calculation_status != "CALCULATION_ONLY_PENDING_INDEPENDENT_VERIFICATION":
            raise ValueError("SEGMENT_STATUS_NOT_SUPPORTED_BY_AGGREGATOR")
        if abs(item.start_m - cursor) > coordinate_tolerance_m:
            raise ValueError("UNBRACED_SEGMENTS_HAVE_GAP_OR_OVERLAP")
        cursor = item.end_m
    if abs(cursor - member_end_m) > coordinate_tolerance_m:
        raise ValueError("UNBRACED_SEGMENTS_DO_NOT_COVER_MEMBER_SPAN")

    governing = max(ordered, key=lambda item: (item.demand_capacity_ratio, item.segment_id))
    aggregation_payload = [
        {
            "member_id": item.member_id,
            "segment_id": item.segment_id,
            "start_m": item.start_m,
            "end_m": item.end_m,
            "required_moment_nm": item.required_moment_nm,
            "available_moment_nm": item.available_moment_nm,
            "demand_capacity_ratio": item.demand_capacity_ratio,
            "ltb_branch": item.ltb_branch,
            "input_sha256": item.input_sha256,
            "analysis_identity_sha256": item.analysis_identity_sha256,
            "catalog_manifest_sha256": item.catalog_manifest_sha256,
            "section_id": item.section_id,
            "material_id": item.material_id,
            "design_method": item.design_method,
            "calculation_status": item.calculation_status,
        }
        for item in ordered
    ]
    aggregation_bytes = json.dumps(
        aggregation_payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return MemberF2Aggregation(
        member_id=member_id,
        segment_count=len(ordered),
        governing_segment_id=governing.segment_id,
        governing_demand_capacity_ratio=governing.demand_capacity_ratio,
        segment_ids_in_order=tuple(item.segment_id for item in ordered),
        analysis_identity_sha256=ordered[0].analysis_identity_sha256,
        catalog_manifest_sha256=ordered[0].catalog_manifest_sha256,
        section_id=ordered[0].section_id,
        material_id=ordered[0].material_id,
        design_method=ordered[0].design_method,
        aggregation_input_sha256=sha256(aggregation_bytes).hexdigest(),
    )
