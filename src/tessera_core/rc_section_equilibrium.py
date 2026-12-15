"""Damped Newton equilibrium solver for the generic section-response model.

This is a numerical equilibrium utility, not a code resistance check. It
solves for a plane-strain state whose computed N, Mx and My match targets.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

from tessera_core.rc_column import RCColumnDesignInput
from tessera_core.rc_section_response import (
    PiecewiseLinearCurve,
    SectionResponse,
    evaluate_section_response,
)


class SectionEquilibriumError(RuntimeError):
    """Raised when section equilibrium cannot be established."""


@dataclass(frozen=True)
class SectionEquilibriumResult:
    axial_strain: float
    curvature_x_per_mm: float
    curvature_y_per_mm: float
    response: SectionResponse
    iterations: int
    residual_axial_kN: float
    residual_mx_kNm: float
    residual_my_kNm: float


def _solve_3x3(matrix: list[list[float]], rhs: list[float]) -> list[float]:
    a = [row[:] + [value] for row, value in zip(matrix, rhs)]
    for col in range(3):
        pivot = max(range(col, 3), key=lambda row: abs(a[row][col]))
        if abs(a[pivot][col]) < 1e-18:
            raise SectionEquilibriumError("EQUILIBRIUM_JACOBIAN_SINGULAR")
        a[col], a[pivot] = a[pivot], a[col]
        scale = a[col][col]
        for j in range(col, 4):
            a[col][j] /= scale
        for row in range(3):
            if row == col:
                continue
            factor = a[row][col]
            for j in range(col, 4):
                a[row][j] -= factor * a[col][j]
    return [a[i][3] for i in range(3)]


def solve_section_equilibrium(
    design: RCColumnDesignInput,
    *,
    concrete_curve: PiecewiseLinearCurve,
    steel_curve: PiecewiseLinearCurve,
    target_axial_kN: float,
    target_mx_kNm: float,
    target_my_kNm: float,
    initial_state: tuple[float, float, float] = (0.0001, 0.0, 0.0),
    fibres_x: int = 60,
    fibres_y: int = 60,
    max_iterations: int = 40,
    axial_tolerance_kN: float = 0.05,
    moment_tolerance_kNm: float = 0.01,
) -> SectionEquilibriumResult:
    targets = (target_axial_kN, target_mx_kNm, target_my_kNm)
    if not all(math.isfinite(v) for v in targets + initial_state):
        raise ValueError("EQUILIBRIUM_INPUT_NONFINITE")
    if min(axial_tolerance_kN, moment_tolerance_kNm) <= 0:
        raise ValueError("EQUILIBRIUM_TOLERANCE_MUST_BE_POSITIVE")
    if max_iterations < 1:
        raise ValueError("EQUILIBRIUM_MAX_ITERATIONS_INVALID")

    state = list(initial_state)
    steps = (1e-7, 1e-9, 1e-9)

    def evaluate(values: list[float]) -> SectionResponse:
        return evaluate_section_response(
            design,
            concrete_curve=concrete_curve,
            steel_curve=steel_curve,
            axial_strain=values[0],
            curvature_x_per_mm=values[1],
            curvature_y_per_mm=values[2],
            fibres_x=fibres_x,
            fibres_y=fibres_y,
        )

    def residual(response: SectionResponse) -> list[float]:
        return [
            response.axial_kN - target_axial_kN,
            response.mx_kNm - target_mx_kNm,
            response.my_kNm - target_my_kNm,
        ]

    def norm(values: list[float]) -> float:
        return max(
            abs(values[0]) / axial_tolerance_kN,
            abs(values[1]) / moment_tolerance_kNm,
            abs(values[2]) / moment_tolerance_kNm,
        )

    for iteration in range(max_iterations + 1):
        current = evaluate(state)
        r = residual(current)
        current_norm = norm(r)
        if current_norm <= 1.0:
            return SectionEquilibriumResult(
                axial_strain=state[0],
                curvature_x_per_mm=state[1],
                curvature_y_per_mm=state[2],
                response=current,
                iterations=iteration,
                residual_axial_kN=r[0],
                residual_mx_kNm=r[1],
                residual_my_kNm=r[2],
            )
        if iteration == max_iterations:
            break

        jacobian = [[0.0] * 3 for _ in range(3)]
        for column in range(3):
            perturbed = state[:]
            perturbed[column] += steps[column]
            rp = residual(evaluate(perturbed))
            for row in range(3):
                jacobian[row][column] = (rp[row] - r[row]) / steps[column]

        delta = _solve_3x3(jacobian, [-value for value in r])
        accepted = False
        damping = 1.0
        while damping >= 1.0 / 128.0:
            candidate = [state[i] + damping * delta[i] for i in range(3)]
            try:
                candidate_norm = norm(residual(evaluate(candidate)))
            except ValueError:
                candidate_norm = math.inf
            if math.isfinite(candidate_norm) and candidate_norm < current_norm:
                state = candidate
                accepted = True
                break
            damping *= 0.5
        if not accepted:
            raise SectionEquilibriumError("EQUILIBRIUM_LINE_SEARCH_FAILED")

    raise SectionEquilibriumError("EQUILIBRIUM_DID_NOT_CONVERGE")
