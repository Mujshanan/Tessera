"""Reproducible 1D axial-bar r-adaptivity and CRE reference benchmark.

This is a research benchmark, not a production structural solver or CAL
implementation. The manufactured problem admits an exact equilibrated axial
force, allowing an independent Prager-Synge/CRE check of the P1 FEM solution.
Only node coordinates may change; connectivity is the ordered chain.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import math
from typing import Sequence


@dataclass(frozen=True)
class BarProblem:
    length: float = 1.0
    ea: float = 1.0
    alpha: float = 0.25

    def validate(self) -> None:
        if not all(math.isfinite(v) for v in (self.length, self.ea, self.alpha)):
            raise ValueError("problem parameters must be finite")
        if self.length <= 0.0 or self.ea <= 0.0:
            raise ValueError("length and EA must be positive")

    def exact_displacement(self, x: float) -> float:
        self.validate()
        xi = x / self.length
        return self.length * (xi + self.alpha * xi**2 * (1.0 - xi) ** 2)

    def exact_strain(self, x: float) -> float:
        xi = x / self.length
        return 1.0 + self.alpha * (2.0 * xi - 6.0 * xi**2 + 4.0 * xi**3)

    def body_load(self, x: float) -> float:
        """Manufactured distributed axial load f=-(EA u')'."""
        xi = x / self.length
        return -(self.ea * self.alpha / self.length) * (
            2.0 - 12.0 * xi + 12.0 * xi**2
        )

    @property
    def right_traction(self) -> float:
        # EA*u'(L) = EA for this manufactured family.
        return self.ea

    def equilibrated_force(self, x: float) -> float:
        """Exact 1D statically admissible force from load + right traction.

        N(x) = T_L + integral_x^L f(s) ds. This reconstruction does not use
        the FEM displacement or its element stresses.
        """
        xi = x / self.length
        return self.right_traction + self.ea * self.alpha * (
            2.0 * xi - 6.0 * xi**2 + 4.0 * xi**3
        )

    def to_dict(self) -> dict[str, float]:
        return asdict(self)


def _canonical_digest(payload: object) -> str:
    encoded = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def problem_digest(problem: BarProblem) -> str:
    problem.validate()
    return _canonical_digest(problem.to_dict())


def mesh_digest(nodes: Sequence[float]) -> str:
    return _canonical_digest({
        "schema": "MESH-1D-CHAIN-0.1",
        "nodes": [float(x) for x in nodes],
        "connectivity": [[i, i + 1] for i in range(len(nodes) - 1)],
    })


def solution_digest(displacements: Sequence[float]) -> str:
    return _canonical_digest([float(v) for v in displacements])


def validate_mesh(nodes: Sequence[float], length: float, *, min_length: float = 1e-10) -> None:
    if len(nodes) < 2:
        raise ValueError("mesh must contain at least two nodes")
    values = [float(x) for x in nodes]
    if not all(math.isfinite(x) for x in values):
        raise ValueError("mesh coordinates must be finite")
    if abs(values[0]) > 1e-12 or abs(values[-1] - length) > 1e-12:
        raise ValueError("mesh must preserve both boundary nodes")
    if any(b - a < min_length for a, b in zip(values, values[1:])):
        raise ValueError("mesh elements must have strictly positive admissible length")


def uniform_mesh(problem: BarProblem, elements: int) -> list[float]:
    problem.validate()
    if elements < 1:
        raise ValueError("elements must be positive")
    return [problem.length * i / elements for i in range(elements + 1)]


def classical_monitor_mesh(
    problem: BarProblem,
    elements: int,
    *,
    samples: int = 8192,
    monitor_floor: float = 0.05,
) -> list[float]:
    """Fixed-topology equidistribution using a curvature/load monitor.

    The monitor is M(x)=floor+|u''(x)|^(1/3), the standard 1D scaling for
    equidistributing piecewise-linear interpolation error. Curvature is
    obtained from the declared manufactured problem data, not from an ML
    model. This is an oracle-informed classical baseline, not a claim that
    this exact monitor is available in every engineering application.
    """
    problem.validate()
    if elements < 1 or samples < max(128, 8 * elements):
        raise ValueError("insufficient samples or invalid element count")
    if not math.isfinite(monitor_floor) or monitor_floor <= 0.0:
        raise ValueError("monitor_floor must be finite and positive")

    xs = [problem.length * i / samples for i in range(samples + 1)]
    monitors = []
    for x in xs:
        xi = x / problem.length
        curvature = abs(problem.alpha / problem.length * (2.0 - 12.0 * xi + 12.0 * xi**2))
        monitors.append(monitor_floor + curvature ** (1.0 / 3.0))

    cumulative = [0.0]
    for i in range(samples):
        dx = xs[i + 1] - xs[i]
        cumulative.append(cumulative[-1] + 0.5 * dx * (monitors[i] + monitors[i + 1]))
    total = cumulative[-1]
    nodes = [0.0]
    cursor = 0
    for k in range(1, elements):
        target = total * k / elements
        while cursor < samples - 1 and cumulative[cursor + 1] < target:
            cursor += 1
        left, right = cumulative[cursor], cumulative[cursor + 1]
        fraction = 0.0 if right == left else (target - left) / (right - left)
        nodes.append(xs[cursor] + fraction * (xs[cursor + 1] - xs[cursor]))
    nodes.append(problem.length)
    validate_mesh(nodes, problem.length)
    return nodes


# Four-point Gauss-Legendre quadrature on [0,1], exact for polynomials up to
# degree seven. It integrates the degree-six CRE/energy-error integrands here.
_GAUSS4 = (
    (0.06943184420297371, 0.17392742256872693),
    (0.33000947820757187, 0.32607257743127307),
    (0.6699905217924281, 0.32607257743127307),
    (0.9305681557970262, 0.17392742256872693),
)
_GAUSS2 = (
    (0.21132486540518713, 0.5),
    (0.7886751345948129, 0.5),
)


def _solve_tridiagonal(diagonal: list[float], off_diagonal: list[float], rhs: list[float]) -> list[float]:
    n = len(diagonal)
    if n == 0:
        return []
    d = diagonal[:]
    b = rhs[:]
    c = off_diagonal[:]
    for i in range(1, n):
        if abs(d[i - 1]) < 1e-30:
            raise ArithmeticError("singular FEM stiffness matrix")
        factor = c[i - 1] / d[i - 1]
        d[i] -= factor * c[i - 1]
        b[i] -= factor * b[i - 1]
    if abs(d[-1]) < 1e-30:
        raise ArithmeticError("singular FEM stiffness matrix")
    result = [0.0] * n
    result[-1] = b[-1] / d[-1]
    for i in range(n - 2, -1, -1):
        result[i] = (b[i] - c[i] * result[i + 1]) / d[i]
    return result


def solve_p1_bar(problem: BarProblem, nodes: Sequence[float]) -> list[float]:
    """Solve the P1 bar FEM problem with exact two-point load integration."""
    problem.validate()
    validate_mesh(nodes, problem.length)
    n_elements = len(nodes) - 1
    n_free = n_elements  # node 0 is fixed; nodes 1..N are free
    diagonal = [0.0] * n_free
    off = [0.0] * max(0, n_free - 1)
    rhs = [0.0] * n_free

    for e, (x0, x1) in enumerate(zip(nodes, nodes[1:])):
        h = x1 - x0
        k = problem.ea / h
        i, j = e, e + 1
        if i >= 1:
            diagonal[i - 1] += k
        if j >= 1:
            diagonal[j - 1] += k
        if i >= 1 and j >= 1:
            off[i - 1] -= k

        for r, weight in _GAUSS2:
            x = x0 + r * h
            load = problem.body_load(x) * h * weight
            if i >= 1:
                rhs[i - 1] += (1.0 - r) * load
            if j >= 1:
                rhs[j - 1] += r * load

    rhs[-1] += problem.right_traction
    return [0.0] + _solve_tridiagonal(diagonal, off, rhs)


def _element_slope(nodes: Sequence[float], values: Sequence[float], element: int) -> float:
    return (values[element + 1] - values[element]) / (nodes[element + 1] - nodes[element])


def energy_error(problem: BarProblem, nodes: Sequence[float], values: Sequence[float]) -> float:
    """Reference energy error; used only as benchmark oracle, not certificate."""
    if len(values) != len(nodes):
        raise ValueError("solution and mesh dimensions differ")
    total = 0.0
    for e, (x0, x1) in enumerate(zip(nodes, nodes[1:])):
        h = x1 - x0
        slope = _element_slope(nodes, values, e)
        for r, weight in _GAUSS4:
            x = x0 + r * h
            difference = problem.exact_strain(x) - slope
            total += weight * h * problem.ea * difference**2
    return math.sqrt(max(0.0, total))


def cre_estimator(problem: BarProblem, nodes: Sequence[float], values: Sequence[float]) -> float:
    """CRE estimator from independently equilibrated axial force.

    For this 1D manufactured problem, N_hat is reconstructed from the load
    and right-end traction. It does not use FEM element forces. The Prager-
    Synge identity gives ||u-u_h||_E <= ||N_hat-EA*u_h'||_{(EA)^-1}.
    Since N_hat is the exact flux in this manufactured family, equality holds
    up to floating-point integration error; this is a benchmark oracle, not a
    claim that multi-dimensional CRE reconstruction is equally trivial.
    """
    if len(values) != len(nodes):
        raise ValueError("solution and mesh dimensions differ")
    total = 0.0
    for e, (x0, x1) in enumerate(zip(nodes, nodes[1:])):
        h = x1 - x0
        slope = _element_slope(nodes, values, e)
        constitutive_force = problem.ea * slope
        for r, weight in _GAUSS4:
            x = x0 + r * h
            difference = problem.equilibrated_force(x) - constitutive_force
            total += weight * h * difference**2 / problem.ea
    return math.sqrt(max(0.0, total))


def create_cre_certificate(
    problem: BarProblem,
    nodes: Sequence[float],
    values: Sequence[float],
    *,
    solver_id: str = "reference-p1-bar-0.1",
) -> dict[str, object]:
    validate_mesh(nodes, problem.length)
    if len(values) != len(nodes) or not all(math.isfinite(float(v)) for v in values):
        raise ValueError("invalid solution vector")
    p_digest = problem_digest(problem)
    m_digest = mesh_digest(nodes)
    u_digest = solution_digest(values)
    closure = _canonical_digest({
        "problem_sha256": p_digest,
        "mesh_sha256": m_digest,
        "solver_id": solver_id,
        "formulation": "linear-p1-axial-bar",
        "error_method": "1d-equilibrated-force-cre-prager-synge",
    })
    bound = cre_estimator(problem, nodes, values)
    payload: dict[str, object] = {
        "schema": "MESH-CRE-CERTIFICATE-0.1",
        "problem_sha256": p_digest,
        "realized_mesh_sha256": m_digest,
        "solution_sha256": u_digest,
        "dependency_closure_sha256": closure,
        "solver_id": solver_id,
        "estimator_method": "1d-equilibrated-force-cre-prager-synge",
        "cre_value": bound,
        "certified_energy_error_upper_bound": bound,
        "assumptions": [
            "linear_elastic_axial_bar",
            "EA_constant_and_positive",
            "P1_conforming_displacement_field",
            "exact_polynomial_body_load_integration",
            "statically_admissible_force_reconstruction",
            "exact_realized_mesh_binding",
        ],
    }
    payload["certificate_sha256"] = _canonical_digest(payload)
    return payload


def verify_cre_certificate(
    problem: BarProblem,
    realized_nodes: Sequence[float],
    solution: Sequence[float],
    certificate: dict[str, object] | None,
    *,
    tolerance: float = 1e-10,
) -> dict[str, object]:
    """Independent reference verifier with fail-closed PASS/FAIL/ABSTAIN.

    Stale/missing/mismatched provenance returns ABSTAIN. A claimed bound that
    is smaller than the independently recomputed CRE returns FAIL. This
    prototype does not implement signatures, trusted keys, or CAL persistence.
    """
    if certificate is None:
        return {"verdict": "ABSTAIN", "reason": "missing_certificate"}
    try:
        problem.validate()
        validate_mesh(realized_nodes, problem.length)
    except (ValueError, TypeError):
        return {"verdict": "FAIL", "reason": "inadmissible_realized_mesh_or_problem"}
    if len(solution) != len(realized_nodes) or not all(math.isfinite(float(v)) for v in solution):
        return {"verdict": "ABSTAIN", "reason": "missing_or_malformed_solution"}

    expected = {
        "problem_sha256": problem_digest(problem),
        "realized_mesh_sha256": mesh_digest(realized_nodes),
        "solution_sha256": solution_digest(solution),
    }
    if any(certificate.get(key) != value for key, value in expected.items()):
        return {"verdict": "ABSTAIN", "reason": "revision_or_artifact_binding_mismatch"}

    solver_id = certificate.get("solver_id")
    if not isinstance(solver_id, str) or not solver_id:
        return {"verdict": "ABSTAIN", "reason": "missing_solver_identity"}
    expected_closure = _canonical_digest({
        "problem_sha256": expected["problem_sha256"],
        "mesh_sha256": expected["realized_mesh_sha256"],
        "solver_id": solver_id,
        "formulation": "linear-p1-axial-bar",
        "error_method": "1d-equilibrated-force-cre-prager-synge",
    })
    if certificate.get("dependency_closure_sha256") != expected_closure:
        return {"verdict": "ABSTAIN", "reason": "dependency_closure_mismatch"}

    unsigned = {k: v for k, v in certificate.items() if k != "certificate_sha256"}
    if certificate.get("certificate_sha256") != _canonical_digest(unsigned):
        return {"verdict": "ABSTAIN", "reason": "certificate_integrity_mismatch"}
    if certificate.get("estimator_method") != "1d-equilibrated-force-cre-prager-synge":
        return {"verdict": "ABSTAIN", "reason": "unsupported_certificate_method"}

    independently_computed = cre_estimator(problem, realized_nodes, solution)
    try:
        claimed_cre = float(certificate["cre_value"])
        claimed_bound = float(certificate["certified_energy_error_upper_bound"])
    except (KeyError, TypeError, ValueError):
        return {"verdict": "ABSTAIN", "reason": "missing_certificate_bound"}
    if not all(math.isfinite(v) and v >= 0.0 for v in (claimed_cre, claimed_bound)):
        return {"verdict": "FAIL", "reason": "invalid_certificate_bound"}
    if (
        claimed_cre + tolerance < independently_computed
        or claimed_bound + tolerance < independently_computed
        or claimed_bound + tolerance < claimed_cre
    ):
        return {
            "verdict": "FAIL",
            "reason": "claimed_bound_below_independent_cre",
            "independent_cre": independently_computed,
        }
    return {
        "verdict": "PASS",
        "reason": "revision_bound_cre_certificate_verified",
        "independent_cre": independently_computed,
        "claimed_upper_bound": claimed_bound,
    }


def benchmark_case(problem: BarProblem, nodes: Sequence[float], method: str) -> dict[str, object]:
    values = solve_p1_bar(problem, nodes)
    actual = energy_error(problem, nodes, values)
    cre = cre_estimator(problem, nodes, values)
    certificate = create_cre_certificate(problem, nodes, values)
    verdict = verify_cre_certificate(problem, nodes, values, certificate)
    return {
        "method": method,
        "elements": len(nodes) - 1,
        "nodes": [float(x) for x in nodes],
        "energy_error_oracle": actual,
        "cre_upper_bound": cre,
        "bound_over_actual": cre / actual if actual > 0 else 1.0,
        "certificate_verdict": verdict["verdict"],
        "problem_sha256": problem_digest(problem),
        "mesh_sha256": mesh_digest(nodes),
    }


def run_benchmark(element_counts: Sequence[int] = (8, 16, 32)) -> dict[str, object]:
    problem = BarProblem()
    results = []
    for count in element_counts:
        results.append(benchmark_case(problem, uniform_mesh(problem, count), "uniform"))
        results.append(benchmark_case(problem, classical_monitor_mesh(problem, count), "classical_curvature_equidistribution"))
    return {
        "schema": "MESH-R-ADAPTIVITY-1D-BENCHMARK-0.1",
        "scope": "fixed_connectivity_1d_axial_bar_no_ml",
        "problem": problem.to_dict(),
        "results": results,
        "limitations": [
            "single_material_constant_EA manufactured benchmark",
            "exact 1D equilibrated force is available from load and end traction",
            "CRE equality here is not a general multidimensional reconstruction result",
            "classical monitor uses manufactured curvature and is an oracle-informed baseline",
            "no ML proposer, adaptive topology, or production CAL integration",
        ],
    }
}
