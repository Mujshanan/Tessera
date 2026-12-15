"""Piecewise-constant-EA 1D axial bar with interface-aligned fixed-topology meshes.

This extension isolates material-jump handling. The exact axial force is
prescribed analytically and reconstructed from equilibrium data, not from FEM.
All material interfaces must coincide with mesh nodes.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import math
from typing import Sequence

_G2 = ((0.21132486540518713, 0.5), (0.7886751345948129, 0.5))
_G3 = ((0.1127016653792583, 0.2777777777777778),
       (0.5, 0.4444444444444444),
       (0.8872983346207417, 0.2777777777777778))
_G5 = ((0.04691007703066802, 0.11846344252809454),
       (0.23076534494715845, 0.23931433524968324),
       (0.5, 0.28444444444444444),
       (0.7692346550528415, 0.23931433524968324),
       (0.9530899229693319, 0.11846344252809454))


@dataclass(frozen=True)
class PiecewiseBarProblem:
    length: float = 1.0
    interfaces: tuple[float, ...] = (0.5,)
    ea_values: tuple[float, ...] = (1.0, 4.0)
    force_amplitude: float = 0.4
    localized_load_interval: tuple[float, float] = (0.35, 0.65)
    localized_force_amplitude: float = 0.8

    def validate(self) -> None:
        if not math.isfinite(self.length) or self.length <= 0:
            raise ValueError("length must be finite and positive")
        if len(self.ea_values) != len(self.interfaces) + 1:
            raise ValueError("one EA value is required per material region")
        if not all(math.isfinite(x) for x in self.interfaces + self.ea_values):
            raise ValueError("interfaces and EA values must be finite")
        if any(not 0 < x < self.length for x in self.interfaces):
            raise ValueError("interfaces must be strictly inside the bar")
        if any(b <= a for a, b in zip(self.interfaces, self.interfaces[1:])):
            raise ValueError("interfaces must be strictly increasing")
        if any(ea <= 0 for ea in self.ea_values):
            raise ValueError("EA values must be positive")
        if not math.isfinite(self.force_amplitude) or not math.isfinite(self.localized_force_amplitude):
            raise ValueError("force amplitudes must be finite")
        left, right = self.localized_load_interval
        if not (math.isfinite(left) and math.isfinite(right) and 0 < left < right < self.length):
            raise ValueError("localized-load interval must lie strictly inside the bar")

    def ea_at(self, x: float) -> float:
        return self.ea_values[sum(x >= q for q in self.interfaces)]

    def exact_force(self, x: float) -> float:
        z = x / self.length
        base = 1.0 + self.force_amplitude * z * (1.0 - z)
        left, right = self.localized_load_interval
        if left < x < right:
            q = (x-left)/(right-left)
            base += self.localized_force_amplitude * q*q*(1.0-q)*(1.0-q)
        return base

    def force_derivative(self, x: float) -> float:
        derivative = self.force_amplitude * (1.0 - 2.0*x/self.length) / self.length
        left, right = self.localized_load_interval
        if left < x < right:
            q = (x-left)/(right-left)
            derivative += (2.0*self.localized_force_amplitude*q*(1.0-q)*(1.0-2.0*q)/(right-left))
        return derivative

    def body_load(self, x: float) -> float:
        return -self.force_derivative(x)

    @property
    def right_traction(self) -> float:
        return 1.0

    def exact_strain(self, x: float) -> float:
        return self.exact_force(x) / self.ea_at(x)

    def exact_displacement(self, x: float) -> float:
        """Integrate N/EA region by region; interfaces are integration breaks."""
        if not 0 <= x <= self.length:
            raise ValueError("x lies outside the bar")
        breaks = tuple(sorted((0.0, self.length, *self.interfaces, *self.localized_load_interval)))
        total = 0.0
        for i, (a, b) in enumerate(zip(breaks, breaks[1:])):
            right = min(x, b)
            if right > a:
                h = right-a
                for r, w in _G5:
                    xx = a+r*h
                    total += h*w*self.exact_force(xx)/self.ea_values[i]
            if x <= b:
                break
        return total

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def _digest(obj: object) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def mesh_digest(nodes: Sequence[float]) -> str:
    return _digest({"schema": "MESH-1D-CHAIN-0.1", "nodes": list(map(float, nodes)),
                    "connectivity": [[i, i+1] for i in range(len(nodes)-1)]})


def validate_mesh(problem: PiecewiseBarProblem, nodes: Sequence[float]) -> None:
    problem.validate()
    x = list(map(float, nodes))
    if len(x) < 2 or not all(math.isfinite(v) for v in x):
        raise ValueError("mesh requires at least two finite nodes")
    if abs(x[0]) > 1e-12 or abs(x[-1]-problem.length) > 1e-12:
        raise ValueError("bar endpoints must be mesh nodes")
    if any(b-a <= 1e-10 for a, b in zip(x, x[1:])):
        raise ValueError("mesh must be strictly increasing")
    required_breaks = (*problem.interfaces, *problem.localized_load_interval)
    for point in required_breaks:
        if not any(abs(point-node) <= 1e-12 for node in x):
            raise ValueError("every material interface and localized-load boundary must coincide with a mesh node")


def interface_aligned_uniform_mesh(problem: PiecewiseBarProblem, elements_per_region: int = 8) -> list[float]:
    problem.validate()
    if elements_per_region < 1:
        raise ValueError("elements_per_region must be positive")
    breaks = tuple(sorted((0.0, problem.length, *problem.interfaces, *problem.localized_load_interval)))
    nodes: list[float] = []
    for a, b in zip(breaks, breaks[1:]):
        segment = [a+(b-a)*i/elements_per_region for i in range(elements_per_region+1)]
        nodes.extend(segment if not nodes else segment[1:])
    validate_mesh(problem, nodes)
    return nodes


def _thomas(d: list[float], c: list[float], b: list[float]) -> list[float]:
    d, c, b = d[:], c[:], b[:]
    for i in range(1, len(d)):
        q = c[i-1]/d[i-1]
        d[i] -= q*c[i-1]
        b[i] -= q*b[i-1]
    x = [0.0]*len(d)
    x[-1] = b[-1]/d[-1]
    for i in range(len(d)-2, -1, -1):
        x[i] = (b[i]-c[i]*x[i+1])/d[i]
    return x


def solve_p1(problem: PiecewiseBarProblem, nodes: Sequence[float]) -> list[float]:
    validate_mesh(problem, nodes)
    n = len(nodes)-1
    diag, off, rhs = [0.0]*n, [0.0]*max(0, n-1), [0.0]*n
    for e, (a, b) in enumerate(zip(nodes, nodes[1:])):
        h, ea = b-a, problem.ea_at((a+b)/2)
        k = ea/h
        if e >= 1:
            diag[e-1] += k
        diag[e] += k
        if e >= 1:
            off[e-1] -= k
        for r, w in _G2:
            load = problem.body_load(a+r*h)*h*w
            if e >= 1:
                rhs[e-1] += (1-r)*load
            rhs[e] += r*load
    rhs[-1] += problem.right_traction
    return [0.0] + _thomas(diag, off, rhs)


def energy_error(problem: PiecewiseBarProblem, nodes: Sequence[float], u: Sequence[float]) -> float:
    if len(u) != len(nodes):
        raise ValueError("solution and mesh dimensions differ")
    total = 0.0
    for e, (a, b) in enumerate(zip(nodes, nodes[1:])):
        h, slope = b-a, (u[e+1]-u[e])/(b-a)
        ea = problem.ea_at((a+b)/2)
        for r, w in _G5:
            total += h*w*ea*(problem.exact_strain(a+r*h)-slope)**2
    return math.sqrt(max(0.0, total))


def cre_estimator(problem: PiecewiseBarProblem, nodes: Sequence[float], u: Sequence[float]) -> float:
    if len(u) != len(nodes):
        raise ValueError("solution and mesh dimensions differ")
    total = 0.0
    for e, (a, b) in enumerate(zip(nodes, nodes[1:])):
        h, slope = b-a, (u[e+1]-u[e])/(b-a)
        ea = problem.ea_at((a+b)/2)
        for r, w in _G5:
            delta = problem.exact_force(a+r*h)-ea*slope
            total += h*w*delta*delta/ea
    return math.sqrt(max(0.0, total))


def make_certificate(problem: PiecewiseBarProblem, nodes: Sequence[float], u: Sequence[float]) -> dict[str, object]:
    validate_mesh(problem, nodes)
    pd = _digest(problem.to_dict())
    md = mesh_digest(nodes)
    ud = _digest(list(map(float, u)))
    closure = _digest({"problem": pd, "mesh": md, "method": "piecewise-equilibrated-force-cre-0.1"})
    eta = cre_estimator(problem, nodes, u)
    cert: dict[str, object] = {
        "schema": "PIECEWISE-MESH-CRE-0.1", "problem_sha256": pd,
        "mesh_sha256": md, "solution_sha256": ud, "dependency_closure_sha256": closure,
        "cre_value": eta, "upper_bound": eta,
        "method": "piecewise-equilibrated-force-cre-0.1",
    }
    cert["certificate_sha256"] = _digest(cert)
    return cert


def verify_certificate(problem: PiecewiseBarProblem, nodes: Sequence[float], u: Sequence[float],
                       cert: dict[str, object] | None) -> dict[str, str]:
    if cert is None:
        return {"verdict": "ABSTAIN", "reason": "missing_certificate"}
    try:
        validate_mesh(problem, nodes)
    except (ValueError, TypeError):
        return {"verdict": "FAIL", "reason": "inadmissible_mesh_or_material_partition"}
    expected = {
        "problem_sha256": _digest(problem.to_dict()),
        "mesh_sha256": mesh_digest(nodes),
        "solution_sha256": _digest(list(map(float, u))),
    }
    if any(cert.get(k) != v for k, v in expected.items()):
        return {"verdict": "ABSTAIN", "reason": "revision_or_artifact_binding_mismatch"}
    closure = _digest({"problem": expected["problem_sha256"], "mesh": expected["mesh_sha256"],
                       "method": "piecewise-equilibrated-force-cre-0.1"})
    if cert.get("dependency_closure_sha256") != closure:
        return {"verdict": "ABSTAIN", "reason": "dependency_closure_mismatch"}
    unsigned = {k: v for k, v in cert.items() if k != "certificate_sha256"}
    if cert.get("certificate_sha256") != _digest(unsigned):
        return {"verdict": "ABSTAIN", "reason": "certificate_integrity_mismatch"}
    eta = cre_estimator(problem, nodes, u)
    try:
        claimed, bound = float(cert["cre_value"]), float(cert["upper_bound"])
    except (KeyError, TypeError, ValueError):
        return {"verdict": "ABSTAIN", "reason": "missing_or_malformed_bound"}
    if not all(math.isfinite(v) and v >= 0 for v in (claimed, bound)):
        return {"verdict": "FAIL", "reason": "invalid_bound"}
    if claimed+1e-10 < eta or bound+1e-10 < max(claimed, eta):
        return {"verdict": "FAIL", "reason": "understated_cre_bound"}
    return {"verdict": "PASS", "reason": "independent_cre_recomputation_passed"}
