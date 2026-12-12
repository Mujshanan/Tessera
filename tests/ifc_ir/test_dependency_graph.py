from tessera_core.dependency_graph import (
    DepEdge, DepKind, DepState, DependencyGraph, Disposition, Predicate,
    build_two_layer_truss_graph,
)


def resolved(names):
    return {name: DepState.RESOLVED for name in names}


def test_layer_two_limit_change_reuses_layer_one_only():
    graph = build_two_layer_truss_graph()
    old = {
        "geometry": "g1", "connectivity": "c1", "material_E": 200e9,
        "section_area": .001, "supports": "s1", "loads": "l1",
        "solver_config": "solver-v1", "analysis_assumptions": "linear",
        "mesh_or_element_formulation": "truss2d", "dsm_result": "d1",
        "opensees_result": "o1", "cross_solver_tolerance": 1e-10,
        "allowable_disp": .003, "code_clause_id": "CL-1", "L1_SOLVE_CERT": "l1-hash",
    }
    new = dict(old, allowable_disp=.002)
    l1deps = graph.effective_deps("L1_SOLVE_CERT", old)
    l2deps = graph.effective_deps("L2_ACCEPT_CERT", old)
    assert graph.inheritance_disposition(
        "L1_SOLVE_CERT", old, new, resolved(l1deps), resolved(l1deps)
    ) == Disposition.INHERITED
    assert graph.inheritance_disposition(
        "L2_ACCEPT_CERT", old, new, resolved(l2deps), resolved(l2deps)
    ) == Disposition.REVALIDATE


def test_load_change_invalidates_both_layers():
    graph = build_two_layer_truss_graph()
    old = {"geometry": 1, "connectivity": 1, "material_E": 200e9,
           "section_area": .001, "supports": 1, "loads": 1000,
           "solver_config": 1, "analysis_assumptions": 1,
           "mesh_or_element_formulation": 1, "dsm_result": 1,
           "opensees_result": 1, "cross_solver_tolerance": 1e-10,
           "allowable_disp": .003, "code_clause_id": "CL-1", "L1_SOLVE_CERT": "l1-hash"}
    new = dict(old, loads=1200)
    for cert in ("L1_SOLVE_CERT", "L2_ACCEPT_CERT"):
        deps = graph.effective_deps(cert, old) | graph.effective_deps(cert, new)
        assert graph.inheritance_disposition(
            cert, old, new, resolved(deps), resolved(deps)
        ) == Disposition.REVALIDATE


def test_missing_dependency_abstains():
    graph = build_two_layer_truss_graph()
    values = {"geometry": 1, "connectivity": 1, "material_E": 1,
              "section_area": 1, "supports": 1, "loads": 1,
              "solver_config": 1, "analysis_assumptions": 1,
              "mesh_or_element_formulation": 1, "dsm_result": 1,
              "opensees_result": 1, "cross_solver_tolerance": 1e-10}
    deps = graph.effective_deps("L1_SOLVE_CERT", values)
    statuses = resolved(deps)
    statuses["loads"] = DepState.MISSING
    assert graph.inheritance_disposition(
        "L1_SOLVE_CERT", values, values, statuses, statuses
    ) == Disposition.ABSTAIN


def test_conditional_guard_inputs_are_dependencies_even_when_inactive():
    graph = DependencyGraph()
    graph.add(DepEdge(
        "L1", "buckling_check", DepKind.CONDITIONAL,
        Predicate("slenderness_ratio", "numeric_gte", 150, expected_key="buckling_threshold"),
        guard_deps=("slenderness_ratio", "buckling_threshold"),
    ))
    values = {"slenderness_ratio": 100, "buckling_threshold": 150}
    assert graph.effective_deps("L1", values) == {
        "slenderness_ratio", "buckling_threshold"
    }
    changed = dict(values, slenderness_ratio=160)
    olddeps = graph.effective_deps("L1", values)
    newdeps = graph.effective_deps("L1", changed)
    assert {"slenderness_ratio", "buckling_threshold"}.issubset(olddeps)
    assert {"slenderness_ratio", "buckling_threshold", "buckling_check"}.issubset(newdeps)
    assert graph.active_signature("L1", values) != graph.active_signature("L1", changed)


def test_unresolved_guard_abstains():
    graph = DependencyGraph()
    graph.add(DepEdge(
        "L1", "second_order", DepKind.CONDITIONAL,
        Predicate("load_ratio", "numeric_gte", .2),
        guard_deps=("load_ratio",),
    ))
    assert graph.inheritance_disposition(
        "L1", {}, {}, {}, {}
    ) == Disposition.ABSTAIN


def test_unrelated_unresolved_conditional_edge_does_not_block_inheritance():
    graph = DependencyGraph()
    graph.add(DepEdge("L1", "geometry"))
    graph.add(DepEdge(
        "UNRELATED", "second_order", DepKind.CONDITIONAL,
        Predicate("missing_guard", "numeric_gte", 0),
        guard_deps=("missing_guard",),
    ))
    values = {"geometry": "g1"}
    statuses = {"geometry": DepState.RESOLVED}
    assert graph.inheritance_disposition(
        "L1", values, values, statuses, statuses
    ) == Disposition.INHERITED
