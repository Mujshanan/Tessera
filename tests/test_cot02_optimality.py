"""COT-02 convex optimality and exact parametric certificate transport tests."""
from copy import deepcopy

import pytest

from tessera_adapters.opensees_truss import direct_stiffness
from tessera_core.benchmarks import three_member_truss
from tessera_core.cot02_optimality import (
    COT02Problem,
    solve_cot02_compliance_sizing,
    transport_load_scale,
    verify_cot02_certificate,
)


def adapter(load_n=100_000.0):
    return three_member_truss(load_n).to_opensees_truss_adapter_dict()


def with_candidate_areas(model, areas):
    changed = deepcopy(model)
    for member, area in zip(changed["members"], areas, strict=True):
        member["area"] = float(area)
    return changed


def test_intact_model_has_independently_verified_global_optimum_certificate():
    model = adapter()
    problem = COT02Problem()
    certificate, verification = solve_cot02_compliance_sizing(model, problem)

    assert verification["status"] == "PASS"
    assert verification["checks"]["primal_feasibility"]
    assert verification["checks"]["equilibrium"]
    assert verification["checks"]["stationarity"]
    assert verification["checks"]["complementarity"]
    assert verification["checks"]["minimum_eigenvalue_positive"]

    candidate = with_candidate_areas(model, certificate["areas_m2"])
    response = direct_stiffness(candidate, candidate["load_N"])
    assert abs(response["displacements"][3][1]) <= problem.max_vertical_displacement_m * (1 + 1e-7)


def test_positive_load_and_area_scaling_transports_global_optimum_certificate():
    source = adapter(100_000.0)
    source_problem = COT02Problem()
    source_certificate, _ = solve_cot02_compliance_sizing(source, source_problem)

    gamma = 1.25
    target = adapter(125_000.0)
    target_problem = COT02Problem(
        area_min_m2=gamma * source_problem.area_min_m2,
        area_max_m2=gamma * source_problem.area_max_m2,
        max_vertical_displacement_m=source_problem.max_vertical_displacement_m,
        revision_id="COT02-R1",
    )
    transported, verification = transport_load_scale(
        source, source_problem, source_certificate, target, target_problem
    )

    assert transported is not None
    assert verification["status"] == "PASS"
    assert transported["transport"]["gamma"] == pytest.approx(gamma)
    assert transported["areas_m2"] == pytest.approx(
        [gamma * area for area in source_certificate["areas_m2"]]
    )

    candidate = with_candidate_areas(target, transported["areas_m2"])
    response = direct_stiffness(candidate, candidate["load_N"])
    assert abs(response["displacements"][3][1]) <= target_problem.max_vertical_displacement_m * (1 + 1e-7)


def test_load_change_without_transformation_invalidates_source_certificate():
    source = adapter(100_000.0)
    problem = COT02Problem()
    certificate, _ = solve_cot02_compliance_sizing(source, problem)
    changed_load = adapter(125_000.0)

    result = verify_cot02_certificate(changed_load, problem, certificate)
    assert result["status"] == "ABSTAIN"
    assert result["reason"] == "TARGET_BINDING_MISMATCH"


def test_changed_geometry_or_unscaled_bounds_forces_abstention():
    source = adapter()
    source_problem = COT02Problem()
    certificate, _ = solve_cot02_compliance_sizing(source, source_problem)

    changed_geometry = deepcopy(source)
    changed_geometry["nodes"][3] = (2.0, 3.1)
    target_problem = COT02Problem()
    transported, result = transport_load_scale(
        source, source_problem, certificate, changed_geometry, target_problem
    )
    assert transported is None
    assert result["status"] == "ABSTAIN"

    gamma = 1.25
    target = adapter(125_000.0)
    unscaled_problem = COT02Problem()
    transported, result = transport_load_scale(
        source, source_problem, certificate, target, unscaled_problem
    )
    assert transported is None
    assert result["status"] == "ABSTAIN"


def test_tampered_dual_multiplier_fails_kkt_check():
    model = adapter()
    problem = COT02Problem()
    certificate, _ = solve_cot02_compliance_sizing(model, problem)
    certificate["compliance_multiplier"] *= 1.5

    result = verify_cot02_certificate(model, problem, certificate)
    assert result["status"] == "FAIL"
    assert not result["checks"]["stationarity"]



def test_revision_and_candidate_identity_tampering_abstains():
    model = adapter()
    problem = COT02Problem(revision_id="COT02-R0")
    certificate, _ = solve_cot02_compliance_sizing(model, problem)

    wrong_revision = deepcopy(certificate)
    wrong_revision["target_revision"] = "COT02-R99"
    result = verify_cot02_certificate(model, problem, wrong_revision)
    assert result["status"] == "ABSTAIN"

    changed_candidate = deepcopy(certificate)
    changed_candidate["areas_m2"][0] *= 1.01
    result = verify_cot02_certificate(model, problem, changed_candidate)
    assert result["status"] == "ABSTAIN"
    assert result["reason"] == "CANDIDATE_BINDING_MISMATCH"

    wrong_verifier = deepcopy(certificate)
    wrong_verifier["verifier_identity"] = "unknown-checker"
    result = verify_cot02_certificate(model, problem, wrong_verifier)
    assert result["status"] == "ABSTAIN"
    assert result["reason"] == "VERIFIER_IDENTITY_MISMATCH"


def test_member_order_change_invalidates_area_vector_binding():
    source = adapter()
    source_problem = COT02Problem()
    certificate, _ = solve_cot02_compliance_sizing(source, source_problem)
    reordered = deepcopy(source)
    reordered["members"] = list(reversed(reordered["members"]))

    transported, result = transport_load_scale(
        source, source_problem, certificate, reordered, COT02Problem()
    )
    assert transported is None
    assert result["status"] == "ABSTAIN"


def test_unsupported_certificate_schema_abstains():
    model = adapter()
    problem = COT02Problem()
    certificate, _ = solve_cot02_compliance_sizing(model, problem)
    certificate["schema"] = "unknown.schema.v99"

    result = verify_cot02_certificate(model, problem, certificate)
    assert result["status"] == "ABSTAIN"
    assert result["reason"] == "CERTIFICATE_SCHEMA_UNSUPPORTED"


def test_non_scaling_design_changes_force_fail_closed_abstention():
    source = adapter(100_000.0)
    source_problem = COT02Problem(revision_id="COT02-NONSCALING-SOURCE")
    certificate, verification = solve_cot02_compliance_sizing(source, source_problem)
    assert verification["status"] == "PASS"

    gamma = 1.25
    target_problem = COT02Problem(
        area_min_m2=gamma * source_problem.area_min_m2,
        area_max_m2=gamma * source_problem.area_max_m2,
        max_vertical_displacement_m=source_problem.max_vertical_displacement_m,
        revision_id="COT02-NONSCALING-TARGET",
    )
    target = adapter(125_000.0)

    changed_geometry = deepcopy(target)
    changed_geometry["nodes"][3] = (2.1, 3.0)
    changed_material = deepcopy(target)
    changed_material["E"] *= 1.05
    changed_load_application = deepcopy(target)
    changed_load_application["load_node"] = 2

    changed_displacement_limit = COT02Problem(
        area_min_m2=target_problem.area_min_m2,
        area_max_m2=target_problem.area_max_m2,
        max_vertical_displacement_m=1.1 * target_problem.max_vertical_displacement_m,
        revision_id="COT02-NONSCALING-TARGET",
    )
    changed_area_bounds = COT02Problem(
        area_min_m2=target_problem.area_min_m2,
        area_max_m2=1.01 * target_problem.area_max_m2,
        max_vertical_displacement_m=target_problem.max_vertical_displacement_m,
        revision_id="COT02-NONSCALING-TARGET",
    )

    cases = [
        (changed_geometry, target_problem),
        (changed_material, target_problem),
        (changed_load_application, target_problem),
        (target, changed_displacement_limit),
        (target, changed_area_bounds),
    ]
    for changed_model, changed_problem in cases:
        transported, result = transport_load_scale(
            source, source_problem, certificate, changed_model, changed_problem
        )
        assert transported is None
        assert result["status"] == "ABSTAIN"
