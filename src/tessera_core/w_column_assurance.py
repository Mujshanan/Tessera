"""Independent GHRS-SCALE/CAL assurance for a restricted W-column E3 check.

This module deliberately does not call tessera_core.steel_design. It recomputes
AISC 360-22 E3 flexural-buckling strength from pinned primitive inputs, encloses
a one-dimensional axial-demand interval, and reconciles a production result.
It is a bounded software-verification increment, not EoR approval.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import math
from typing import Any, Literal, Mapping

Verdict = Literal["PASS", "FAIL", "ABSTAIN"]
ARTIFACT_STATUS = Literal["DRAFT_UNVERIFIED", "SHADOW_ONLY", "CERTIFIED"]


class AssuranceInputError(ValueError):
    """Raised when a required engineering input is absent or invalid."""


def _finite_positive(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise AssuranceInputError(f"{field}_MUST_BE_NUMERIC")
    result = float(value)
    if not math.isfinite(result) or result <= 0.0:
        raise AssuranceInputError(f"{field}_MUST_BE_POSITIVE_FINITE")
    return result


def _canonical_hash(value: Any) -> str:
    encoded = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True)
class WColumnInput:
    template_id: str
    template_version: str
    member_id: str
    section_designation: str
    section_family: str
    section_source: str
    section_record: str
    fy_pa: float
    elastic_modulus_pa: float
    gross_area_m2: float
    minimum_radius_of_gyration_m: float
    effective_length_kl_m: float
    effective_length_basis: str
    local_elements_confirmed_non_slender: bool
    design_method: Literal["LRFD", "ASD"]
    axial_demand_center_n: float
    axial_demand_radius_n: float
    run_mode: Literal["shadow", "certified_pilot"] = "shadow"
    template_approved: bool = False

    def validated(self) -> "WColumnInput":
        for field in ("template_id", "template_version", "member_id",
                      "section_designation", "section_source", "section_record",
                      "effective_length_basis"):
            value = getattr(self, field)
            if not isinstance(value, str) or not value.strip():
                raise AssuranceInputError(f"{field.upper()}_REQUIRED")
        if self.section_family != "W":
            raise AssuranceInputError("ONLY_W_SHAPES_SUPPORTED")
        if self.design_method not in ("LRFD", "ASD"):
            raise AssuranceInputError("DESIGN_METHOD_UNSUPPORTED")
        if self.run_mode not in ("shadow", "certified_pilot"):
            raise AssuranceInputError("RUN_MODE_UNSUPPORTED")
        if self.local_elements_confirmed_non_slender is not True:
            raise AssuranceInputError("LOCAL_SLENDERNESS_CONFIRMATION_REQUIRED")
        if not isinstance(self.template_approved, bool):
            raise AssuranceInputError("TEMPLATE_APPROVAL_FLAG_INVALID")
        for field in ("fy_pa", "elastic_modulus_pa", "gross_area_m2",
                      "minimum_radius_of_gyration_m", "effective_length_kl_m"):
            _finite_positive(getattr(self, field), field.upper())
        center = _finite_positive(self.axial_demand_center_n, "AXIAL_DEMAND_CENTER")
        radius = self.axial_demand_radius_n
        if isinstance(radius, bool) or not isinstance(radius, (int, float)):
            raise AssuranceInputError("AXIAL_DEMAND_RADIUS_MUST_BE_NUMERIC")
        if not math.isfinite(float(radius)) or radius < 0.0:
            raise AssuranceInputError("AXIAL_DEMAND_RADIUS_INVALID")
        if center - float(radius) < 0.0:
            raise AssuranceInputError("AXIAL_DEMAND_INTERVAL_MUST_BE_NONNEGATIVE")
        return self


@dataclass(frozen=True)
class E3Reference:
    elastic_buckling_stress_pa: float
    fy_over_fe: float
    critical_stress_pa: float
    nominal_strength_n: float
    available_strength_n: float
    resistance_factor_or_safety_factor: float
    curve_branch: Literal["INELASTIC", "ELASTIC"]


@dataclass(frozen=True)
class DemandCell:
    lower_n: float
    upper_n: float
    dcr_lower: float
    dcr_upper: float
    verdict: Verdict


@dataclass(frozen=True)
class EnclosureResult:
    verdict: Verdict
    cells: tuple[DemandCell, ...]
    splits_used: int
    coverage_complete: bool
    lipschitz_constant_per_n: float
    dcr_upper_global: float
    reason: str


@dataclass(frozen=True)
class AssuranceResult:
    verdict: Verdict
    artifact_status: ARTIFACT_STATUS
    reference: E3Reference
    enclosure: EnclosureResult
    input_sha256: str
    evidence_sha256: str
    reconciliation: Mapping[str, float | bool | str]


def independent_e3_reference(data: WColumnInput) -> E3Reference:
    """Recompute E3 without importing or calling the Tessera production solver."""
    data.validated()
    slenderness = data.effective_length_kl_m / data.minimum_radius_of_gyration_m
    fe = (math.pi * math.pi * data.elastic_modulus_pa) / (slenderness * slenderness)
    ratio = data.fy_pa / fe
    if ratio <= 2.25:
        fcr = math.pow(0.658, ratio) * data.fy_pa
        branch: Literal["INELASTIC", "ELASTIC"] = "INELASTIC"
    else:
        fcr = 0.877 * fe
        branch = "ELASTIC"
    pn = fcr * data.gross_area_m2
    factor = 0.90 if data.design_method == "LRFD" else 1.67
    available = pn * factor if data.design_method == "LRFD" else pn / factor
    values = (fe, ratio, fcr, pn, available)
    if not all(math.isfinite(v) and v > 0.0 for v in values):
        raise AssuranceInputError("E3_REFERENCE_NONFINITE")
    return E3Reference(fe, ratio, fcr, pn, available, factor, branch)


def _classify(lower: float, upper: float, capacity: float) -> DemandCell:
    dcr_lo = lower / capacity
    dcr_hi = upper / capacity
    if dcr_hi <= 1.0:
        verdict: Verdict = "PASS"
    elif dcr_lo > 1.0:
        verdict = "FAIL"
    else:
        verdict = "ABSTAIN"
    return DemandCell(lower, upper, dcr_lo, dcr_hi, verdict)


def enclose_axial_demand(
    data: WColumnInput,
    available_strength_n: float,
    *,
    max_splits: int = 8,
    minimum_cell_width_n: float = 0.0,
) -> EnclosureResult:
    """Exact one-dimensional Lipschitz enclosure with bounded bisection.

    DCR(P)=P/Pc, so L=1/Pc exactly for fixed section/material/effective length.
    Cells partition the complete closed demand interval without gaps.
    """
    data.validated()
    capacity = _finite_positive(available_strength_n, "AVAILABLE_STRENGTH")
    if isinstance(max_splits, bool) or not isinstance(max_splits, int) or max_splits < 0:
        raise AssuranceInputError("MAX_SPLITS_INVALID")
    if (isinstance(minimum_cell_width_n, bool)
            or not isinstance(minimum_cell_width_n, (int, float))
            or not math.isfinite(float(minimum_cell_width_n))
            or minimum_cell_width_n < 0.0):
        raise AssuranceInputError("MINIMUM_CELL_WIDTH_INVALID")
    lo = float(data.axial_demand_center_n) - float(data.axial_demand_radius_n)
    hi = float(data.axial_demand_center_n) + float(data.axial_demand_radius_n)
    pending = [(lo, hi)]
    settled: list[DemandCell] = []
    splits = 0
    while pending:
        a, b = pending.pop(0)
        cell = _classify(a, b, capacity)
        if cell.verdict != "ABSTAIN":
            settled.append(cell)
            continue
        if splits >= max_splits or (b - a) <= minimum_cell_width_n or a == b:
            settled.append(cell)
            continue
        mid = a + (b - a) / 2.0
        if not (a < mid < b):
            settled.append(cell)
            continue
        pending[0:0] = [(a, mid), (mid, b)]
        splits += 1
    settled.sort(key=lambda item: (item.lower_n, item.upper_n))
    coverage = bool(settled) and settled[0].lower_n == lo and settled[-1].upper_n == hi
    if coverage:
        for left, right in zip(settled, settled[1:]):
            if left.upper_n != right.lower_n:
                coverage = False
                break
    if not coverage or any(cell.verdict == "ABSTAIN" for cell in settled):
        verdict: Verdict = "ABSTAIN"
        reason = "UNRESOLVED_OR_INCOMPLETE_ENCLOSURE"
    elif all(cell.verdict == "PASS" for cell in settled):
        verdict = "PASS"
        reason = "WHOLE_INTERVAL_WITHIN_AVAILABLE_STRENGTH"
    elif all(cell.verdict == "FAIL" for cell in settled):
        verdict = "FAIL"
        reason = "WHOLE_INTERVAL_EXCEEDS_AVAILABLE_STRENGTH"
    else:
        verdict = "ABSTAIN"
        reason = "INTERVAL_CONTAINS_PASS_AND_FAIL_REGIONS"
    return EnclosureResult(
        verdict, tuple(settled), splits, coverage, 1.0 / capacity,
        max(cell.dcr_upper for cell in settled), reason,
    )


def reconcile_production_result(
    data: WColumnInput,
    production_result: Mapping[str, Any],
    *,
    relative_tolerance: float = 1e-9,
) -> dict[str, float | bool | str]:
    """Compare production output against independently recomputed E3 quantities."""
    ref = independent_e3_reference(data)
    if (isinstance(relative_tolerance, bool)
            or not isinstance(relative_tolerance, (int, float))
            or not math.isfinite(float(relative_tolerance))
            or relative_tolerance < 0.0):
        raise AssuranceInputError("RECONCILIATION_TOLERANCE_INVALID")
    try:
        actual_capacity = float(production_result["available_strength_n"])
        actual_nominal = float(production_result["nominal_strength_n"])
        actual_dcr = float(production_result["demand_capacity_ratio"])
        actual_limit_state = production_result["limit_state"]
    except (KeyError, TypeError, ValueError) as exc:
        raise AssuranceInputError("PRODUCTION_RESULT_INCOMPLETE") from exc
    if not all(math.isfinite(v) for v in (actual_capacity, actual_nominal, actual_dcr)):
        raise AssuranceInputError("PRODUCTION_RESULT_NONFINITE")
    def close(a: float, b: float) -> bool:
        return abs(a - b) <= relative_tolerance * max(abs(a), abs(b), 1.0)
    expected_dcr = float(data.axial_demand_center_n) / ref.available_strength_n
    checks = {
        "available_strength_matches": close(actual_capacity, ref.available_strength_n),
        "nominal_strength_matches": close(actual_nominal, ref.nominal_strength_n),
        "center_dcr_matches": close(actual_dcr, expected_dcr),
        "limit_state_matches": actual_limit_state == "FLEXURAL_BUCKLING_E3",
    }
    return {
        **checks,
        "all_checks_pass": all(checks.values()),
        "expected_available_strength_n": ref.available_strength_n,
        "actual_available_strength_n": actual_capacity,
        "expected_center_dcr": expected_dcr,
        "actual_center_dcr": actual_dcr,
    }


def run_w_column_assurance(
    data: WColumnInput,
    production_result: Mapping[str, Any],
    *,
    max_splits: int = 8,
    minimum_cell_width_n: float = 0.0,
) -> AssuranceResult:
    data.validated()
    reference = independent_e3_reference(data)
    enclosure = enclose_axial_demand(
        data, reference.available_strength_n,
        max_splits=max_splits, minimum_cell_width_n=minimum_cell_width_n,
    )
    reconciliation = reconcile_production_result(data, production_result)
    verdict: Verdict = (
        enclosure.verdict
        if reconciliation["all_checks_pass"] is True
        else "ABSTAIN"
    )
    if verdict == "PASS" and data.run_mode == "certified_pilot" and data.template_approved:
        status: ARTIFACT_STATUS = "CERTIFIED"
    elif data.run_mode == "shadow":
        status = "SHADOW_ONLY"
    else:
        status = "DRAFT_UNVERIFIED"
    input_payload = asdict(data)
    input_hash = _canonical_hash(input_payload)
    evidence_payload = {
        "template_id": data.template_id,
        "template_version": data.template_version,
        "input_sha256": input_hash,
        "reference": asdict(reference),
        "enclosure": asdict(enclosure),
        "reconciliation": dict(reconciliation),
        "verdict": verdict,
        "artifact_status": status,
        "assurance_contract": "w-column-ghrs-cal/0.1",
    }
    return AssuranceResult(
        verdict, status, reference, enclosure, input_hash,
        _canonical_hash(evidence_payload), reconciliation,
    )
