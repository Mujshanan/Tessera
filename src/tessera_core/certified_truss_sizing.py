"""Closed-form certification reference for Tessera's symmetric 3-bar truss.

This module is restricted to the pinned 4 m x 3 m determinate benchmark:
P=100 kN, E=200 GPa, equal 100 MPa absolute axial-stress ceiling,
and equal member-area bounds. It is an analytical benchmark, not a
design-code check or a general truss optimizer.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

P_N = 100_000.0
E_PA = 200.0e9
STRESS_LIMIT_PA = 100.0e6
AREA_MIN_M2 = 2.0e-4
AREA_MAX_M2 = 3.0e-3

MEMBER_LENGTHS_M = (4.0, math.sqrt(13.0), math.sqrt(13.0))
# Tension positive: bottom chord in tension; both diagonals in compression.
MEMBER_FORCES_N = (
    P_N / 3.0,
    -P_N * math.sqrt(13.0) / 6.0,
    -P_N * math.sqrt(13.0) / 6.0,
)
STRESS_MINIMUM_AREAS_M2 = tuple(
    abs(force) / STRESS_LIMIT_PA for force in MEMBER_FORCES_N
)
REFERENCE_DISPLACEMENT_M = 17.0 / 6000.0
REFERENCE_VOLUME_M3 = 17.0 / 3000.0
MEMBER_VOLUME_WEIGHTS_M3 = tuple(
    length * area
    for length, area in zip(
        MEMBER_LENGTHS_M, STRESS_MINIMUM_AREAS_M2, strict=True
    )
)
BOTTOM_AREA_RATIO_MAX = AREA_MAX_M2 / STRESS_MINIMUM_AREAS_M2[0]
DIAGONAL_AREA_RATIO_MAX = AREA_MAX_M2 / STRESS_MINIMUM_AREAS_M2[1]
FIRST_DIAGONAL_CAP_DISPLACEMENT_M = (
    REFERENCE_DISPLACEMENT_M / DIAGONAL_AREA_RATIO_MAX
)
# At the true feasibility boundary every member reaches AREA_MAX_M2.
# In normalized variables x_i=A_i/A_i0, delta=(delta0/V0)*sum(w_i/x_i).
MIN_FEASIBLE_DISPLACEMENT_M = (
    REFERENCE_DISPLACEMENT_M
    / REFERENCE_VOLUME_M3
    * sum(
        weight / (AREA_MAX_M2 / area0)
        for weight, area0 in zip(
            MEMBER_VOLUME_WEIGHTS_M3, STRESS_MINIMUM_AREAS_M2, strict=True
        )
    )
)


@dataclass(frozen=True)
class ClosedFormOptimum:
    allowable_displacement_m: float
    areas_m2: tuple[float, float, float]
    volume_m3: float
    predicted_vertical_displacement_m: float
    active_scale: float
    shadow_price_volume_per_m: float | None
    shadow_price_interval_volume_per_m: tuple[float, float] | None
    shadow_price_status: str
    global_lower_bound_volume_m3: float
    optimality_gap_m3: float
    feasible: bool
    model_scope: str = "TESSERA-TRUSS-3BAR-001"


@dataclass(frozen=True)
class CandidateCertificate:
    areas_m2: tuple[float, float, float]
    volume_m3: float
    predicted_vertical_displacement_m: float
    member_stresses_pa: tuple[float, float, float]
    displacement_sensitivities_m_per_m2: tuple[float, float, float]
    feasible: bool
    global_lower_bound_volume_m3: float | None
    optimality_gap_m3: float | None
    violations: tuple[str, ...]


def _positive_finite(value: float, name: str) -> float:
    value = float(value)
    if not math.isfinite(value) or value <= 0.0:
        raise ValueError(f"{name}_MUST_BE_POSITIVE_FINITE")
    return value


def displacement_from_areas(areas_m2: tuple[float, ...]) -> float:
    """Downward apex displacement from Castigliano/unit-load identity.

    For this statically determinate truss, member axial forces are independent
    of area. The unit-load identity gives
    sum(N_i^2 L_i/(E P A_i)); the applied load P appears once in the
    denominator because the unit-load work is divided by P.
    """
    if len(areas_m2) != 3:
        raise ValueError("AREA_VECTOR_LENGTH_MISMATCH")
    areas = tuple(_positive_finite(a, "AREA") for a in areas_m2)
    return sum(
        force * force * length / (E_PA * P_N * area)
        for force, length, area in zip(
            MEMBER_FORCES_N, MEMBER_LENGTHS_M, areas, strict=True
        )
    )


def displacement_area_sensitivities(
    areas_m2: tuple[float, ...],
) -> tuple[float, float, float]:
    """Exact partial derivatives of apex displacement with respect to A_i."""
    if len(areas_m2) != 3:
        raise ValueError("AREA_VECTOR_LENGTH_MISMATCH")
    areas = tuple(_positive_finite(a, "AREA") for a in areas_m2)
    return tuple(
        -force * force * length / (E_PA * P_N * area * area)
        for force, length, area in zip(
            MEMBER_FORCES_N, MEMBER_LENGTHS_M, areas, strict=True
        )
    )


def closed_form_optimum(
    allowable_displacement_m: float,
) -> ClosedFormOptimum:
    """Return the global optimum for the pinned benchmark and stated bounds.

    The exact optimum has three regimes:
      * delta >= delta0: the stress-minimum reference areas are optimal.
      * delta_cap <= delta < delta0: common scaling is optimal by the
        weighted-product lower bound and all area caps remain inactive.
      * delta_min <= delta < delta_cap: both diagonals are capped at AREA_MAX;
        the bottom chord is sized from the active displacement equation.
    The true feasibility boundary occurs when all three areas reach AREA_MAX.
    The first diagonal-cap threshold is not the feasibility boundary.
    """
    delta = _positive_finite(
        allowable_displacement_m, "ALLOWABLE_DISPLACEMENT"
    )
    area_tol = 1.0e-12
    if delta < MIN_FEASIBLE_DISPLACEMENT_M * (1.0 - 1.0e-12):
        raise ValueError("ALLOWABLE_DISPLACEMENT_INFEASIBLE_UNDER_AREA_BOUNDS")

    if delta >= REFERENCE_DISPLACEMENT_M:
        scale = 1.0
        areas = STRESS_MINIMUM_AREAS_M2
    elif delta >= FIRST_DIAGONAL_CAP_DISPLACEMENT_M:
        scale = REFERENCE_DISPLACEMENT_M / delta
        areas = tuple(a * scale for a in STRESS_MINIMUM_AREAS_M2)
    else:
        # KKT regime after both diagonals hit their upper bounds.
        # delta = (delta0/V0) * (w1/x1 + 2*w2/Udiag).
        bottom_ratio = MEMBER_VOLUME_WEIGHTS_M3[0] / (
            (REFERENCE_VOLUME_M3 / REFERENCE_DISPLACEMENT_M)
            * delta
            - 2.0 * MEMBER_VOLUME_WEIGHTS_M3[1] / DIAGONAL_AREA_RATIO_MAX
        )
        scale = bottom_ratio
        areas = (
            STRESS_MINIMUM_AREAS_M2[0] * bottom_ratio,
            AREA_MAX_M2,
            AREA_MAX_M2,
        )

    feasible = all(
        AREA_MIN_M2 - area_tol <= a <= AREA_MAX_M2 + area_tol
        for a in areas
    )
    if not feasible:
        raise ValueError("INTERNAL_OPTIMUM_OUTSIDE_AREA_BOUNDS")

    volume = sum(
        length * area
        for length, area in zip(MEMBER_LENGTHS_M, areas, strict=True)
    )
    predicted_delta = displacement_from_areas(areas)
    if delta >= REFERENCE_DISPLACEMENT_M:
        lower_bound = REFERENCE_VOLUME_M3
    elif delta >= FIRST_DIAGONAL_CAP_DISPLACEMENT_M:
        lower_bound = REFERENCE_VOLUME_M3 * REFERENCE_DISPLACEMENT_M / delta
    else:
        # In the diagonal-cap regime the common-scaling Cauchy bound is
        # no longer tight; the capped KKT value is the active lower bound.
        lower_bound = volume
    gap = volume - lower_bound

    if delta < REFERENCE_DISPLACEMENT_M:
        if delta >= FIRST_DIAGONAL_CAP_DISPLACEMENT_M:
            shadow = (
                REFERENCE_VOLUME_M3
                * REFERENCE_DISPLACEMENT_M
                / (delta * delta)
            )
            shadow_status = "UNIQUE_ACTIVE_COMMON_SCALE_REGIME"
        else:
            shadow = 2.0 * scale * scale
            shadow_status = "UNIQUE_ACTIVE_DIAGONAL_CAP_REGIME"
        shadow_interval = None
    elif delta > REFERENCE_DISPLACEMENT_M:
        shadow = 0.0
        shadow_interval = None
        shadow_status = "INACTIVE_SERVICEABILITY_CONSTRAINT"
    else:
        shadow = None
        shadow_interval = (
            0.0,
            REFERENCE_VOLUME_M3 / REFERENCE_DISPLACEMENT_M,
        )
        shadow_status = "NONDIFFERENTIABLE_ACTIVE_SET_KINK"

    return ClosedFormOptimum(
        allowable_displacement_m=delta,
        areas_m2=areas,
        volume_m3=volume,
        predicted_vertical_displacement_m=predicted_delta,
        active_scale=scale,
        shadow_price_volume_per_m=shadow,
        shadow_price_interval_volume_per_m=shadow_interval,
        shadow_price_status=shadow_status,
        global_lower_bound_volume_m3=lower_bound,
        optimality_gap_m3=gap,
        feasible=True,
    )


def certify_candidate(
    areas_m2: tuple[float, ...],
    allowable_displacement_m: float,
) -> CandidateCertificate:
    """Check a candidate against the benchmark constraints and exact bound."""
    delta = _positive_finite(
        allowable_displacement_m, "ALLOWABLE_DISPLACEMENT"
    )
    if len(areas_m2) != 3:
        raise ValueError("AREA_VECTOR_LENGTH_MISMATCH")
    areas = tuple(_positive_finite(a, "AREA") for a in areas_m2)
    stresses = tuple(
        abs(force) / area
        for force, area in zip(MEMBER_FORCES_N, areas, strict=True)
    )
    displacement = displacement_from_areas(areas)
    sensitivities = displacement_area_sensitivities(areas)
    volume = sum(
        length * area
        for length, area in zip(MEMBER_LENGTHS_M, areas, strict=True)
    )

    violations: list[str] = []
    area_tol = 1.0e-12
    if any(a < AREA_MIN_M2 - area_tol or a > AREA_MAX_M2 + area_tol for a in areas):
        violations.append("AREA_BOUNDS")
    if any(s > STRESS_LIMIT_PA for s in stresses):
        violations.append("AXIAL_STRESS")
    if displacement > delta:
        violations.append("SERVICEABILITY")

    lower_bound: float | None = None
    gap: float | None = None
    if not violations:
        optimum = closed_form_optimum(delta)
        lower_bound = optimum.global_lower_bound_volume_m3
        gap = volume - lower_bound
        if gap < -1.0e-10:
            violations.append("CANDIDATE_BELOW_PROVEN_GLOBAL_LOWER_BOUND")

    return CandidateCertificate(
        areas_m2=areas,
        volume_m3=volume,
        predicted_vertical_displacement_m=displacement,
        member_stresses_pa=stresses,
        displacement_sensitivities_m_per_m2=sensitivities,
        feasible=not violations,
        global_lower_bound_volume_m3=lower_bound,
        optimality_gap_m3=gap,
        violations=tuple(violations),
    )
