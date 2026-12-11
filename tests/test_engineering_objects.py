import math
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from tessera_core.engineering_objects import (
    EngineeringObject, ModelSnapshot, PropertyRecord, Representation,
    RepresentationLink,
)


def test_canonical_object_identity_is_application_independent():
    obj = EngineeringObject(
        id="TESSERA-COLUMN-001",
        project_id="BUILDING-001",
        object_type="structural_column",
        mark="C01",
        created_revision_id="R014",
        created_at=datetime.now(timezone.utc),
    )
    assert obj.id == "TESSERA-COLUMN-001"
    assert obj.mark == "C01"
    with pytest.raises(ValidationError):
        obj.mark = "C02"


def test_representation_uses_native_identity_and_snapshot_provenance():
    rep = Representation(
        id="REP-001",
        project_id="BUILDING-001",
        application="IFC",
        model_id="STRUCTURAL-MODEL",
        native_object_id="2XQ$n5SLP5MBLyL44paFxT",
        native_object_type="IfcColumn",
        source_snapshot_id="SNAP-014",
        observed_against_revision_id="R014",
    )
    assert rep.native_object_id == "2XQ$n5SLP5MBLyL44paFxT"
    assert rep.source_snapshot_id == "SNAP-014"


def test_confirmed_representation_link_requires_review_or_explicit_identifier():
    with pytest.raises(ValidationError):
        RepresentationLink(
            id="LINK-001",
            engineering_object_id="TESSERA-COLUMN-001",
            representation_id="REP-001",
            relationship="physical_representation",
            mapping_status="confirmed",
            mapping_method="geometric_matching",
            confidence=0.99,
            valid_from_revision_id="R014",
        )

    confirmed = RepresentationLink(
        id="LINK-002",
        engineering_object_id="TESSERA-COLUMN-001",
        representation_id="REP-001",
        relationship="physical_representation",
        mapping_status="confirmed",
        mapping_method="human_confirmed",
        confidence=1.0,
        valid_from_revision_id="R014",
        reviewed_by="engineer-001",
    )
    assert confirmed.mapping_status == "confirmed"


def test_confidence_must_be_finite_and_between_zero_and_one():
    base = dict(
        id="LINK-003",
        engineering_object_id="C01",
        representation_id="REP-001",
        relationship="analytical_representation",
        mapping_status="suggested",
        mapping_method="geometric_matching",
        valid_from_revision_id="R014",
    )
    for value in (-0.1, 1.1, math.inf, math.nan):
        with pytest.raises(ValidationError):
            RepresentationLink(**base, confidence=value)


def test_property_value_is_deeply_immutable_and_json_serializable():
    base = dict(
        id="PROP-001",
        engineering_object_id="C01",
        property_definition_id="structural.section.designation",
        unit=None,
        state="imported",
        source_type="ifc",
        source_snapshot_id="SNAP-014",
        valid_from_revision_id="R014",
    )
    record = PropertyRecord(**base, value={"catalogue": {"designation": "UC356"}})
    assert record.value["catalogue"]["designation"] == "UC356"
    with pytest.raises(TypeError):
        record.value["catalogue"]["designation"] = "UC305"
    assert record.model_dump()["value"] == {
        "catalogue": {"designation": "UC356"}
    }
    with pytest.raises(ValidationError):
        PropertyRecord(**base, value=float("nan"))


def test_model_snapshot_requires_sha256_and_timezone_aware_timestamp():
    valid = dict(
        id="SNAP-014",
        project_id="BUILDING-001",
        application="IFC",
        model_id="STRUCTURAL-MODEL",
        source_filename="building.ifc",
        source_file_sha256="a" * 64,
        source_schema="IFC4",
        adapter_version="0.1.0",
        imported_at=datetime.now(timezone.utc),
        imported_by="engineer-001",
        base_revision_id="R014",
    )
    assert ModelSnapshot(**valid).source_schema == "IFC4"
    with pytest.raises(ValidationError):
        ModelSnapshot(**{**valid, "source_file_sha256": "not-a-hash"})
    with pytest.raises(ValidationError):
        ModelSnapshot(**{
            **valid, "imported_at": datetime(2026, 12, 11),
        })



def test_imported_ifc_property_sets_are_deeply_immutable():
    from tessera_adapters.ifc_import import ImportedIfcObject

    representation = Representation(
        id="REP-PSET",
        project_id="BUILDING-001",
        application="IFC",
        model_id="STRUCTURAL-MODEL",
        native_object_id="2XQ$n5SLP5MBLyL44paFxT",
        native_object_type="IfcColumn",
        source_snapshot_id="SNAP-014",
        observed_against_revision_id="R014",
    )
    imported = ImportedIfcObject(
        representation=representation,
        object_type="IfcColumn",
        name="C01",
        property_sets={"Pset_Column": {"Section": {"Designation": "UC356"}}},
    )
    with pytest.raises(TypeError):
        imported.property_sets["Pset_Column"]["Section"]["Designation"] = "UC305"
    assert imported.model_dump()["property_sets"] == {
        "Pset_Column": {"Section": {"Designation": "UC356"}}
    }
