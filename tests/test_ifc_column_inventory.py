from pathlib import Path
import sys
from types import ModuleType

from tessera_adapters.ifc_column_inventory import build_structural_column_inventory
from tessera_adapters.ifc_import import import_ifc_file


class FakeIfcEntity:
    def __init__(self, global_id, entity_type, step_id, *, name=None, tag=None, container=None):
        self.GlobalId = global_id
        self.Name = name
        self.Description = None
        self.Tag = tag
        self.PredefinedType = None
        self._entity_type = entity_type
        self._step_id = step_id
        self._container = container

    def is_a(self, type_name=None):
        if type_name is None:
            return self._entity_type
        if type_name == "IfcColumn":
            return self._entity_type in {"IfcColumn", "IfcColumnStandardCase"}
        return False

    def id(self):
        return self._step_id


def _install_fake_ifcopenshell(monkeypatch, elements):
    package = ModuleType("ifcopenshell")
    package.__path__ = []
    util_package = ModuleType("ifcopenshell.util")
    util_package.__path__ = []
    element_module = ModuleType("ifcopenshell.util.element")
    element_module.get_container = lambda element: element._container
    element_module.get_psets = lambda element, should_inherit=True: {}
    package.open = lambda path: type(
        "FakeModel", (), {"schema": "IFC4", "by_type": lambda self, name: elements}
    )()
    package.util = util_package
    util_package.element = element_module
    monkeypatch.setitem(sys.modules, "ifcopenshell", package)
    monkeypatch.setitem(sys.modules, "ifcopenshell.util", util_package)
    monkeypatch.setitem(sys.modules, "ifcopenshell.util.element", element_module)


def _import(path):
    return import_ifc_file(
        path,
        project_id="BUILDING-001",
        model_id="PHYSICAL-IFC",
        base_revision_id="R014",
        imported_by="test-suite",
    )


def test_inventory_uses_ifc_schema_inheritance_and_excludes_beams(tmp_path, monkeypatch):
    source = tmp_path / "multi.ifc"
    source.write_bytes(b"IFC4 MULTI OBJECT FIXTURE")
    storey_01 = FakeIfcEntity("STOREY-01", "IfcBuildingStorey", 101, name="Level 01")
    storey_02 = FakeIfcEntity("STOREY-02", "IfcBuildingStorey", 102, name="Level 02")
    elements = [
        FakeIfcEntity("COL-02", "IfcColumnStandardCase", 2, name="Column B", tag="C01", container=storey_02),
        FakeIfcEntity("BEAM-01", "IfcBeam", 3, name="Beam", tag="B01", container=storey_01),
        FakeIfcEntity("COL-01", "IfcColumn", 1, name="Column A", tag="C01", container=storey_01),
    ]
    _install_fake_ifcopenshell(monkeypatch, elements)

    batch = _import(source)
    inventory = build_structural_column_inventory(batch)

    assert inventory.summary.candidate_count == 3
    assert inventory.summary.column_count == 2
    assert inventory.summary.non_column_count == 1
    assert inventory.summary.unknown_classification_count == 0
    assert inventory.summary.excluded_count == 0
    assert inventory.inventory_accepted is True
    assert [row.ifc_global_id for row in inventory.records] == ["COL-01", "COL-02"]
    assert [row.ifc_entity_type for row in inventory.records] == [
        "IfcColumn", "IfcColumnStandardCase"
    ]
    assert [row.tag for row in inventory.records] == ["C01", "C01"]
    assert [row.storey_global_id for row in inventory.records] == [
        "STOREY-01", "STOREY-02"
    ]
    assert all(row.classification_method == "IFC_SCHEMA_IS_A" for row in inventory.records)
    assert all(row.review_status == "UNREVIEWED" for row in inventory.records)
    assert all(row.step_entity_id for row in inventory.records)


def test_candidate_identity_is_stable_across_reimports(tmp_path, monkeypatch):
    source = tmp_path / "stable.ifc"
    source.write_bytes(b"IDENTICAL IFC BYTES")
    elements = [FakeIfcEntity("COL-STABLE", "IfcColumn", 7)]
    _install_fake_ifcopenshell(monkeypatch, elements)

    first = build_structural_column_inventory(_import(source))
    second = build_structural_column_inventory(_import(source))

    assert first.source_snapshot_id != second.source_snapshot_id
    assert first.records[0].engineering_candidate_id == second.records[0].engineering_candidate_id
    assert first.records[0].ifc_global_id == second.records[0].ifc_global_id


def test_excluded_or_unclassifiable_source_candidates_prevent_acceptance(tmp_path, monkeypatch):
    source = tmp_path / "incomplete.ifc"
    source.write_bytes(b"INCOMPLETE IFC BYTES")
    elements = [
        FakeIfcEntity(None, "IfcColumn", 8),
        FakeIfcEntity("COL-OK", "IfcColumn", 9),
    ]
    _install_fake_ifcopenshell(monkeypatch, elements)

    inventory = build_structural_column_inventory(_import(source))

    assert inventory.summary.candidate_count == 2
    assert inventory.summary.column_count == 1
    assert inventory.summary.excluded_count == 1
    assert inventory.inventory_accepted is False


def test_multi_storey_ifc4_fixture_extracts_columns_and_excludes_beam():
    import pytest

    pytest.importorskip("ifcopenshell")
    fixture = Path(__file__).parent / "fixtures" / "ifc" / "building_structural_inventory.ifc"
    inventory = build_structural_column_inventory(_import(fixture))

    assert inventory.summary.candidate_count == 3
    assert inventory.summary.column_count == 2
    assert inventory.summary.non_column_count == 1
    assert inventory.inventory_accepted is True
    assert [row.ifc_global_id for row in inventory.records] == [
        "0AAAAAAAAAAAAAAAAAAAAA", "2XQ$n5SLP5MBLyL44paFxT"
    ]
    assert [row.ifc_entity_type for row in inventory.records] == [
        "IfcColumnStandardCase", "IfcColumn"
    ]
    assert [row.tag for row in inventory.records] == ["C02", "C01"]
    assert [row.storey_global_id for row in inventory.records] == [
        "3DDDDDDDDDDDDDDDDDDDDD",
        "2CCCCCCCCCCCCCCCCCCCCC",
    ]


def test_unknown_schema_classification_is_not_silently_excluded(tmp_path, monkeypatch):
    source = tmp_path / "unknown.ifc"
    source.write_bytes(b"UNKNOWN IFC CLASSIFICATION")

    class UnknownColumnClassification(FakeIfcEntity):
        def is_a(self, type_name=None):
            if type_name is None:
                return self._entity_type
            raise RuntimeError("synthetic schema query failure")

    _install_fake_ifcopenshell(
        monkeypatch,
        [UnknownColumnClassification("UNKNOWN-01", "IfcElement", 11)],
    )
    inventory = build_structural_column_inventory(_import(source))

    assert inventory.summary.candidate_count == 1
    assert inventory.summary.column_count == 0
    assert inventory.summary.unknown_classification_count == 1
    assert inventory.inventory_accepted is False
