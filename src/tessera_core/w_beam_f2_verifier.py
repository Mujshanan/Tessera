"""Independent F2 calculation verifier.

This file deliberately does not import the production calculator. It uses a
separately expressed calculation path and returns calculation agreement only.
It recomputes Cb from the supplied ordinates but does not parse the raw solver
result file or independently establish the continuous moment envelope; that
adapter/provenance check remains a separate gate. It cannot issue CAL PASS or
an Engineer-of-Record approval.
"""
from __future__ import annotations

import hashlib
import json
import math

from .w_beam_f2_contract import WBeamF2Input


class WBeamF2VerificationError(ValueError):
    """Raised when the evidence is insufficient for independent verification."""


def _canonical_hash(value: WBeamF2Input) -> str:
    normalized = value.model_dump(mode="json", exclude_none=True)
    raw = json.dumps(
        normalized,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _accepted(value: WBeamF2Input) -> None:
    evidence = [
        value.material_evidence,
        value.section_properties.evidence,
        value.moment_diagram_evidence,
        value.restraint_evidence,
    ]
    if any(item.reviewer_disposition != "ACCEPTED" for item in evidence):
        raise WBeamF2VerificationError("REQUIRED_EVIDENCE_NOT_ACCEPTED")
    if value.cb_moment_diagram is not None:
        if value.cb_moment_diagram.source_result_sha256 != value.analysis_identity.result_sha256:
            raise WBeamF2VerificationError("CB_RESULT_PROVENANCE_MISMATCH")


def verify_w_beam_f2(value: WBeamF2Input, claimed: dict[str, object]) -> dict[str, object]:
    """Recompute and compare the claimed result without calling production code."""
    _accepted(value)
    s = value.section_properties
    fy, e, lb = value.fy_pa, value.elastic_modulus_pa, value.unbraced_length_m

    if value.cb_moment_diagram is None:
        cb = 1.0
    else:
        diagram = value.cb_moment_diagram
        # Re-evaluate F1-1 here instead of consuming the model's cb_factor property.
        m0 = diagram.m_max_abs_nm
        ma = diagram.m_quarter_abs_nm
        mb = diagram.m_midspan_abs_nm
        mc = diagram.m_three_quarter_abs_nm
        cb = (12.5 * m0) / math.fsum((2.5 * m0, 3.0 * ma, 4.0 * mb, 3.0 * mc))

    flange_ratio = s.bf_m / (2.0 * s.tf_m)
    web_ratio = s.h_b4_m / s.tw_m
    slenderness_scale = math.sqrt(e / fy)
    flange_limit = 0.38 * slenderness_scale
    web_limit = 3.76 * slenderness_scale
    if flange_ratio > flange_limit or web_ratio > web_limit:
        raise WBeamF2VerificationError("SECTION_OUTSIDE_COMPACT_F2_DOMAIN")

    mp = s.Zx_m3 * fy
    rts = math.sqrt(math.sqrt(s.Iy_m4 * s.Cw_m6) / s.Sx_m3)
    lp = 1.76 * s.ry_m * slenderness_scale
    torsion_ratio = s.J_m4 / (s.Sx_m3 * s.ho_m)
    lr_inner = (
        torsion_ratio**2
        + 6.76 * (0.7 * fy / e) ** 2
    )
    lr = (
        1.95 * rts * e / (0.7 * fy)
        * math.sqrt(torsion_ratio + math.sqrt(lr_inner))
    )
    if not all(math.isfinite(v) and v > 0.0 for v in (mp, rts, lp, lr)):
        raise WBeamF2VerificationError("INVALID_F2_INTERMEDIATE")
    if lr <= lp:
        raise WBeamF2VerificationError("LR_NOT_GREATER_THAN_LP")

    if lb <= lp:
        branch = "YIELDING_ONLY_LB_LE_LP"
        mn_uncapped = None
        fcr = None
        mn = mp
    elif lb <= lr:
        branch = "INELASTIC_LTB_F2_2"
        mn_uncapped = cb * (
            mp - (mp - 0.7 * fy * s.Sx_m3) * (lb - lp) / (lr - lp)
        )
        if mn_uncapped <= 0.0 or not math.isfinite(mn_uncapped):
            raise WBeamF2VerificationError("INVALID_INELASTIC_LTB_STRENGTH")
        fcr = None
        mn = min(mp, mn_uncapped)
    else:
        branch = "ELASTIC_LTB_F2_3_F2_4"
        slenderness = lb / rts
        fcr = (
            cb * math.pi**2 * e / (slenderness * slenderness)
            * math.sqrt(1.0 + 0.078 * torsion_ratio * slenderness * slenderness)
        )
        mn_uncapped = fcr * s.Sx_m3
        if mn_uncapped <= 0.0 or not math.isfinite(mn_uncapped):
            raise WBeamF2VerificationError("INVALID_ELASTIC_LTB_STRENGTH")
        mn = min(mp, mn_uncapped)

    if value.design_method == "LRFD":
        factor = 0.90
        available = factor * mn
        demand = value.mu_nm
    else:
        factor = 1.67
        available = mn / factor
        demand = value.ma_nm
    if demand is None or available <= 0.0:
        raise WBeamF2VerificationError("DEMAND_OR_AVAILABLE_STRENGTH_INVALID")
    dcr = demand / available

    expected: dict[str, object] = {
        "input_sha256": _canonical_hash(value),
        "cb": cb,
        "lambda_flange": flange_ratio,
        "lambda_flange_p": flange_limit,
        "lambda_web": web_ratio,
        "lambda_web_p": web_limit,
        "rts_m": rts,
        "lp_m": lp,
        "lr_m": lr,
        "mp_nm": mp,
        "ltb_branch": branch,
        "mn_ltb_uncapped_nm": mn_uncapped,
        "fcr_pa": fcr,
        "mn_nm": mn,
        "resistance_factor_or_safety_factor": factor,
        "available_moment_nm": available,
        "required_moment_nm": demand,
        "demand_capacity_ratio": dcr,
    }

    comparisons: dict[str, bool] = {}
    for key, expected_value in expected.items():
        actual = claimed.get(key)
        if isinstance(expected_value, (int, float)) and not isinstance(expected_value, bool):
            comparisons[key] = (
                isinstance(actual, (int, float))
                and math.isclose(
                    float(actual),
                    float(expected_value),
                    rel_tol=1e-9,
                    abs_tol=1e-10,
                )
            )
        else:
            comparisons[key] = actual == expected_value

    agrees = all(comparisons.values())
    return {
        "verifier": "W_BEAM_F2_INDEPENDENT_001",
        "independent_calculation_agrees": agrees,
        "status": (
            "INDEPENDENT_CALCULATION_AGREES"
            if agrees
            else "INDEPENDENT_CALCULATION_DISAGREEMENT"
        ),
        "checks": comparisons,
        "engineering_approval": "NOT_PROVIDED",
        "cal_disposition": "NOT_ISSUED_BY_THIS_VERIFIER",
    }


def verify_continuous_cb_profile(
    result: object,
    handoff: object,
    *,
    analysis_identity: object,
    member_id: str,
    segment_id: str,
    segment_start_m: float,
    segment_end_m: float,
    expected_local_axis_id: str,
    expected_units: str,
) -> dict[str, object]:
    """Independently recompute exact-profile F1-1 evidence from interval data.

    This path does not call the recovery result's moment_at or F1-1 methods,
    nor the production adapter's interpolation/root helpers. It verifies
    solver/member/load/axis identity, profile coverage, the four F1-1 values,
    and the canonical profile evidence digest. It is calculation evidence,
    not source authentication or engineering approval.
    """
    provenance = getattr(result, "provenance", None)
    if provenance is None:
        raise WBeamF2VerificationError("CONTINUOUS_PROFILE_PROVENANCE_MISSING")
    identity_tuple = (
        getattr(provenance, "solver", None),
        getattr(provenance, "solver_version", None),
        getattr(provenance, "model_fingerprint_sha256", None),
        getattr(provenance, "analysis_result_sha256", None),
        getattr(provenance, "load_combination_id", None),
        getattr(provenance, "member_id", None),
        getattr(provenance, "moment_component", None),
        getattr(provenance, "units", None),
        getattr(provenance, "local_axis_id", None),
    )
    expected_tuple = (
        getattr(analysis_identity, "solver", None),
        getattr(analysis_identity, "solver_version", None),
        getattr(analysis_identity, "model_fingerprint_sha256", None),
        getattr(analysis_identity, "result_sha256", None),
        getattr(analysis_identity, "load_combination_id", None),
        member_id,
        "LOCAL_MAJOR_AXIS_MX",
        expected_units,
        expected_local_axis_id,
    )
    if identity_tuple != expected_tuple:
        raise WBeamF2VerificationError("CONTINUOUS_PROFILE_IDENTITY_MISMATCH")
    if getattr(provenance, "formulation_id", None) != "EULER_BERNOULLI_2D_EQUILIBRIUM_RECOVERY_0.1":
        raise WBeamF2VerificationError("CONTINUOUS_PROFILE_FORMULATION_UNSUPPORTED")
    if expected_units not in ("N,m", "kN,m"):
        raise WBeamF2VerificationError("CONTINUOUS_PROFILE_UNITS_UNSUPPORTED")
    a, b = float(segment_start_m), float(segment_end_m)
    if not (math.isfinite(a) and math.isfinite(b) and 0.0 <= a < b):
        raise WBeamF2VerificationError("CONTINUOUS_PROFILE_SEGMENT_INVALID")

    intervals = tuple(getattr(result, "moment_intervals", ()))
    if not intervals:
        raise WBeamF2VerificationError("CONTINUOUS_PROFILE_INTERVALS_EMPTY")

    def number(obj: object, field: str) -> float:
        value = getattr(obj, field)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
            raise WBeamF2VerificationError("CONTINUOUS_PROFILE_NONFINITE_OR_NONNUMERIC")
        return float(value)

    def m_at(interval: object, x: float) -> float:
        s = x - number(interval, "x_start")
        return (
            number(interval, "start_moment")
            + number(interval, "start_shear") * s
            - 0.5 * number(interval, "q0") * s * s
            - number(interval, "q1") * s * s * s / 6.0
        )

    def m_at_x(x: float) -> float:
        for interval in intervals:
            if number(interval, "x_start") <= x <= number(interval, "x_end"):
                return m_at(interval, x)
        raise WBeamF2VerificationError("CONTINUOUS_PROFILE_QUERY_NOT_COVERED")

    full_cursor = 0.0
    for interval in intervals:
        x0, x1 = number(interval, "x_start"), number(interval, "x_end")
        if x1 <= x0:
            raise WBeamF2VerificationError("CONTINUOUS_PROFILE_INTERVAL_BOUNDS_INVALID")
        if abs(x0 - full_cursor) > 1e-9:
            raise WBeamF2VerificationError("CONTINUOUS_PROFILE_PARTITION_GAP_OR_OVERLAP")
        full_cursor = x1
    if abs(full_cursor - number(result, "member_length")) > 1e-9:
        raise WBeamF2VerificationError("CONTINUOUS_PROFILE_PARTITION_DOES_NOT_COVER_MEMBER")

    cursor = a
    extrema = [abs(m_at_x(a)), abs(m_at_x(b))]
    for interval in intervals:
        x0, x1 = number(interval, "x_start"), number(interval, "x_end")
        if x1 <= a or x0 >= b:
            continue
        left, right = max(a, x0), min(b, x1)
        if left > cursor + 1e-9:
            raise WBeamF2VerificationError("CONTINUOUS_PROFILE_GAP")
        if left < cursor - 1e-9:
            raise WBeamF2VerificationError("CONTINUOUS_PROFILE_OVERLAP")
        v0, q0, q1 = (
            number(interval, "start_shear"),
            number(interval, "q0"),
            number(interval, "q1"),
        )
        # Solve V(s)=v0-q0*s-q1*s^2/2 independently of the recovery module.
        aa, bb, cc = -0.5 * q1, -q0, v0
        roots: tuple[float, ...]
        if abs(aa) < 1e-14:
            roots = () if abs(bb) < 1e-14 else (-cc / bb,)
        else:
            disc = bb * bb - 4.0 * aa * cc
            roots = () if disc < 0.0 else (
                (-bb - math.sqrt(disc)) / (2.0 * aa),
                (-bb + math.sqrt(disc)) / (2.0 * aa),
            )
        for root in roots:
            x = x0 + root
            if left + 1e-9 < x < right - 1e-9:
                extrema.append(abs(m_at(interval, x)))
        cursor = max(cursor, right)
    if cursor < b - 1e-9:
        raise WBeamF2VerificationError("CONTINUOUS_PROFILE_SEGMENT_NOT_COVERED")

    length = b - a
    raw_values = (
        max(extrema),
        abs(m_at_x(a + 0.25 * length)),
        abs(m_at_x(a + 0.50 * length)),
        abs(m_at_x(a + 0.75 * length)),
    )
    scale = 1000.0 if expected_units == "kN,m" else 1.0
    expected_values = tuple(value * scale for value in raw_values)
    cb = getattr(handoff, "cb_evidence")
    claimed_values = (
        cb.m_max_abs_nm,
        cb.m_quarter_abs_nm,
        cb.m_midspan_abs_nm,
        cb.m_three_quarter_abs_nm,
    )
    numeric_checks = {
        name: isinstance(actual, (int, float))
        and math.isclose(float(actual), expected, rel_tol=1e-9, abs_tol=1e-10)
        for name, actual, expected in zip(
            ("m_max", "m_quarter", "m_midspan", "m_three_quarter"),
            claimed_values,
            expected_values,
        )
    }
    identity_checks = {
        "source_result_sha256": cb.source_result_sha256 == analysis_identity.result_sha256,
        "segment_id": cb.segment_id == segment_id,
        "segment_start": math.isclose(cb.unbraced_segment_start_m, a, rel_tol=0.0, abs_tol=1e-12),
        "segment_end": math.isclose(cb.unbraced_segment_end_m, b, rel_tol=0.0, abs_tol=1e-12),
    }
    profile = {
        "schema": "tessera.continuous_moment_profile.v1",
        "member_length_m": number(result, "member_length"),
        "identity": {
            name: getattr(provenance, name)
            for name in (
                "model_artifact_sha256", "model_fingerprint_sha256",
                "geometry_sha256", "load_sha256", "end_actions_sha256",
                "analysis_result_sha256", "solver", "solver_version",
                "member_id", "load_combination_id", "moment_component",
                "units", "local_axis_id", "formulation_id",
            )
        },
        "intervals": [
            {
                "x_start": number(item, "x_start"),
                "x_end": number(item, "x_end"),
                "start_shear": number(item, "start_shear"),
                "start_moment": number(item, "start_moment"),
                "q0": number(item, "q0"),
                "q1": number(item, "q1"),
            }
            for item in intervals
        ],
    }
    profile["segment"] = {"id": segment_id, "start_m": a, "end_m": b}
    raw = json.dumps(
        profile, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()
    digest_checks = {
        "profile_sha256": getattr(handoff, "profile_sha256", None) == digest,
        "source_evidence_sha256": getattr(
            getattr(handoff, "profile_evidence", None), "source_sha256", None
        ) == digest,
    }
    checks = {**numeric_checks, **identity_checks, **digest_checks}
    agrees = all(checks.values())
    return {
        "verifier": "CONTINUOUS_MOMENT_PROFILE_INDEPENDENT_001",
        "independent_profile_agrees": agrees,
        "status": "EXACT_PROFILE_VERIFIED" if agrees else "EXACT_PROFILE_DISAGREEMENT",
        "checks": checks,
        "engineering_approval": "NOT_PROVIDED",
        "cal_disposition": "NOT_ISSUED_BY_THIS_VERIFIER",
    }
