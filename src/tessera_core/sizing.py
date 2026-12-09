"""Demonstration continuous area sizing for the canonical 2D truss.

The optimizer is a workflow proof of concept, not a design-code engine.
Every SLSQP candidate is rebuilt and solved in OpenSeesPy. The final candidate
is independently checked with the NumPy direct-stiffness reference.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from importlib.metadata import PackageNotFoundError, version
import math
import platform
from typing import Any

import scipy

import numpy as np
from scipy.optimize import minimize

from tessera_adapters.opensees_truss import compare_solvers, run_opensees
from .structural_model import TrussModel2D, TrussSection


@dataclass(frozen=True)
class TrussSizingProblem:
    """Explicit demonstration constraints; none are code-prescribed values."""

    area_min_m2: float = 2.0e-4
    area_max_m2: float = 3.0e-3
    max_loaded_node_vertical_displacement_m: float = 3.0e-3
    max_absolute_axial_stress_pa: float = 100.0e6
    optimizer_constraint_buffer_fraction: float = 1.0e-3
    max_iterations: int = 200
    ftol: float = 1.0e-9

    def validate(self) -> None:
        values = (
            self.area_min_m2,
            self.area_max_m2,
            self.max_loaded_node_vertical_displacement_m,
            self.max_absolute_axial_stress_pa,
            self.ftol,
        )
        if not all(math.isfinite(value) and value > 0.0 for value in values):
            raise ValueError("SIZING_LIMITS_MUST_BE_POSITIVE_FINITE")
        if self.area_min_m2 >= self.area_max_m2:
            raise ValueError("AREA_MIN_MUST_BE_LESS_THAN_AREA_MAX")
        if (
            not math.isfinite(self.optimizer_constraint_buffer_fraction)
            or not 0.0 <= self.optimizer_constraint_buffer_fraction < 1.0
        ):
            raise ValueError("OPTIMIZER_CONSTRAINT_BUFFER_FRACTION_INVALID")
        if self.max_iterations < 1:
            raise ValueError("MAX_ITERATIONS_MUST_BE_POSITIVE")


@dataclass(frozen=True)
class TrussSizingResult:
    optimizer_success: bool
    verified: bool
    status: str
    message: str
    areas_m2: tuple[float, ...]
    volume_m3: float
    loaded_node_vertical_displacement_m: float | None
    member_axial_stresses_pa: tuple[float, ...]
    candidate_count: int
    model_fingerprint: str
    candidate_model_fingerprint: str | None
    constraint_margins: dict[str, Any] | None
    solver_comparison: dict[str, Any] | None
    history: tuple[dict[str, Any], ...]
    problem_definition: dict[str, Any]
    software_versions: dict[str, str]
    optimizer_iterations: int
    optimizer_function_evaluations: int

    @property
    def success(self) -> bool:
        return self.optimizer_success and self.verified


def _model_with_member_areas(
    model: TrussModel2D, areas_m2: tuple[float, ...]
) -> TrussModel2D:
    """Create unique section records so each member has an independent area."""
    if len(areas_m2) != len(model.members):
        raise ValueError("AREA_VECTOR_LENGTH_MISMATCH")
    section_ids = tuple(f"POC02-MEMBER-{member.id}-AREA" for member in model.members)
    updated_members = tuple(
        replace(member, section_id=section_id)
        for member, section_id in zip(model.members, section_ids, strict=True)
    )
    sections = tuple(
        TrussSection(section_id, float(area))
        for section_id, area in zip(section_ids, areas_m2, strict=True)
    )
    return replace(model, members=updated_members, sections=sections)


def optimize_truss_areas(
    model: TrussModel2D,
    problem: TrussSizingProblem | None = None,
    initial_areas_m2: tuple[float, ...] | None = None,
) -> TrussSizingResult:
    """Minimize truss volume subject to demonstration displacement/stress limits.

    Objective: sum(member_length * member_area).
    Constraints: absolute vertical displacement at the loaded node and
    symmetric absolute axial stress limits for each member. The stress ceiling
    is only a numerical demonstration constraint; it is not buckling resistance
    or a design-code check.
    """
    cfg = problem or TrussSizingProblem()
    cfg.validate()
    model.validate()
    model.to_opensees_truss_adapter_dict()  # fail early for unsupported adapters

    count = len(model.members)
    if initial_areas_m2 is None:
        section_by_id = {section.id: section for section in model.sections}
        x0 = np.array(
            [section_by_id[member.section_id].area_m2 for member in model.members],
            dtype=float,
        )
    else:
        x0 = np.asarray(initial_areas_m2, dtype=float)
    if x0.shape != (count,) or not np.all(np.isfinite(x0)):
        raise ValueError("INITIAL_AREA_VECTOR_INVALID")
    if np.any(x0 < cfg.area_min_m2) or np.any(x0 > cfg.area_max_m2):
        raise ValueError("INITIAL_AREAS_OUTSIDE_BOUNDS")

    node_by_id = {node.id: node for node in model.nodes}
    lengths = np.array(
        [
            math.hypot(
                node_by_id[member.end_node].x_m - node_by_id[member.start_node].x_m,
                node_by_id[member.end_node].y_m - node_by_id[member.start_node].y_m,
            )
            for member in model.members
        ],
        dtype=float,
    )
    loaded_node = model.loads[0].node_id
    # Fixed characteristic volume keeps the three-member benchmark objective
    # gradient in a numerically stable range for SLSQP.
    objective_scale = 1.0e-2
    cache: dict[tuple[float, ...], dict[str, Any]] = {}
    history: list[dict[str, Any]] = []

    def evaluate(areas: np.ndarray) -> dict[str, Any]:
        key = tuple(float(value) for value in areas)
        if key in cache:
            return cache[key]
        try:
            candidate_model = _model_with_member_areas(model, key)
            adapter_model = candidate_model.to_opensees_truss_adapter_dict()
            response = run_opensees(adapter_model, adapter_model["load_N"])
            uy = float(response["displacements"][loaded_node][1])
            forces = np.array(
                [response["axial_forces"][member.id] for member in model.members],
                dtype=float,
            )
            stresses = np.abs(forces) / np.asarray(key, dtype=float)
            volume = float(np.dot(lengths, np.asarray(key, dtype=float)))
            # Optimize against a small, explicit interior buffer so the
            # numerical search does not terminate exactly on a response limit.
            # Reported physical margins below remain relative to the declared
            # user-supplied demonstration limits.
            buffer = cfg.optimizer_constraint_buffer_fraction
            displacement_target = (
                cfg.max_loaded_node_vertical_displacement_m * (1.0 - buffer)
            )
            stress_target = cfg.max_absolute_axial_stress_pa * (1.0 - buffer)
            constraints = np.concatenate(
                (
                    np.array([1.0 - abs(uy) / displacement_target]),
                    1.0 - stresses / stress_target,
                )
            )
            item = {
                "valid": True,
                "uy_m": uy,
                "stresses_pa": tuple(float(value) for value in stresses),
                "volume_m3": volume,
                "constraints": constraints,
            }
        except (
            ValueError,
            RuntimeError,
            FloatingPointError,
            np.linalg.LinAlgError,
            OverflowError,
        ) as exc:  # expected candidate-level numerical failures are infeasible
            item = {
                "valid": False,
                "error": f"{type(exc).__name__}: {exc}",
                "uy_m": None,
                "stresses_pa": (),
                "volume_m3": float("inf"),
                "constraints": np.full(count + 1, -1.0e6),
            }
        cache[key] = item
        history.append(
            {
                "areas_m2": list(key),
                "valid": item["valid"],
                "volume_m3": item["volume_m3"],
                "uy_m": item["uy_m"],
                "stresses_pa": list(item["stresses_pa"]),
                "error": item.get("error"),
            }
        )
        return item

    def objective(areas: np.ndarray) -> float:
        item = evaluate(areas)
        return item["volume_m3"] / objective_scale if item["valid"] else 1.0e9

    def objective_gradient(areas: np.ndarray) -> np.ndarray:
        # The volume objective is linear in member areas; provide its exact
        # gradient so SLSQP does not finite-difference this smooth term.
        return lengths / objective_scale

    def inequality_constraints(areas: np.ndarray) -> np.ndarray:
        return evaluate(areas)["constraints"]

    def inequality_constraints_jacobian(areas: np.ndarray) -> np.ndarray:
        # Central finite differences are more stable than SLSQP's default
        # forward differences for the OpenSees-evaluated response constraints.
        values = np.asarray(areas, dtype=float)
        jacobian = np.empty((count + 1, count), dtype=float)
        for index in range(count):
            step = max(1.0e-9, abs(values[index]) * 1.0e-4)
            lower = max(cfg.area_min_m2, values[index] - step)
            upper = min(cfg.area_max_m2, values[index] + step)
            lower_areas = values.copy()
            upper_areas = values.copy()
            lower_areas[index] = lower
            upper_areas[index] = upper
            jacobian[:, index] = (
                inequality_constraints(upper_areas)
                - inequality_constraints(lower_areas)
            ) / (upper - lower)
        return jacobian

    optimization = minimize(
        objective,
        x0,
        method="SLSQP",
        jac=objective_gradient,
        bounds=[(cfg.area_min_m2, cfg.area_max_m2)] * count,
        constraints=[{
            "type": "ineq",
            "fun": inequality_constraints,
            "jac": inequality_constraints_jacobian,
        }],
        options={"maxiter": cfg.max_iterations, "ftol": cfg.ftol, "disp": False},
    )

    selected_areas = tuple(float(value) for value in optimization.x)
    selected_array = np.asarray(selected_areas, dtype=float)
    selected_areas_valid = (
        selected_array.shape == (count,)
        and np.all(np.isfinite(selected_array))
        and np.all(selected_array >= cfg.area_min_m2)
        and np.all(selected_array <= cfg.area_max_m2)
    )
    final = (
        evaluate(selected_array)
        if selected_areas_valid
        else {
            "valid": False,
            "error": "OPTIMIZER_RETURNED_NONFINITE_OR_OUT_OF_BOUNDS_AREAS",
            "uy_m": None,
            "stresses_pa": (),
            "volume_m3": float("inf"),
            "constraints": np.full(count + 1, -1.0e6),
        }
    )
    feasible = (
        selected_areas_valid
        and final["valid"]
        and bool(np.all(final["constraints"] >= -1.0e-9))
    )
    comparison = None
    verified = False
    candidate_fingerprint = None
    constraint_margins = None
    selected_model = None
    if final["valid"] and selected_areas_valid:
        selected_model = _model_with_member_areas(model, selected_areas)
        candidate_fingerprint = selected_model.fingerprint()
        constraint_margins = {
            "area_lower_margins_m2": [float(area - cfg.area_min_m2) for area in selected_areas],
            "area_upper_margins_m2": [float(cfg.area_max_m2 - area) for area in selected_areas],
            "loaded_node_displacement_margin_m": float(
                cfg.max_loaded_node_vertical_displacement_m - abs(final["uy_m"])
            ),
            "member_absolute_stress_margins_pa": [
                float(cfg.max_absolute_axial_stress_pa - stress)
                for stress in final["stresses_pa"]
            ],
            "minimum_normalized_constraint_margin": float(np.min(final["constraints"])),
        }
    if feasible:
        selected_adapter = selected_model.to_opensees_truss_adapter_dict()
        comparison = compare_solvers(selected_adapter, selected_adapter["load_N"])
        verified = bool(comparison["passed"])

    optimizer_success = bool(optimization.success and feasible)
    if not selected_areas_valid:
        status = "OPTIMIZER_RETURNED_INVALID_CANDIDATE"
    elif not optimization.success:
        status = "OPTIMIZER_FAILED"
    elif not feasible:
        status = "CONSTRAINTS_NOT_SATISFIED"
    elif not verified:
        status = "INDEPENDENT_VERIFICATION_FAILED"
    else:
        status = "VERIFIED_DEMONSTRATION_CANDIDATE"

    try:
        openseespy_version = version("openseespy")
    except PackageNotFoundError:
        openseespy_version = "unknown"

    return TrussSizingResult(
        optimizer_success=optimizer_success,
        verified=verified,
        status=status,
        message=str(optimization.message),
        areas_m2=selected_areas,
        volume_m3=float(final["volume_m3"]),
        loaded_node_vertical_displacement_m=final["uy_m"],
        member_axial_stresses_pa=tuple(final["stresses_pa"]),
        candidate_count=len(history),
        model_fingerprint=model.fingerprint(),
        candidate_model_fingerprint=candidate_fingerprint,
        constraint_margins=constraint_margins,
        solver_comparison=comparison,
        history=tuple(history),
        problem_definition=asdict(cfg),
        software_versions={
            "python": platform.python_version(),
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "openseespy": openseespy_version,
        },
        optimizer_iterations=int(getattr(optimization, "nit", 0)),
        optimizer_function_evaluations=int(getattr(optimization, "nfev", 0)),
    )
