"""Production calculation for the bounded AISC 360-22 rolled-W F2 slice.

This module performs deterministic arithmetic after the input contract has
validated. It is not the independent verifier and does not emit CAL PASS.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import math

from .w_beam_f2_contract import WBeamF2Input, canonical_input_sha256


class WBeamF2CalculationError(ValueError):
    """Fail-closed calculation or applicability error."""


@dataclass(frozen=True)
class WBeamF2Result:
    input_sha256: str
    cb: float
    lambda_flange: float
    lambda_flange_p: float
    lambda_web: float
    lambda_web_p: float
    rts_m: float
    lp_m: float
    lr_m: float
    mp_nm: float
    ltb_branch: str
    mn_ltb_uncapped_nm: float | None
    fcr_pa: float | None
    mn_nm: float
    resistance_factor_or_safety_factor: float
    available_moment_nm: float
    required_moment_nm: float
    demand_capacity_ratio: float
    calculation_status: str = "CALCULATION_ONLY_PENDING_INDEPENDENT_VERIFICATION"

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


def _require_accepted_evidence(value: WBeamF2Input) -> None:
    evidence = (
        value.material_evidence,
        value.section_properties.evidence,
        value.moment_diagram_evidence,
        value.restraint_evidence,
    )
    if any(item.reviewer_disposition != "ACCEPTED" for item in evidence):
        raise WBeamF2CalculationError("REQUIRED_EVIDENCE_NOT_ACCEPTED")
    if value.cb_moment_diagram is not None:
        if value.cb_moment_diagram.source_result_sha256 != value.analysis_identity.result_sha256:
            raise WBeamF2CalculationError("CB_ANALYSIS_RESULT_HASH_MISMATCH")


def calculate_w_beam_f2(value: WBeamF2Input) -> WBeamF2Result:
    """Calculate F2 nominal/available flexural strength for one unbraced segment.

    Preconditions: input has been parsed as WBeamF2Input and all evidence
    dispositions required for calculation are ACCEPTED. This function does
    not independently verify the evidence or the section catalog.
    """
    _require_accepted_evidence(value)
    p = value.section_properties
    fy = value.fy_pa
    elastic_modulus = value.elastic_modulus_pa
    lb = value.unbraced_length_m

    if value.cb_moment_diagram is None:
        # Zero-demand segment: the moment-gradient factor is immaterial.
        cb = 1.0
    else:
        cb = value.cb_moment_diagram.cb_factor

    lambda_flange = p.bf_m / (2.0 * p.tf_m)
    lambda_flange_p = 0.38 * math.sqrt(elastic_modulus / fy)
    lambda_web = p.web_clear_height_m / p.tw_m
    lambda_web_p = 3.76 * math.sqrt(elastic_modulus / fy)

    if lambda_flange > lambda_flange_p or lambda_web > lambda_web_p:
        raise WBeamF2CalculationError("SECTION_OUTSIDE_COMPACT_F2_DOMAIN")

    mp = fy * p.Zx_m3
    rts_squared = math.sqrt(p.Iy_m4 * p.Cw_m6) / p.Sx_m3
    if not math.isfinite(rts_squared) or rts_squared <= 0.0:
        raise WBeamF2CalculationError("INVALID_RTS_RADICAND")
    rts = math.sqrt(rts_squared)
    lp = 1.76 * p.ry_m * math.sqrt(elastic_modulus / fy)

    ratio = p.J_m4 / (p.Sx_m3 * p.ho_m)
    inner = ratio * ratio + 6.76 * (0.7 * fy / elastic_modulus) ** 2
    lr_radicand = ratio + math.sqrt(inner)
    if inner < 0.0 or lr_radicand <= 0.0:
        raise WBeamF2CalculationError("INVALID_LR_RADICAND")
    lr = (
        1.95
        * rts
        * elastic_modulus
        / (0.7 * fy)
        * math.sqrt(lr_radicand)
    )
    if not all(math.isfinite(x) and x > 0.0 for x in (mp, rts, lp, lr)):
        raise WBeamF2CalculationError("NONFINITE_OR_NONPOSITIVE_F2_INTERMEDIATE")
    if lr <= lp:
        raise WBeamF2CalculationError("LR_MUST_EXCEED_LP")

    fcr = None
    mn_ltb_uncapped = None
    if lb <= lp:
        branch = "YIELDING_ONLY_LB_LE_LP"
        mn_ltb = mp
    elif lb <= lr:
        branch = "INELASTIC_LTB_F2_2"
        mn_ltb_uncapped = cb * (
            mp - (mp - 0.7 * fy * p.Sx_m3) * ((lb - lp) / (lr - lp))
        )
        if not math.isfinite(mn_ltb_uncapped) or mn_ltb_uncapped <= 0.0:
            raise WBeamF2CalculationError("INVALID_INELASTIC_LTB_STRENGTH")
        mn_ltb = min(mn_ltb_uncapped, mp)
    else:
        branch = "ELASTIC_LTB_F2_3_F2_4"
        lb_over_rts = lb / rts
        fcr = (
            cb
            * math.pi**2
            * elastic_modulus
            / (lb_over_rts**2)
            * math.sqrt(1.0 + 0.078 * ratio * lb_over_rts**2)
        )
        mn_ltb_uncapped = fcr * p.Sx_m3
        if not math.isfinite(mn_ltb_uncapped) or mn_ltb_uncapped <= 0.0:
            raise WBeamF2CalculationError("INVALID_ELASTIC_LTB_STRENGTH")
        mn_ltb = min(mn_ltb_uncapped, mp)

    mn = min(mp, mn_ltb)
    if value.design_method == "LRFD":
        factor = 0.90
        available = factor * mn
        required = value.mu_nm
    else:
        factor = 1.67
        available = mn / factor
        required = value.ma_nm
    if required is None or available <= 0.0:
        raise WBeamF2CalculationError("MISSING_DEMAND_OR_INVALID_AVAILABLE_STRENGTH")
    dcr = required / available
    if not math.isfinite(dcr):
        raise WBeamF2CalculationError("NONFINITE_DEMAND_CAPACITY_RATIO")

    return WBeamF2Result(
        input_sha256=canonical_input_sha256(value),
        cb=cb,
        lambda_flange=lambda_flange,
        lambda_flange_p=lambda_flange_p,
        lambda_web=lambda_web,
        lambda_web_p=lambda_web_p,
        rts_m=rts,
        lp_m=lp,
        lr_m=lr,
        mp_nm=mp,
        ltb_branch=branch,
        mn_ltb_uncapped_nm=mn_ltb_uncapped,
        fcr_pa=fcr,
        mn_nm=mn,
        resistance_factor_or_safety_factor=factor,
        available_moment_nm=available,
        required_moment_nm=required,
        demand_capacity_ratio=dcr,
    )
