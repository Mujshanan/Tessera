from __future__ import annotations

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "prototypes" / "mesh_r_adaptivity_1d"))

from axial_bar import (  # noqa: E402
    BarProblem,
    classical_monitor_mesh,
    create_cre_certificate,
    cre_estimator,
    energy_error,
    mesh_digest,
    solve_p1_bar,
    uniform_mesh,
    validate_mesh,
    verify_cre_certificate,
)


def test_manufactured_solution_satisfies_boundary_and_equilibrium_data():
    p = BarProblem(length=2.0, ea=7.5, alpha=0.3)
    assert p.exact_displacement(0.0) == 0.0
    assert math.isclose(p.ea * p.exact_strain(p.length), p.right_traction)
    for x in (0.0, 0.2, 0.8, 1.4, 2.0):
        xi = x / p.length
        expected = p.ea * (1.0 + p.alpha * (2 * xi - 6 * xi**2 + 4 * xi**3))
        assert math.isclose(p.equilibrated_force(x), expected, rel_tol=1e-13, abs_tol=1e-13)


def test_linear_case_is_reproduced_exactly_by_p1_fem():
    p = BarProblem(alpha=0.0)
    nodes = uniform_mesh(p, 7)
    u = solve_p1_bar(p, nodes)
    assert max(abs(a - p.exact_displacement(x)) for a, x in zip(u, nodes)) < 1e-12
    assert energy_error(p, nodes, u) < 1e-11


def test_cre_is_a_guaranteed_bound_and_matches_manufactured_energy_error():
    p = BarProblem()
    for nodes in (uniform_mesh(p, 4), uniform_mesh(p, 9), classical_monitor_mesh(p, 12)):
        u = solve_p1_bar(p, nodes)
        actual = energy_error(p, nodes, u)
        cre = cre_estimator(p, nodes, u)
        assert cre + 1e-10 >= actual
        assert math.isclose(cre, actual, rel_tol=2e-10, abs_tol=2e-10)


def test_classical_relocation_preserves_fixed_topology_and_boundaries():
    p = BarProblem()
    nodes = classical_monitor_mesh(p, 16)
    validate_mesh(nodes, p.length)
    assert len(nodes) == 17
    assert nodes[0] == 0.0 and nodes[-1] == p.length
    assert mesh_digest(nodes) != mesh_digest(uniform_mesh(p, 16))


def test_valid_certificate_passes_independent_recomputation():
    p = BarProblem()
    nodes = uniform_mesh(p, 8)
    u = solve_p1_bar(p, nodes)
    cert = create_cre_certificate(p, nodes, u)
    result = verify_cre_certificate(p, nodes, u, cert)
    assert result["verdict"] == "PASS"


def test_stale_certificate_after_mesh_relocation_abstains():
    p = BarProblem()
    old_nodes = uniform_mesh(p, 8)
    old_u = solve_p1_bar(p, old_nodes)
    cert = create_cre_certificate(p, old_nodes, old_u)
    new_nodes = classical_monitor_mesh(p, 8)
    new_u = solve_p1_bar(p, new_nodes)
    result = verify_cre_certificate(p, new_nodes, new_u, cert)
    assert result == {"verdict": "ABSTAIN", "reason": "revision_or_artifact_binding_mismatch"}


def test_stale_certificate_after_physics_change_abstains():
    p0 = BarProblem(alpha=0.2)
    nodes = uniform_mesh(p0, 8)
    u0 = solve_p1_bar(p0, nodes)
    cert = create_cre_certificate(p0, nodes, u0)
    p1 = BarProblem(alpha=0.3)
    u1 = solve_p1_bar(p1, nodes)
    assert verify_cre_certificate(p1, nodes, u1, cert)["verdict"] == "ABSTAIN"


def test_certificate_bound_understatement_fails():
    p = BarProblem()
    nodes = uniform_mesh(p, 8)
    u = solve_p1_bar(p, nodes)
    cert = create_cre_certificate(p, nodes, u)
    cert["certified_energy_error_upper_bound"] = 0.0
    unsigned = {k: v for k, v in cert.items() if k != "certificate_sha256"}
    import hashlib
    import json
    cert["certificate_sha256"] = hashlib.sha256(
        json.dumps(unsigned, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()
    assert verify_cre_certificate(p, nodes, u, cert)["verdict"] == "FAIL"


def test_missing_certificate_abstains_and_degenerate_mesh_fails():
    p = BarProblem()
    nodes = uniform_mesh(p, 4)
    u = solve_p1_bar(p, nodes)
    assert verify_cre_certificate(p, nodes, u, None)["verdict"] == "ABSTAIN"
    assert verify_cre_certificate(p, [0.0, 0.5, 0.5, 1.0], [0.0] * 4, {})["verdict"] == "FAIL"


def test_dependency_closure_tampering_abstains():
    p = BarProblem()
    nodes = uniform_mesh(p, 8)
    u = solve_p1_bar(p, nodes)
    cert = create_cre_certificate(p, nodes, u)
    cert["dependency_closure_sha256"] = "0" * 64
    unsigned = {k: v for k, v in cert.items() if k != "certificate_sha256"}
    import hashlib
    import json
    cert["certificate_sha256"] = hashlib.sha256(
        json.dumps(unsigned, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()
    assert verify_cre_certificate(p, nodes, u, cert)["reason"] == "dependency_closure_mismatch"


def test_solution_transplant_abstains():
    p = BarProblem()
    nodes = uniform_mesh(p, 8)
    u = solve_p1_bar(p, nodes)
    cert = create_cre_certificate(p, nodes, u)
    altered = u[:]
    altered[-1] += 1e-4
    assert verify_cre_certificate(p, nodes, altered, cert)["reason"] == "revision_or_artifact_binding_mismatch"


def test_classical_relocation_improves_the_declared_manufactured_case():
    p = BarProblem()
    uniform = uniform_mesh(p, 8)
    relocated = classical_monitor_mesh(p, 8)
    uniform_error = energy_error(p, uniform, solve_p1_bar(p, uniform))
    relocated_error = energy_error(p, relocated, solve_p1_bar(p, relocated))
    assert relocated_error < uniform_error
