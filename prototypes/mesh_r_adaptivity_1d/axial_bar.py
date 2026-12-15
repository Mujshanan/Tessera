"""Deterministic 1D axial-bar r-adaptivity and CRE reference benchmark.

Research prototype only: no ML proposer and no production CAL integration.
The manufactured 1D problem has an exact equilibrated force, so its CRE
certificate is independently checkable against the realized mesh and inputs.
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
        if self.length <= 0 or self.ea <= 0:
            raise ValueError("length and EA must be positive")

    def exact_displacement(self, x: float) -> float:
        z = x / self.length
        return self.length * (z + self.alpha * z**2 * (1 - z)**2)

    def exact_strain(self, x: float) -> float:
        z = x / self.length
        return 1 + self.alpha * (2*z - 6*z**2 + 4*z**3)

    def body_load(self, x: float) -> float:
        z = x / self.length
        return -(self.ea*self.alpha/self.length) * (2 - 12*z + 12*z**2)

    @property
    def right_traction(self) -> float:
        return self.ea

    def equilibrated_force(self, x: float) -> float:
        """N_hat(x)=T_L+integral_x^L f(s)ds; independent of FEM solution."""
        z = x / self.length
        return self.right_traction + self.ea*self.alpha*(2*z - 6*z**2 + 4*z**3)

    def to_dict(self) -> dict[str, float]:
        return asdict(self)


def _digest(value: object) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def problem_digest(problem: BarProblem) -> str:
    problem.validate()
    return _digest(problem.to_dict())


def mesh_digest(nodes: Sequence[float]) -> str:
    return _digest({"schema": "MESH-1D-CHAIN-0.1", "nodes": list(map(float, nodes)),
                    "connectivity": [[i, i+1] for i in range(len(nodes)-1)]})


def solution_digest(values: Sequence[float]) -> str:
    return _digest(list(map(float, values)))


def validate_mesh(nodes: Sequence[float], length: float, min_length: float = 1e-10) -> None:
    x = list(map(float, nodes))
    if len(x) < 2 or not all(math.isfinite(v) for v in x):
        raise ValueError("mesh requires at least two finite nodes")
    if abs(x[0]) > 1e-12 or abs(x[-1]-length) > 1e-12:
        raise ValueError("boundary nodes must remain fixed")
    if any(b-a < min_length for a, b in zip(x, x[1:])):
        raise ValueError("mesh elements must have positive admissible length")


def uniform_mesh(problem: BarProblem, elements: int) -> list[float]:
    problem.validate()
    if elements < 1:
        raise ValueError("elements must be positive")
    return [problem.length*i/elements for i in range(elements+1)]


def classical_monitor_mesh(problem: BarProblem, elements: int, samples: int = 8192,
                           monitor_floor: float = 0.05) -> list[float]:
    """Fixed-topology equidistribution with M=m0+|u''|^(1/3).

    Curvature comes from the manufactured problem data: this is an
    oracle-informed classical baseline, not a general practical estimator.
    """
    problem.validate()
    if elements < 1 or samples < max(128, 8*elements) or monitor_floor <= 0:
        raise ValueError("invalid equidistribution settings")
    xs = [problem.length*i/samples for i in range(samples+1)]
    ms = []
    for x in xs:
        z = x/problem.length
        curvature = abs(problem.alpha/problem.length*(2-12*z+12*z*z))
        ms.append(monitor_floor + curvature**(1/3))
    cumulative = [0.0]
    for i in range(samples):
        cumulative.append(cumulative[-1] + (xs[i+1]-xs[i])*(ms[i]+ms[i+1])/2)
    nodes, cursor, total = [0.0], 0, cumulative[-1]
    for k in range(1, elements):
        target = total*k/elements
        while cursor < samples-1 and cumulative[cursor+1] < target:
            cursor += 1
        a, b = cumulative[cursor], cumulative[cursor+1]
        r = 0.0 if b == a else (target-a)/(b-a)
        nodes.append(xs[cursor] + r*(xs[cursor+1]-xs[cursor]))
    nodes.append(problem.length)
    validate_mesh(nodes, problem.length)
    return nodes


_G2 = ((0.21132486540518713, 0.5), (0.7886751345948129, 0.5))
_G4 = ((0.06943184420297371, 0.17392742256872693),
       (0.33000947820757187, 0.32607257743127307),
       (0.6699905217924281, 0.32607257743127307),
       (0.9305681557970262, 0.17392742256872693))


def _thomas(d: list[float], c: list[float], b: list[float]) -> list[float]:
    d, b, c = d[:], b[:], c[:]
    for i in range(1, len(d)):
        if abs(d[i-1]) < 1e-30:
            raise ArithmeticError("singular stiffness matrix")
        q = c[i-1]/d[i-1]
        d[i] -= q*c[i-1]
        b[i] -= q*b[i-1]
    if abs(d[-1]) < 1e-30:
        raise ArithmeticError("singular stiffness matrix")
    x = [0.0]*len(d)
    x[-1] = b[-1]/d[-1]
    for i in range(len(d)-2, -1, -1):
        x[i] = (b[i]-c[i]*x[i+1])/d[i]
    return x


def solve_p1_bar(problem: BarProblem, nodes: Sequence[float]) -> list[float]:
    """Conforming P1 FEM with exact two-point integration of quadratic f."""
    problem.validate()
    validate_mesh(nodes, problem.length)
    n = len(nodes)-1
    d, c, b = [0.0]*n, [0.0]*max(0, n-1), [0.0]*n

    for e, (x0, x1) in enumerate(zip(nodes, nodes[1:])):
        h, k, i, j = x1-x0, problem.ea/(x1-x0), e, e+1
        if i >= 1: d[i-1] += k
        if j >= 1: d[j-1] += k
        if i >= 1 and j >= 1: c[i-1] -= k
        for r, w in _G2:
            load = problem.body_load(x0+r*h)*h*w
            if i >= 1: b[i-1] += (1-r)*load
            if j >= 1: b[j-1] += r*load
    b[-1] += problem.right_traction
    return [0.0] + _thomas(d, c, b)


def _slope(nodes: Sequence[float], u: Sequence[float], e: int) -> float:
    return (u[e+1]-u[e])/(nodes[e+1]-nodes[e])


def energy_error(problem: BarProblem, nodes: Sequence[float], u: Sequence[float]) -> float:
    """Manufactured exact energy error; benchmark oracle only."""
    if len(u) != len(nodes): raise ValueError("solution/mesh dimensions differ")
    total = 0.0
    for e, (a, b) in enumerate(zip(nodes, nodes[1:])):
        h, slope = b-a, _slope(nodes, u, e)
        for r, w in _G4:
            total += w*h*problem.ea*(problem.exact_strain(a+r*h)-slope)**2
    return math.sqrt(max(0.0, total))


def cre_estimator(problem: BarProblem, nodes: Sequence[float], u: Sequence[float]) -> float:
    """1D CRE from equilibrated force; no FEM element force is reused."""
    if len(u) != len(nodes): raise ValueError("solution/mesh dimensions differ")
    total = 0.0
    for e, (a, b) in enumerate(zip(nodes, nodes[1:])):
        h, constitutive = b-a, problem.ea*_slope(nodes, u, e)
        for r, w in _G4:
            delta = problem.equilibrated_force(a+r*h)-constitutive
            total += w*h*delta**2/problem.ea
    return math.sqrt(max(0.0, total))


def create_cre_certificate(problem: BarProblem, nodes: Sequence[float], u: Sequence[float],
                           solver_id: str = "reference-p1-bar-0.1") -> dict[str, object]:
    validate_mesh(nodes, problem.length)
    if len(u) != len(nodes) or not all(math.isfinite(float(v)) for v in u):
        raise ValueError("invalid solution vector")
    pd, md, ud = problem_digest(problem), mesh_digest(nodes), solution_digest(u)
    closure = _digest({"problem_sha256": pd, "mesh_sha256": md, "solver_id": solver_id,
                       "formulation": "linear-p1-axial-bar",
                       "error_method": "1d-equilibrated-force-cre-prager-synge"})
    eta = cre_estimator(problem, nodes, u)
    cert: dict[str, object] = {
        "schema": "MESH-CRE-CERTIFICATE-0.1", "problem_sha256": pd,
        "realized_mesh_sha256": md, "solution_sha256": ud,
        "dependency_closure_sha256": closure, "solver_id": solver_id,
        "estimator_method": "1d-equilibrated-force-cre-prager-synge",
        "cre_value": eta, "certified_energy_error_upper_bound": eta,
        "assumptions": ["linear_elastic_axial_bar", "constant_positive_EA",
                        "conforming_P1_displacement", "exact_polynomial_load_integration",
                        "statically_admissible_force_reconstruction", "realized_mesh_bound"]}
    cert["certificate_sha256"] = _digest(cert)
    return cert


def verify_cre_certificate(problem: BarProblem, nodes: Sequence[float], u: Sequence[float],
                           cert: dict[str, object] | None, tolerance: float = 1e-10) -> dict[str, object]:
    """Reference PASS/FAIL/ABSTAIN verifier; not CAL or a signature service."""
    if cert is None: return {"verdict": "ABSTAIN", "reason": "missing_certificate"}
    try:
        problem.validate()
        validate_mesh(nodes, problem.length)
    except (ValueError, TypeError):
        return {"verdict": "FAIL", "reason": "inadmissible_realized_mesh_or_problem"}
    if len(u) != len(nodes) or not all(math.isfinite(float(v)) for v in u):
        return {"verdict": "ABSTAIN", "reason": "missing_or_malformed_solution"}
    expected = {"problem_sha256": problem_digest(problem),
                "realized_mesh_sha256": mesh_digest(nodes),
                "solution_sha256": solution_digest(u)}
    if any(cert.get(k) != v for k, v in expected.items()):
        return {"verdict": "ABSTAIN", "reason": "revision_or_artifact_binding_mismatch"}
    solver_id = cert.get("solver_id")
    if not isinstance(solver_id, str) or not solver_id:
        return {"verdict": "ABSTAIN", "reason": "missing_solver_identity"}
    closure = _digest({"problem_sha256": expected["problem_sha256"],
                       "mesh_sha256": expected["realized_mesh_sha256"],
                       "solver_id": solver_id, "formulation": "linear-p1-axial-bar",
                       "error_method": "1d-equilibrated-force-cre-prager-synge"})
    if cert.get("dependency_closure_sha256") != closure:
        return {"verdict": "ABSTAIN", "reason": "dependency_closure_mismatch"}
    unsigned = {k: v for k, v in cert.items() if k != "certificate_sha256"}
    if cert.get("certificate_sha256") != _digest(unsigned):
        return {"verdict": "ABSTAIN", "reason": "certificate_integrity_mismatch"}
    if cert.get("estimator_method") != "1d-equilibrated-force-cre-prager-synge":
        return {"verdict": "ABSTAIN", "reason": "unsupported_certificate_method"}
    independent = cre_estimator(problem, nodes, u)
    try:
        claimed_cre = float(cert["cre_value"])
        bound = float(cert["certified_energy_error_upper_bound"])
    except (KeyError, TypeError, ValueError):
        return {"verdict": "ABSTAIN", "reason": "missing_certificate_bound"}
    if not all(math.isfinite(v) and v >= 0 for v in (claimed_cre, bound)):
        return {"verdict": "FAIL", "reason": "invalid_certificate_bound"}
    if claimed_cre+tolerance < independent or bound+tolerance < max(independent, claimed_cre):
        return {"verdict": "FAIL", "reason": "claimed_bound_below_independent_cre",
                "independent_cre": independent}
    return {"verdict": "PASS", "reason": "revision_bound_cre_certificate_verified",
            "independent_cre": independent, "claimed_upper_bound": bound}


def benchmark_case(problem: BarProblem, nodes: Sequence[float], method: str) -> dict[str, object]:
    u = solve_p1_bar(problem, nodes)
    actual, eta = energy_error(problem, nodes, u), cre_estimator(problem, nodes, u)
    cert = create_cre_certificate(problem, nodes, u)
    verdict = verify_cre_certificate(problem, nodes, u, cert)
    return {"method": method, "elements": len(nodes)-1, "nodes": list(map(float, nodes)),
            "energy_error_oracle": actual, "cre_upper_bound": eta,
            "bound_over_actual": eta/actual if actual else 1.0,
            "certificate_verdict": verdict["verdict"],
            "problem_sha256": problem_digest(problem), "mesh_sha256": mesh_digest(nodes)}


def run_benchmark(element_counts: Sequence[int] = (8, 16, 32)) -> dict[str, object]:
    p, results = BarProblem(), []
    for n in element_counts:
        results.append(benchmark_case(p, uniform_mesh(p, n), "uniform"))
        results.append(benchmark_case(p, classical_monitor_mesh(p, n), "classical_curvature_equidistribution"))
    return {"schema": "MESH-R-ADAPTIVITY-1D-BENCHMARK-0.1",
            "scope": "fixed_connectivity_1d_axial_bar_no_ml", "problem": p.to_dict(),
            "results": results, "limitations": [
                "constant_EA manufactured benchmark", "exact 1D force from load and end traction",
                "CRE equality is not a general multidimensional reconstruction result",
                "curvature monitor is oracle-informed", "no ML, h-adaptivity or CAL integration"]}
