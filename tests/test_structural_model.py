import pytest
from dataclasses import replace

from tessera_core.benchmarks import three_member_truss
from tessera_core.structural_model import (
    NodalLoad2D,
    Node2D,
    Support2D,
    TrussModel2D,
    TrussMember,
)


def test_three_member_benchmark_validates_and_has_stable_fingerprint():
    model = three_member_truss()
    model.validate()
    assert model.fingerprint() == model.fingerprint()
    assert len(model.fingerprint()) == 64


def test_canonical_benchmark_maps_to_existing_adapter_contract():
    payload = three_member_truss().to_opensees_truss_adapter_dict()
    assert payload["E"] == 200e9
    assert payload["load_node"] == 3
    assert payload["load_N"] == 100_000.0
    assert payload["supports"] == {1: (1, 1), 2: (0, 1)}
    assert [member["area"] for member in payload["members"]] == [0.001] * 3


def test_load_change_changes_fingerprint():
    assert three_member_truss(100_000).fingerprint() != (
        three_member_truss(125_000).fingerprint()
    )


def test_unknown_member_node_is_rejected():
    model = three_member_truss()
    broken = replace(
        model,
        members=(
            model.members[0],
            model.members[1],
            replace(model.members[2], end_node=99),
        ),
    )
    with pytest.raises(ValueError, match="MEMBER_NODE_UNKNOWN"):
        broken.validate()


def test_unknown_load_node_is_rejected():
    model = three_member_truss()
    broken = replace(model, loads=(NodalLoad2D(99, 0, -1),))
    with pytest.raises(ValueError, match="LOAD_NODE_UNKNOWN"):
        broken.validate()


def test_duplicate_support_is_rejected():
    model = three_member_truss()
    broken = replace(
        model, supports=model.supports + (Support2D(1, True, False),)
    )
    with pytest.raises(ValueError, match="SUPPORT_DUPLICATE"):
        broken.validate()


def test_zero_area_is_rejected():
    model = three_member_truss()
    from tessera_core.structural_model import TrussSection

    broken = replace(model, sections=(TrussSection("AREA-1000MM2", 0.0),))
    with pytest.raises(ValueError, match="value must be positive"):
        broken.validate()


def test_adapter_refuses_multiple_loads_instead_of_dropping_data():
    model = three_member_truss()
    broken = replace(
        model, loads=model.loads + (NodalLoad2D(1, 0.0, -1.0),)
    )
    with pytest.raises(ValueError, match="ADAPTER_REQUIRES_ONE_NODAL_LOAD"):
        broken.to_opensees_truss_adapter_dict()


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("x_m", float("nan"), "value must be finite"),
        ("y_m", float("inf"), "value must be finite"),
        ("x_m", float("-inf"), "value must be finite"),
    ],
)
def test_non_finite_node_coordinates_are_rejected(field, value, message):
    model = three_member_truss()
    broken = replace(model, nodes=(replace(model.nodes[0], **{field: value}),) + model.nodes[1:])
    with pytest.raises(ValueError, match=message):
        broken.validate()


@pytest.mark.parametrize("bad_id", [True, 1.5, "1"])
def test_node_ids_must_be_integers_not_coercible_values(bad_id):
    model = three_member_truss()
    broken = replace(model, nodes=(replace(model.nodes[0], id=bad_id),) + model.nodes[1:])
    with pytest.raises(TypeError, match="integer identifier"):
        broken.validate()


def test_duplicate_node_and_member_ids_are_rejected():
    model = three_member_truss()
    duplicate_node = replace(model, nodes=model.nodes[:-1] + (replace(model.nodes[-1], id=model.nodes[0].id),))
    with pytest.raises(ValueError, match="NODE_ID_DUPLICATE"):
        duplicate_node.validate()

    duplicate_member = replace(model, members=model.members[:-1] + (replace(model.members[-1], id=model.members[0].id),))
    with pytest.raises(ValueError, match="MEMBER_ID_DUPLICATE"):
        duplicate_member.validate()


def test_disconnected_node_graph_is_rejected():
    model = three_member_truss()
    broken = replace(model, nodes=model.nodes + (Node2D(99, 9.0, 9.0),))
    with pytest.raises(ValueError, match="MODEL_DISCONNECTED"):
        broken.validate()


def test_non_finite_nodal_loads_are_rejected():
    model = three_member_truss()
    broken = replace(model, loads=(NodalLoad2D(3, float("nan"), -100_000.0),))
    with pytest.raises(ValueError, match="value must be finite"):
        broken.validate()


def test_invalid_material_and_section_references_are_rejected():
    model = three_member_truss()
    bad_material = replace(model, members=(replace(model.members[0], material_id="missing"),) + model.members[1:])
    with pytest.raises(ValueError, match="MEMBER_MATERIAL_UNKNOWN"):
        bad_material.validate()

    bad_section = replace(model, members=(replace(model.members[0], section_id="missing"),) + model.members[1:])
    with pytest.raises(ValueError, match="MEMBER_SECTION_UNKNOWN"):
        bad_section.validate()


def test_malformed_support_flags_are_rejected():
    model = three_member_truss()
    broken = replace(model, supports=(replace(model.supports[0], restrain_x=1),) + model.supports[1:])
    with pytest.raises(TypeError, match="SUPPORT_RESTRAINTS_MUST_BE_BOOLEAN"):
        broken.validate()


def test_member_with_distinct_nodes_at_same_coordinates_is_rejected():
    model = three_member_truss()
    nodes = (
        model.nodes[0],
        replace(model.nodes[1], x_m=model.nodes[0].x_m, y_m=model.nodes[0].y_m),
        model.nodes[2],
    )
    with pytest.raises(ValueError, match="MEMBER_ZERO_LENGTH"):
        replace(model, nodes=nodes).validate()


def test_member_with_same_start_and_end_node_is_rejected():
    model = three_member_truss()
    broken = replace(model, members=(replace(model.members[0], end_node=model.members[0].start_node),) + model.members[1:])
    with pytest.raises(ValueError, match="MEMBER_ZERO_SPAN"):
        broken.validate()
