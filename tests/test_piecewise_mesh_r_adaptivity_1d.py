from __future__ import annotations

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "prototypes" / "mesh_r_adaptivity_1d"))

from piecewise_bar import (  # noqa: E402
    PiecewiseBarProblem,
    cre_estimator,
    energy_error,
    interface_aligned_uniform_mesh,
    make_certificate,
    solve_p1,
    validate_mesh,
    verify_certificate,
)


def test_piecewise_material_problem_has_continuous_equilibrated_force():
    p = PiecewiseBarProblem()
    p.validate()
    assert math.isclose(p.exact_force(0.5 - 1e-12), p.exact_force(0.5 + 1e-12), abs_tol=1e-10)
    assert p.ea_at(0.25) == 1.0
    assert p.ea_at(0.75) == 4.0
    assert p.right_traction == p.exact_force(p.length)


def test_interface_aligned_mesh_and_p1_solution_are_admissible():
    p = PiecewiseBarProblem()
    nodes = interface_aligned_uniform_mesh(p, 6)
    validate_mesh(p, nodes)
    assert 0.5 in nodes
    u = solve_p1(p, nodes)
    assert len(u) == len(nodes)
    assert all(math.isfinite(v) for v in u)


def test_material_interface_not_in_mesh_abstains_from_admission():
    p = PiecewiseBarProblem()
    with_error = [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]
    try:
        validate_mesh(p, with_error)
    except ValueError as exc:
        assert "interface" in str(exc)
    else:
        raise AssertionError("mesh without material interface node was accepted")


def test_piecewise_cre_matches_manufactured_energy_error():
    p = PiecewiseBarProblem()
    for count in (3, 8, 15):
        nodes = interface_aligned_uniform_mesh(p, count)
        u = solve_p1(p, nodes)
        actual = energy_error(p, nodes, u)
        cre = cre_estimator(p, nodes, u)
        assert cre + 1e-10 >= actual
        assert math.isclose(cre, actual, rel_tol=3e-10, abs_tol=3e-10)


def test_piecewise_certificate_passes_and_binds_material_revision():
    p = PiecewiseBarProblem()
    nodes = interface_aligned_uniform_mesh(p, 8)
    u = solve_p1(p, nodes)
    cert = make_certificate(p, nodes, u)
    assert verify_certificate(p, nodes, u, cert)["verdict"] == "PASS"
    changed = PiecewiseBarProblem(ea_values=(1.0, 5.0))
    changed_u = solve_p1(changed, nodes)
    assert verify_certificate(changed, nodes, changed_u, cert)["verdict"] == "ABSTAIN"


def test_piecewise_certificate_detects_understated_bound():
    p = PiecewiseBarProblem()
    nodes = interface_aligned_uniform_mesh(p, 8)
    u = solve_p1(p, nodes)
    cert = make_certificate(p, nodes, u)
    cert["upper_bound"] = 0.0
    import hashlib
    import json
    unsigned = {k: v for k, v in cert.items() if k != "certificate_sha256"}
    cert["certificate_sha256"] = hashlib.sha256(
        json.dumps(unsigned, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()
    assert verify_certificate(p, nodes, u, cert)["verdict"] == "FAIL"


def test_piecewise_missing_certificate_abstains():
    p = PiecewiseBarProblem()
    nodes = interface_aligned_uniform_mesh(p, 4)
    u = solve_p1(p, nodes)
    assert verify_certificate(p, nodes, u, None)["verdict"] == "ABSTAIN"


def test_localized_load_is_supported_only_on_declared_interval():
    p = PiecewiseBarProblem()
    left, right = p.localized_load_interval
    assert math.isclose(p.force_derivative(left), p.force_amplitude * (1 - 2*left/p.length) / p.length)
    assert math.isclose(p.force_derivative(right), p.force_amplitude * (1 - 2*right/p.length) / p.length)
    midpoint = left + 0.3 * (right - left)
    base_derivative = p.force_amplitude * (1 - 2*midpoint/p.length) / p.length
    assert not math.isclose(p.force_derivative(midpoint), base_derivative)


def test_mesh_must_align_localized_load_boundaries():
    p = PiecewiseBarProblem()
    bad = [0.0, 0.25, 0.5, 0.75, 1.0]
    try:
        validate_mesh(p, bad)
    except ValueError as exc:
        assert "localized-load" in str(exc)
    else:
        raise AssertionError("mesh crossing localized-load breakpoints was accepted")


def test_localized_load_cre_matches_manufactured_energy_error():
    p = PiecewiseBarProblem()
    nodes = interface_aligned_uniform_mesh(p, 12)
    u = solve_p1(p, nodes)
    actual = energy_error(p, nodes, u)
    cre = cre_estimator(p, nodes, u)
    assert cre + 1e-9 >= actual
    assert math.isclose(cre, actual, rel_tol=2e-8, abs_tol=2e-8)


def test_certificate_is_invalidated_after_load_revision():
    p = PiecewiseBarProblem()
    nodes = interface_aligned_uniform_mesh(p, 8)
    u = solve_p1(p, nodes)
    cert = make_certificate(p, nodes, u)
    changed = PiecewiseBarProblem(localized_force_amplitude=1.1)
    changed_u = solve_p1(changed, nodes)
    assert verify_certificate(changed, nodes, changed_u, cert)["verdict"] == "ABSTAIN"
