import pytest
from pydantic import ValidationError

from tessera_core.representation_mapping import (
    AnalyticalObjectRef, PhysicalRepresentationRef, RepresentationMapping,
    invalidate_mappings,
)


def physical(rep_id="REP-P1", native_id="IFC-P1", snapshot="SNAP-01"):
    return PhysicalRepresentationRef(
        representation_id=rep_id, source_snapshot_id=snapshot,
        native_object_id=native_id, native_object_type="IfcColumn",
    )


def analytical(object_id="MEMBER-01", object_type="member", revision="AR-01"):
    return AnalyticalObjectRef(
        object_id=object_id, object_type=object_type,
        analytical_model_id="ANALYTICAL-01", model_revision_id=revision,
    )


def mapping(**overrides):
    values = dict(
        id="MAP-01", project_id="PROJECT-01",
        physical_representations=(physical(),),
        analytical_objects=(analytical(),),
        mapping_method="geometric_matching", mapping_status="proposed",
        confidence=0.82, evidence_refs=("GEOMETRY-FP-01",),
        valid_from_revision_id="R01",
    )
    values.update(overrides)
    return RepresentationMapping(**values)


def test_one_physical_column_can_map_to_multiple_analytical_segments():
    record = mapping(analytical_objects=(analytical("SEGMENT-LOW"), analytical("SEGMENT-UP")))
    assert record.cardinality == "one_to_many"


def test_multiple_physical_objects_can_map_to_one_analytical_member():
    record = mapping(physical_representations=(
        physical("REP-P1", "IFC-P1"), physical("REP-P2", "IFC-P2"),
    ))
    assert record.cardinality == "many_to_one"


def test_many_to_many_is_explicitly_representable():
    record = mapping(
        physical_representations=(physical("REP-P1", "IFC-P1"), physical("REP-P2", "IFC-P2")),
        analytical_objects=(analytical("MEMBER-01"), analytical("MEMBER-02")),
    )
    assert record.cardinality == "many_to_many"


def test_geometric_match_cannot_be_confirmed_without_review():
    with pytest.raises(ValidationError, match="require a reviewer"):
        mapping(mapping_status="confirmed")


def test_human_review_can_confirm_mapping():
    record = mapping(mapping_status="confirmed", reviewed_by="engineer-01")
    assert record.mapping_status == "confirmed"


def test_one_mapping_group_cannot_mix_source_snapshots():
    with pytest.raises(ValidationError, match="exactly one source snapshot"):
        mapping(physical_representations=(
            physical("REP-1", "IFC-1", "SNAP-01"),
            physical("REP-2", "IFC-2", "SNAP-02"),
        ))


def test_mapping_rejects_duplicate_endpoint_identities():
    with pytest.raises(ValidationError, match="must be unique"):
        mapping(analytical_objects=(analytical(), analytical()))


def test_change_retires_affected_mapping_and_preserves_history():
    original = mapping()
    (updated,) = invalidate_mappings(
        (original,), changed_representation_ids=frozenset({"REP-P1"}),
        new_revision_id="R02",
    )
    assert updated.mapping_status == "retired"
    assert updated.valid_to_revision_id == "R02"
    assert original.mapping_status == "proposed"
    assert original.valid_to_revision_id is None


def test_analytical_change_also_invalidates_mapping():
    (updated,) = invalidate_mappings(
        (mapping(),), changed_analytical_object_ids=frozenset({"MEMBER-01"}),
        new_revision_id="R02",
    )
    assert updated.mapping_status == "retired"


def test_unaffected_mapping_is_preserved():
    original = mapping()
    (updated,) = invalidate_mappings(
        (original,), changed_representation_ids=frozenset({"REP-OTHER"}),
        new_revision_id="R02",
    )
    assert updated == original


def test_cannot_invalidate_mapping_in_its_creation_revision():
    with pytest.raises(ValueError, match="same revision"):
        invalidate_mappings(
            (mapping(),), changed_representation_ids=frozenset({"REP-P1"}),
            new_revision_id="R01",
        )
