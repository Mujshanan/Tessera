from types import SimpleNamespace

import pytest

from tessera_ifc.reader import inventory_model


class FakeEntity:
    def __init__(self, guid, kind, **attrs):
        self.GlobalId = guid
        self._kind = kind
        for key, value in attrs.items():
            setattr(self, key, value)

    def is_a(self):
        return self._kind


class FakeModel:
    schema = "IFC4"

    def __init__(self, mapping):
        self.mapping = mapping

    def by_type(self, kind):
        return self.mapping.get(kind, [])


def test_inventory_preserves_source_identity_and_hash():
    member = FakeEntity("member-guid", "IfcStructuralCurveMember",
                        Name="Column 1", PredefinedType="柱")
    model = FakeModel({"IfcStructuralCurveMember": [member]})
    result = inventory_model(model, b"IFC-SPF-fixture")
    assert result["source"]["ifc_schema"] == "IFC4"
    assert result["structural_entities"][0]["source_id"] == "member-guid"
    assert result["counts"]["curve_members"] == 1
    assert result["status"] == "INCOMPLETE"
    assert "GEOMETRY_NOT_NORMALIZED" in result["issues"]


def test_inventory_does_not_invent_missing_structural_model():
    model = FakeModel({})
    result = inventory_model(model, b"source")
    assert result["counts"]["analysis_models"] == 0
    assert "NO_EXPLICIT_STRUCTURAL_ANALYSIS_MODEL" in result["issues"]
    assert result["status"] == "INCOMPLETE"


def test_entity_without_stable_source_id_is_rejected():
    class NoId:
        def is_a(self):
            return "IfcStructuralCurveMember"

    model = FakeModel({"IfcStructuralCurveMember": [NoId()]})
    with pytest.raises(ValueError, match="neither GlobalId nor STEP id"):
        inventory_model(model, b"source")


def test_relationship_endpoints_are_preserved():
    member = FakeEntity("member-guid", "IfcStructuralCurveMember")
    connection = FakeEntity("connection-guid", "IfcStructuralPointConnection")
    rel = FakeEntity("rel-guid", "IfcRelConnectsStructuralMember",
                     RelatingStructuralMember=member,
                     RelatedStructuralConnection=connection)
    model = FakeModel({
        "IfcStructuralCurveMember": [member],
        "IfcStructuralPointConnection": [connection],
        "IfcRelConnectsStructuralMember": [rel],
    })
    result = inventory_model(model, b"source")
    assert result["structural_relationships"] == [{
        "source_id": "rel-guid",
        "ifc_type": "IfcRelConnectsStructuralMember",
        "relating_member": "member-guid",
        "related_connection": "connection-guid",
    }]

def test_read_ifc_uses_optional_ifcopenshell_parser(tmp_path, monkeypatch):
    import sys
    from types import ModuleType

    from tessera_ifc.reader import read_ifc

    source = tmp_path / "model.ifc"
    source.write_bytes(b"ISO-10303-21;")
    fake_module = ModuleType("ifcopenshell")
    fake_module.open = lambda filename: FakeModel({})
    monkeypatch.setitem(sys.modules, "ifcopenshell", fake_module)

    result = read_ifc(source)
    assert result["source"]["file_sha256"]
    assert result["source"]["byte_length"] == len(b"ISO-10303-21;")
    assert result["status"] == "INCOMPLETE"

def test_real_ifcopenshell_parser_extracts_explicit_structural_entities(tmp_path):
    ifcopenshell = pytest.importorskip("ifcopenshell")
    source = tmp_path / "structural-truss.ifc"
    model = ifcopenshell.file(schema="IFC4")

    analysis = model.create_entity(
        "IfcStructuralAnalysisModel",
        GlobalId=ifcopenshell.guid.new(),
        Name="Three-member truss analysis",
    )
    member = model.create_entity(
        "IfcStructuralCurveMember",
        GlobalId=ifcopenshell.guid.new(),
        Name="Truss member 1",
        PredefinedType="PIN_JOINED_MEMBER",
    )
    connection = model.create_entity(
        "IfcStructuralPointConnection",
        GlobalId=ifcopenshell.guid.new(),
        Name="Truss node 1",
    )
    relationship = model.create_entity(
        "IfcRelConnectsStructuralMember",
        GlobalId=ifcopenshell.guid.new(),
        RelatingStructuralMember=member,
        RelatedStructuralConnection=connection,
    )
    model.write(str(source))

    from tessera_ifc.reader import read_ifc

    result = read_ifc(source)
    assert result["source"]["ifc_schema"].upper() == "IFC4"
    assert result["source"]["byte_length"] > 0
    assert result["source"]["file_sha256"]
    assert result["counts"] == {
        "analysis_models": 1,
        "curve_members": 1,
        "surface_members": 0,
        "relationships": 1,
    }
    assert result["structural_entities"][0]["source_id"] == analysis.GlobalId
    assert result["structural_relationships"] == [{
        "source_id": relationship.GlobalId,
        "ifc_type": "IfcRelConnectsStructuralMember",
        "relating_member": member.GlobalId,
        "related_connection": connection.GlobalId,
    }]
    assert result["status"] == "INVENTORIED_NOT_NORMALIZED"
    assert "GEOMETRY_NOT_NORMALIZED" in result["issues"]
