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
