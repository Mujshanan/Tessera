import pytest

from tessera_core.benchmarks import three_member_truss
from tessera_core.structural_model import (
    NodalLoad2D,
    Support2D,
    TrussModel2D,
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
    broken = TrussModel2D(
        **{
            **model.__dict__,
            "members": (
                model.members[0],
                model.members[1],
                type(model.members[2])(3, 2, 99, "STEEL-200GPA", "AREA-1000MM2"),
            ),
        }
    )
    with pytest.raises(ValueError, match="MEMBER_NODE_UNKNOWN"):
        broken.validate()


def test_unknown_load_node_is_rejected():
    model = three_member_truss()
    broken = TrussModel2D(**{**model.__dict__, "loads": (NodalLoad2D(99, 0, -1),)})
    with pytest.raises(ValueError, match="LOAD_NODE_UNKNOWN"):
        broken.validate()


def test_duplicate_support_is_rejected():
    model = three_member_truss()
    broken = TrussModel2D(
        **{**model.__dict__, "supports": model.supports + (Support2D(1, True, False),)}
    )
    with pytest.raises(ValueError, match="SUPPORT_DUPLICATE"):
        broken.validate()


def test_zero_area_is_rejected():
    model = three_member_truss()
    from tessera_core.structural_model import TrussSection

    broken = TrussModel2D(
        **{**model.__dict__, "sections": (TrussSection("AREA-1000MM2", 0.0),)}
    )
    with pytest.raises(ValueError, match="value must be positive"):
        broken.validate()


def test_adapter_refuses_multiple_loads_instead_of_dropping_data():
    model = three_member_truss()
    broken = TrussModel2D(
        **{
            **model.__dict__,
            "loads": model.loads + (NodalLoad2D(1, 0.0, -1.0),),
        }
    )
    with pytest.raises(ValueError, match="ADAPTER_REQUIRES_ONE_NODAL_LOAD"):
        broken.to_opensees_truss_adapter_dict()
