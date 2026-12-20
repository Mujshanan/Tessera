"""COT-02 convex compliance sizing and certificate transport prototype.

Scope: linear-elastic, geometrically fixed, statically stable truss; one
vertical point load; positive member areas; volume objective; one vertical
displacement limit; strictly interior area bounds. No stress/code checks.

The compliance map F.T @ K(A)^-1 @ F is convex for affine SPD K(A).
Therefore primal feasibility + dual feasibility + KKT stationarity and
complementarity are sufficient for global optimality in this restricted model.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import math
from typing import Any

import numpy as np
from scipy.optimize import minimize


@dataclass(frozen=True)
class COT02Problem:
    area_min_m2: float = 2.0e-4
    area_max_m2: float = 3.0e-3
    max_vertical_displacement_m: float = 1.0e-3
    tolerance: float = 2.0e-7
    revision_id: str = "COT02-R0"

    def validate(self) -> None:
        values = (
            self.area_min_m2,
            self.area_max_m2,
            self.max_vertical_displacement_m,
            self.tolerance,
        )
        if not all(math.isfinite(v) and v > 0.0 for v in values):
            raise ValueError("COT02_PROBLEM_VALUES_MUST_BE_POSITIVE_FINITE")
        if not isinstance(self.revision_id, str) or not self.revision_id.strip():
            raise ValueError("COT02_REVISION_ID_REQUIRED")
        if self.area_min_m2 >= self.area_max_m2:
            raise ValueError("COT02_AREA_BOUNDS_INVALID")


def _sha256(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _geometry_payload(model: dict[str, Any]) -> dict[str, Any]:
    """Identity of the fixed FE operator family, excluding load and areas."""
    return {
        "nodes": sorted(
            [[int(k), float(v[0]), float(v[1])] for k, v in model["nodes"].items()]
        ),
        # Preserve member order because the certificate area vector is indexed
        # in exactly this order; a reordered dependency must not alias the same binding.
        "members": [
            [int(m["id"]), int(m["i"]), int(m["j"])] for m in model["members"]
        ],
        "E": float(model["E"]),
        "supports": sorted(
            [[int(k), bool(v[0]), bool(v[1])] for k, v in model["supports"].items()]
        ),
        "load_node": int(model["load_node"]),
    }


def _assemble(model: dict[str, Any], areas: np.ndarray):
    if len(areas) != len(model["members"]):
        raise ValueError("COT02_AREA_VECTOR_LENGTH_MISMATCH")
    if not np.all(np.isfinite(areas)) or np.any(areas <= 0.0):
        raise ValueError("COT02_AREAS_MUST_BE_POSITIVE_FINITE")

    node_ids = sorted(model["nodes"])
    dof = {node: (2 * i, 2 * i + 1) for i, node in enumerate(node_ids)}
    ndof = 2 * len(node_ids)
    K = np.zeros((ndof, ndof), dtype=float)
    Ki_global = []
    lengths = []
    for area, member in zip(areas, model["members"], strict=True):
        xi, yi = model["nodes"][member["i"]]
        xj, yj = model["nodes"][member["j"]]
        dx, dy = xj - xi, yj - yi
        length = math.hypot(dx, dy)
        if not math.isfinite(length) or length <= 0.0:
            raise ValueError("COT02_ZERO_OR_INVALID_MEMBER_LENGTH")
        c, s = dx / length, dy / length
        b = np.array([-c, -s, c, s], dtype=float)
        ke = float(model["E"]) * float(area) / length * np.outer(b, b)
        ki = float(model["E"]) / length * np.outer(b, b)
        indices = [*dof[member["i"]], *dof[member["j"]]]
        contribution = np.zeros((ndof, ndof), dtype=float)
        contribution[np.ix_(indices, indices)] = ki
        K[np.ix_(indices, indices)] += ke
        Ki_global.append(contribution)
        lengths.append(length)

    fixed = []
    for node, fixity in model["supports"].items():
        for axis, restrained in enumerate(fixity):
            if restrained:
                fixed.append(dof[node][axis])
    free = [i for i in range(ndof) if i not in fixed]
    if not free:
        raise ValueError("COT02_NO_FREE_DOF")
    Kff = K[np.ix_(free, free)]
    eig_min = float(np.linalg.eigvalsh(Kff)[0])
    if not math.isfinite(eig_min) or eig_min <= max(float(np.linalg.norm(Kff, 2)), 1.0) * 1e-12:
        raise ValueError("COT02_UNSTABLE_OR_MECHANISM")

    load_n = float(model["load_N"])
    if not math.isfinite(load_n) or load_n <= 0.0:
        raise ValueError("COT02_LOAD_MUST_BE_POSITIVE_FINITE")
    F = np.zeros(ndof, dtype=float)
    F[dof[int(model["load_node"])][1]] = -load_n
    Ff = F[free]
    uf = np.linalg.solve(Kff, Ff)
    u = np.zeros(ndof, dtype=float)
    u[free] = uf
    residual = K @ u - F
    compliance = float(F @ u)
    grad_compliance = np.array(
        [-float(u @ Ki @ u) for Ki in Ki_global], dtype=float
    )
    return {
        "K": K, "Kff": Kff, "F": F, "u": u, "free": free,
        "lengths": np.asarray(lengths), "compliance": compliance,
        "grad_compliance": grad_compliance, "residual": residual,
        "eig_min": eig_min, "dof": dof,
    }


VERIFIER_IDENTITY = "tessera.cot02-optimality-verifier.v1"


def _candidate_binding(areas: list[float]) -> str:
    return _sha256({"areas_m2": [float(x) for x in areas]})


def _problem_binding(model: dict[str, Any], problem: COT02Problem) -> str:
    return _sha256({
        "geometry": _geometry_payload(model),
        "load_N": float(model["load_N"]),
        "problem": asdict(problem),
    })


def verify_cot02_certificate(
    model: dict[str, Any],
    problem: COT02Problem,
    certificate: dict[str, Any],
) -> dict[str, Any]:
    """Independently check primal/dual KKT evidence; never trusts solver flags."""
    try:
        problem.validate()
        if certificate.get("schema") != "tessera.cot02.compliance-kkt.v1":
            return {"status": "ABSTAIN", "reason": "CERTIFICATE_SCHEMA_UNSUPPORTED"}
        if certificate.get("proof_basis") != "CONVEX_COMPLIANCE_KKT":
            return {"status": "ABSTAIN", "reason": "PROOF_BASIS_UNSUPPORTED"}
        if certificate.get("binding_sha256") != _problem_binding(model, problem):
            return {"status": "ABSTAIN", "reason": "TARGET_BINDING_MISMATCH"}
        if certificate.get("target_revision") != problem.revision_id:
            return {"status": "ABSTAIN", "reason": "TARGET_REVISION_MISMATCH"}
        if certificate.get("verifier_identity") != VERIFIER_IDENTITY:
            return {"status": "ABSTAIN", "reason": "VERIFIER_IDENTITY_MISMATCH"}
        areas = np.asarray(certificate["areas_m2"], dtype=float)
        if certificate.get("candidate_sha256") != _candidate_binding(areas.tolist()):
            return {"status": "ABSTAIN", "reason": "CANDIDATE_BINDING_MISMATCH"}
        if areas.shape != (len(model["members"]),):
            return {"status": "FAIL", "reason": "AREA_VECTOR_LENGTH_MISMATCH"}
        if np.any(areas <= problem.area_min_m2) or np.any(areas >= problem.area_max_m2):
            return {"status": "ABSTAIN", "reason": "ACTIVE_AREA_BOUND_NOT_COVERED"}
        state = _assemble(model, areas)
        limit = float(model["load_N"]) * problem.max_vertical_displacement_m
        lam = float(certificate["compliance_multiplier"])
        if not math.isfinite(lam) or lam < 0.0:
            return {"status": "FAIL", "reason": "DUAL_FEASIBILITY_FAILED"}

        primal_violation = max(0.0, state["compliance"] - limit)
        eq_residual = float(np.linalg.norm(state["residual"][state["free"]]))
        eq_scale = max(float(np.linalg.norm(state["F"])), 1.0)
        stationarity = state["lengths"] + lam * state["grad_compliance"]
        stationarity_rel = float(
            np.linalg.norm(stationarity) / max(float(np.linalg.norm(state["lengths"])), 1.0)
        )
        complementarity = abs(lam * (state["compliance"] - limit))
        objective = float(state["lengths"] @ areas)
        tol = problem.tolerance
        checks = {
            "primal_feasibility": primal_violation <= tol * max(limit, 1.0),
            "equilibrium": eq_residual / eq_scale <= tol,
            "stationarity": stationarity_rel <= tol,
            "complementarity": complementarity <= tol * max(abs(objective), 1.0),
            "objective_binding": abs(objective - float(certificate["objective_m3"]))
                <= tol * max(abs(objective), 1.0),
            "compliance_binding": abs(state["compliance"] - float(certificate["compliance_Nm"]))
                <= tol * max(abs(state["compliance"]), 1.0),
            "minimum_eigenvalue_positive": state["eig_min"] > 0.0,
        }
        passed = all(checks.values())
        return {
            "status": "PASS" if passed else "FAIL",
            "reason": "KKT_GLOBAL_OPTIMUM_CERTIFICATE_VERIFIED" if passed else "KKT_CHECK_FAILED",
            "checks": checks,
            "objective_m3": objective,
            "compliance_Nm": state["compliance"],
            "compliance_limit_Nm": limit,
            "stationarity_relative_residual": stationarity_rel,
            "equilibrium_relative_residual": eq_residual / eq_scale,
            "complementarity_residual": complementarity,
            "minimum_reduced_stiffness_eigenvalue": state["eig_min"],
        }
    except (KeyError, IndexError, TypeError, ValueError, OverflowError, np.linalg.LinAlgError):
        return {"status": "ABSTAIN", "reason": "CERTIFICATE_OR_MODEL_INCOMPLETE"}


def certificate_for_cot02_candidate(
    model: dict[str, Any],
    problem: COT02Problem,
    areas_m2: list[float] | np.ndarray,
    *,
    transport_kind: str = "DIRECT_TARGET_KKT_RECONSTRUCTION",
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Construct target KKT evidence for a supplied candidate, then verify it.

    This does not optimize. It is useful for testing sensitivity-generated
    candidates without trusting their generation procedure.
    """
    problem.validate()
    areas = np.asarray(areas_m2, dtype=float)
    state = _assemble(model, areas)
    multiplier = float(
        np.dot(state["grad_compliance"], -state["lengths"])
        / np.dot(state["grad_compliance"], state["grad_compliance"])
    )
    objective_value = float(state["lengths"] @ areas)
    certificate = {
        "schema": "tessera.cot02.compliance-kkt.v1",
        "target_revision": problem.revision_id,
        "verifier_identity": VERIFIER_IDENTITY,
        "areas_m2": [float(x) for x in areas],
        "candidate_sha256": _candidate_binding(areas.tolist()),
        "objective_m3": objective_value,
        "compliance_Nm": state["compliance"],
        "compliance_multiplier": multiplier,
        "binding_sha256": _problem_binding(model, problem),
        "proof_basis": "CONVEX_COMPLIANCE_KKT",
        "optimizer_identity": "NONE_CANDIDATE_SUPPLIED",
        "optimizer_success": None,
        "candidate_generation": transport_kind,
    }
    return certificate, verify_cot02_certificate(model, problem, certificate)


def solve_cot02_compliance_sizing(
    model: dict[str, Any],
    problem: COT02Problem | None = None,
    *,
    initial_areas_m2: list[float] | np.ndarray | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Find a candidate, then independently verify a convex KKT certificate."""
    cfg = problem or COT02Problem()
    cfg.validate()
    initial = np.asarray(
        initial_areas_m2 if initial_areas_m2 is not None
        else [float(m["area"]) for m in model["members"]], dtype=float
    )
    if initial.shape != (len(model["members"]),):
        raise ValueError("COT02_INITIAL_AREA_VECTOR_LENGTH_MISMATCH")
    if np.any(initial <= cfg.area_min_m2) or np.any(initial >= cfg.area_max_m2):
        raise ValueError("COT02_INITIAL_AREAS_MUST_BE_STRICTLY_INTERIOR")

    load_n = float(model["load_N"])
    compliance_limit = load_n * cfg.max_vertical_displacement_m

    def evaluate(areas):
        return _assemble(model, np.asarray(areas, dtype=float))

    def objective(areas):
        return float(evaluate(areas)["lengths"] @ areas)

    def constraint(areas):
        return compliance_limit - evaluate(areas)["compliance"]

    def constraint_jacobian(areas):
        return -evaluate(areas)["grad_compliance"]

    result = minimize(
        objective,
        initial,
        method="SLSQP",
        jac=lambda areas: evaluate(areas)["lengths"],
        bounds=[(cfg.area_min_m2, cfg.area_max_m2)] * len(initial),
        constraints=[{
            "type": "ineq",
            "fun": constraint,
            "jac": constraint_jacobian,
        }],
        options={"ftol": 1e-13, "maxiter": 1000, "disp": False},
    )
    if not result.success:
        raise RuntimeError(f"COT02_CANDIDATE_SOLVE_FAILED: {result.message}")

    areas = np.asarray(result.x, dtype=float)
    state = evaluate(areas)
    grad = state["grad_compliance"]
    multiplier = float(np.dot(grad, -state["lengths"]) / np.dot(grad, grad))
    objective_value = float(state["lengths"] @ areas)
    certificate = {
        "schema": "tessera.cot02.compliance-kkt.v1",
        "target_revision": cfg.revision_id,
        "verifier_identity": VERIFIER_IDENTITY,
        "areas_m2": [float(x) for x in areas],
        "candidate_sha256": _candidate_binding(areas.tolist()),
        "objective_m3": objective_value,
        "compliance_Nm": state["compliance"],
        "compliance_multiplier": multiplier,
        "binding_sha256": _problem_binding(model, cfg),
        "proof_basis": "CONVEX_COMPLIANCE_KKT",
        "optimizer_identity": "scipy.optimize.SLSQP",
        "optimizer_success": bool(result.success),
    }
    verification = verify_cot02_certificate(model, cfg, certificate)
    if verification["status"] != "PASS":
        raise RuntimeError(f"COT02_CERTIFICATE_REJECTED: {verification}")
    return certificate, verification


def transport_load_scale(
    source_model: dict[str, Any],
    source_problem: COT02Problem,
    source_certificate: dict[str, Any],
    target_model: dict[str, Any],
    target_problem: COT02Problem,
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """Transport the convex certificate under exact positive load/area scaling.

    Requires unchanged geometry/material/supports, unchanged displacement
    limit, target load = gamma * source load, and target area bounds = gamma
    times source bounds. Returns ABSTAIN on any unproved transfer condition.
    """
    source_check = verify_cot02_certificate(
        source_model, source_problem, source_certificate
    )
    if source_check["status"] != "PASS":
        return None, {"status": "ABSTAIN", "reason": "SOURCE_CERTIFICATE_NOT_VALID"}
    try:
        gamma = float(target_model["load_N"]) / float(source_model["load_N"])
        if not math.isfinite(gamma) or gamma <= 0.0:
            raise ValueError("INVALID_SCALE")
        if _geometry_payload(source_model) != _geometry_payload(target_model):
            raise ValueError("GEOMETRY_OR_MATERIAL_CHANGED")
        if not math.isclose(
            target_problem.max_vertical_displacement_m,
            source_problem.max_vertical_displacement_m,
            rel_tol=1e-12, abs_tol=1e-15,
        ):
            raise ValueError("DISPLACEMENT_LIMIT_CHANGED")
        for target, source in (
            (target_problem.area_min_m2, source_problem.area_min_m2),
            (target_problem.area_max_m2, source_problem.area_max_m2),
        ):
            if not math.isclose(target, gamma * source, rel_tol=1e-12, abs_tol=1e-15):
                raise ValueError("AREA_BOUNDS_NOT_SCALED_WITH_LOAD")
        areas = [gamma * float(x) for x in source_certificate["areas_m2"]]
        candidate = {
            **source_certificate,
            "areas_m2": areas,
            "objective_m3": gamma * float(source_certificate["objective_m3"]),
            "compliance_Nm": gamma * float(source_certificate["compliance_Nm"]),
            "compliance_multiplier": float(source_certificate["compliance_multiplier"]),
            "binding_sha256": _problem_binding(target_model, target_problem),
            "target_revision": target_problem.revision_id,
            "candidate_sha256": _candidate_binding(areas),
            "verifier_identity": VERIFIER_IDENTITY,
            "transport": {
                "kind": "POSITIVE_LOAD_AND_AREA_SCALE",
                "gamma": gamma,
                "source_binding_sha256": source_certificate["binding_sha256"],
            },
        }
        target_check = verify_cot02_certificate(
            target_model, target_problem, candidate
        )
        if target_check["status"] != "PASS":
            return None, {"status": "ABSTAIN", "reason": "TRANSFORMED_CERTIFICATE_REJECTED",
                           "verification": target_check}
        return candidate, target_check
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return None, {"status": "ABSTAIN", "reason": "TRANSFORMATION_PRECONDITION_FAILED"}
