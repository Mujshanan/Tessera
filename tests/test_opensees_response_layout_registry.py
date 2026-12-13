import importlib.util
from pathlib import Path

import pytest


MODULE_PATH = (
    Path(__file__).parents[1]
    / "prototypes"
    / "opensees_response_layout_registry.py"
)
SPEC = importlib.util.spec_from_file_location("opensees_response_layout_registry", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


LAYOUT_ID = "OPENSEES-ELASTICBEAMCOLUMN-2D-LOCALFORCE-0.1"


def resolve(**overrides):
    context = {
        "layout_id": LAYOUT_ID,
        "solver": "OpenSeesPy",
        "element_type": "elasticBeamColumn",
        "response_query": "localForce",
        "ndm": 2,
        "ndf_per_node": 3,
        "response_length": 6,
    }
    context.update(overrides)
    return MODULE.resolve_response_layout(**context)


def test_registry_resolves_only_the_explicitly_registered_layout():
    assert MODULE.registered_layout_ids() == (LAYOUT_ID,)
    layout = resolve()
    assert layout.component_slots == ("N_i", "V_i", "M_i", "N_j", "V_j", "M_j")
    assert len(layout.validated_fixtures) == 2
    assert "no axis transformation" in layout.interpretation_scope


@pytest.mark.parametrize("overrides", [
    {"layout_id": "UNKNOWN-LAYOUT"},
    {"solver": "OtherSolver"},
    {"element_type": "forceBeamColumn"},
    {"response_query": "section"},
    {"ndm": 3},
    {"ndf_per_node": 6},
    {"response_length": 12},
])
def test_registry_fails_closed_on_unknown_or_mismatched_context(overrides):
    with pytest.raises(MODULE.ResponseLayoutError):
        resolve(**overrides)


def test_slot_mapping_preserves_raw_values_and_signs():
    layout = resolve()
    raw = [-1.0, 2.0, -3.0, 4.0, -5.0, 6.0]
    mapped = MODULE.map_raw_response_slots(layout, raw)

    assert mapped == {
        "N_i": -1.0,
        "V_i": 2.0,
        "M_i": -3.0,
        "N_j": 4.0,
        "V_j": -5.0,
        "M_j": 6.0,
    }


def test_slot_mapping_rejects_wrong_length_nonfinite_and_non_numeric_values():
    layout = resolve()
    with pytest.raises(MODULE.ResponseLayoutError, match="LENGTH_MISMATCH"):
        MODULE.map_raw_response_slots(layout, [1.0, 2.0])
    with pytest.raises(MODULE.ResponseLayoutError, match="NONFINITE"):
        MODULE.map_raw_response_slots(layout, [1.0, 2.0, 3.0, 4.0, 5.0, float("nan")])
    with pytest.raises(MODULE.ResponseLayoutError, match="NON_NUMERIC"):
        MODULE.map_raw_response_slots(layout, [1.0, 2.0, 3.0, 4.0, 5.0, "6"])
