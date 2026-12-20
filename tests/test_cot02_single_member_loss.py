"""COT-02 topology gate for the existing canonical three-member truss.

The canonical model is a triangle with three free global DOFs. Removing any
single member leaves at most two independent axial constraints and therefore
creates a mechanism. These tests prevent the LDO-01 reduced fixed-end-member
scenario set from being misapplied to this different support topology.
"""
import pytest

from tessera_adapters.opensees_truss import direct_stiffness
from tessera_core.benchmarks import three_member_truss


@pytest.mark.parametrize("removed_member_id", [1, 2, 3])
def test_single_member_removal_is_rejected_as_unstable(removed_member_id):
    model = three_member_truss().to_opensees_truss_adapter_dict()
    model["members"] = [
        member for member in model["members"]
        if member["id"] != removed_member_id
    ]

    with pytest.raises(ValueError, match="UNSTABLE_OR_MECHANISM"):
        direct_stiffness(model, model["load_N"])


def test_intact_canonical_model_remains_solvable():
    model = three_member_truss().to_opensees_truss_adapter_dict()
    result = direct_stiffness(model, model["load_N"])

    assert set(result["axial_forces"]) == {1, 2, 3}
    assert all(abs(value) > 0.0 for value in result["axial_forces"].values())
