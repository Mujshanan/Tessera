from pathlib import Path
import sys
from types import ModuleType

import pytest

from tessera_adapters.ifc_import import IfcImportError, import_ifc_file


FIXTURE = Path(__file__).parent / "fixtures" / "ifc" / "building_structural.ifc"


def _import_kwargs(path):
    return dict(
        path=path,
        project_id="BUILDING-001",
        model_id="STRUCTURAL-PHYSICAL-01",
        base_revision_id="R014",
        imported_by="test-suite",
        source_application="Bonsai",
    )


def test_minimal_ifc_fixture_imports_c01_into_staging_without_canonical_commit():
    pytest.importorskip("ifcopenshell")
    batch = import_ifc_file(**_import_kwargs(FIXTURE))

    assert batch.snapshot.application == "IFC"
    assert batch.snapshot.source_schema == "IFC4"
    assert len(batch.snapshot.source_file_sha256) == 64
    assert len(batch.objects) == 1
    assert batch.summary.candidate_count == 1
    assert batch.summary.extracted_count == 1
    assert batch.summary.excluded_count == 0
    assert batch.summary.inventory_complete is True
    assert batch.inventory_accepted is True

    imported = batch.objects[0]
    assert imported.object_type == "IfcColumn"
    assert imported.is_ifc_column is True
    assert imported.step_entity_id == "#1"
    assert imported.name == "C01"
    assert imported.representation.native_object_id == "2XQ$n5SLP5MBLyL44paFxT"
    assert imported.representation.source_snapshot_id == batch.snapshot.id
    assert imported.representation.observed_against_revision_id == "R014"
    assert imported.property_extraction_status in {
        "SUCCEEDED_WITH_PROPERTIES", "SUCCEEDED_EMPTY"
    }
    assert not hasattr(imported, "engineering_object_id")
    assert batch.snapshot.base_revision_id == "R014"


def test_import_rejects_non_ifc_and_missing_files(tmp_path):
    with pytest.raises(IfcImportError, match="IFC_STEP_FILE_REQUIRED"):
        import_ifc_file(**_import_kwargs(tmp_path / "model.txt"))
    with pytest.raises(IfcImportError, match="IFC_SOURCE_NOT_FOUND"):
        import_ifc_file(**_import_kwargs(tmp_path / "missing.ifc"))


class _FakeElement:
    def __init__(self, global_id, name="C01", entity_type="IfcColumn", step_id=1):
        self.GlobalId = global_id
        self.Name = name
        self.Description = None
        self.Tag = None
        self.PredefinedType = None
        self._entity_type = entity_type
        self._step_id = step_id

    def is_a(self, type_name=None):
        if type_name is None:
            return self._entity_type
        if type_name == "IfcColumn":
            return self._entity_type in {"IfcColumn", "IfcColumnStandardCase"}
        return False

    def id(self):
        return self._step_id


def _install_fake_ifcopenshell(monkeypatch, elements, *, psets=None, pset_error=False,
                               container_error=False, enumeration_error=False, on_open=None):
    package = ModuleType("ifcopenshell")
    package.__path__ = []
    util_package = ModuleType("ifcopenshell.util")
    util_package.__path__ = []
    element_module = ModuleType("ifcopenshell.util.element")
    def get_container(element):
        if container_error:
            raise RuntimeError("synthetic containment extraction failure")
        return getattr(element, "_container", None)

    element_module.get_container = get_container
    unit_module = ModuleType("ifcopenshell.util.unit")
    unit_module.calculate_unit_scale = lambda model: 0.001
    unit_module.get_project_unit = lambda model, unit_type: type("Unit", (), {"Name": "METRE", "Prefix": "MILLI"})()
    placement_module = ModuleType("ifcopenshell.util.placement")
    placement_module.get_local_placement = lambda placement: placement

    def get_psets(element, should_inherit=True):
        if pset_error:
            raise RuntimeError("synthetic property extraction failure")
        return psets if psets is not None else {}

    element_module.get_psets = get_psets

    class FakeModel:
        schema = "IFC4"

        def by_type(self, name):
            assert name == "IfcElement"
            if enumeration_error:
                raise RuntimeError("synthetic enumeration failure")
            return elements

    def fake_open(path):
        staged_bytes = Path(path).read_bytes()
        if on_open:
            on_open(staged_bytes)
        return FakeModel()

    package.open = fake_open
    package.util = util_package
    util_package.element = element_module
    util_package.unit = unit_module
    util_package.placement = placement_module
    monkeypatch.setitem(sys.modules, "ifcopenshell", package)
    monkeypatch.setitem(sys.modules, "ifcopenshell.util", util_package)
    monkeypatch.setitem(sys.modules, "ifcopenshell.util.element", element_module)
    monkeypatch.setitem(sys.modules, "ifcopenshell.util.unit", unit_module)
    monkeypatch.setitem(sys.modules, "ifcopenshell.util.placement", placement_module)


def test_missing_global_id_is_blocking_and_accounted_for(tmp_path, monkeypatch):
    source = tmp_path / "model.ifc"
    source.write_bytes(b"IFC SOURCE")
    _install_fake_ifcopenshell(
        monkeypatch, [_FakeElement(None, step_id=17), _FakeElement("GUID-2", step_id=18)]
    )

    batch = import_ifc_file(**_import_kwargs(source))

    assert batch.summary.candidate_count == 2
    assert batch.summary.extracted_count == 1
    assert batch.summary.excluded_count == 1
    assert batch.summary.inventory_complete is True
    assert batch.summary.blocking_exception_count == 1
    assert batch.inventory_accepted is False
    issue = batch.exceptions[0]
    assert issue.code == "MISSING_GLOBAL_ID"
    assert issue.source_entity_id == "#17"
    assert issue.severity == "BLOCKING"


def test_duplicate_global_ids_exclude_all_ambiguous_occurrences(tmp_path, monkeypatch):
    source = tmp_path / "model.ifc"
    source.write_bytes(b"IFC SOURCE")
    _install_fake_ifcopenshell(
        monkeypatch,
        [_FakeElement("DUP", step_id=1), _FakeElement("DUP", name="C02", step_id=2)],
    )

    batch = import_ifc_file(**_import_kwargs(source))

    assert batch.summary.candidate_count == 2
    assert batch.summary.extracted_count == 0
    assert batch.summary.excluded_count == 2
    assert batch.summary.blocking_exception_count == 2
    assert {issue.code for issue in batch.exceptions} == {"DUPLICATE_GLOBAL_ID"}
    assert batch.objects == ()


def test_empty_properties_and_property_extraction_failure_are_distinct(
    tmp_path, monkeypatch
):
    source = tmp_path / "model.ifc"
    source.write_bytes(b"IFC SOURCE")
    _install_fake_ifcopenshell(monkeypatch, [_FakeElement("GUID-EMPTY")], psets={})
    empty_batch = import_ifc_file(**_import_kwargs(source))
    assert empty_batch.objects[0].property_extraction_status == "SUCCEEDED_EMPTY"
    assert empty_batch.exceptions == ()

    _install_fake_ifcopenshell(
        monkeypatch, [_FakeElement("GUID-FAILED")], pset_error=True
    )
    failed_batch = import_ifc_file(**_import_kwargs(source))
    assert failed_batch.objects[0].property_extraction_status == "FAILED"
    assert failed_batch.objects[0].property_sets == {}
    assert failed_batch.exceptions[0].code == "PROPERTY_SET_EXTRACTION_FAILED"
    assert failed_batch.exceptions[0].severity == "BLOCKING"
    assert failed_batch.summary.blocking_exception_count == 1
    assert failed_batch.inventory_accepted is False


def test_parser_consumes_the_exact_bytes_used_for_snapshot_hash(
    tmp_path, monkeypatch
):
    source = tmp_path / "model.ifc"
    original = b"ORIGINAL IFC BYTES"
    source.write_bytes(original)
    observed = []

    def mutate_original_after_staging(staged_bytes):
        observed.append(staged_bytes)
        source.write_bytes(b"REPLACED SOURCE")

    _install_fake_ifcopenshell(
        monkeypatch,
        [_FakeElement("GUID-1")],
        on_open=mutate_original_after_staging,
    )

    batch = import_ifc_file(**_import_kwargs(source))

    from hashlib import sha256
    assert observed == [original]
    assert batch.snapshot.source_file_sha256 == sha256(original).hexdigest()
    assert source.read_bytes() == b"REPLACED SOURCE"


def test_spatial_container_failure_is_warning_and_does_not_abort_staging(
    tmp_path, monkeypatch
):
    source = tmp_path / "model.ifc"
    source.write_bytes(b"IFC SOURCE")
    _install_fake_ifcopenshell(
        monkeypatch, [_FakeElement("GUID-1")], container_error=True
    )

    batch = import_ifc_file(**_import_kwargs(source))

    assert len(batch.objects) == 1
    assert batch.objects[0].spatial_container_global_id is None
    assert batch.summary.extracted_count == 1
    assert batch.summary.warning_count == 1
    assert batch.summary.blocking_exception_count == 0
    assert batch.inventory_accepted is True
    assert batch.exceptions[0].code == "SPATIAL_CONTAINER_EXTRACTION_FAILED"
    assert batch.exceptions[0].severity == "WARNING"


def test_ifc_element_enumeration_failure_is_a_stable_import_error(
    tmp_path, monkeypatch
):
    source = tmp_path / "model.ifc"
    source.write_bytes(b"IFC SOURCE")
    _install_fake_ifcopenshell(monkeypatch, [], enumeration_error=True)

    with pytest.raises(IfcImportError, match="IFC_ELEMENT_ENUMERATION_FAILED"):
        import_ifc_file(**_import_kwargs(source))


def test_global_id_accessor_failure_is_blocking_and_accounted_for(tmp_path, monkeypatch):
    source = tmp_path / "model.ifc"
    source.write_bytes(b"IFC SOURCE")

    class BrokenGlobalIdElement(_FakeElement):
        @property
        def GlobalId(self):
            raise RuntimeError("synthetic GlobalId accessor failure")

        @GlobalId.setter
        def GlobalId(self, value):
            pass

    _install_fake_ifcopenshell(
        monkeypatch, [BrokenGlobalIdElement(None, step_id=31)]
    )
    batch = import_ifc_file(**_import_kwargs(source))

    assert batch.summary.candidate_count == 1
    assert batch.summary.extracted_count == 0
    assert batch.summary.excluded_count == 1
    assert batch.inventory_accepted is False
    assert batch.exceptions[0].code == "GLOBAL_ID_EXTRACTION_FAILED"
    assert batch.exceptions[0].severity == "BLOCKING"


def test_entity_type_accessor_failure_is_blocking_and_accounted_for(tmp_path, monkeypatch):
    source = tmp_path / "model.ifc"
    source.write_bytes(b"IFC SOURCE")

    class BrokenTypeElement(_FakeElement):
        def is_a(self):
            raise RuntimeError("synthetic IFC type accessor failure")

    _install_fake_ifcopenshell(
        monkeypatch, [BrokenTypeElement("GUID-TYPE-FAIL", step_id=32)]
    )
    batch = import_ifc_file(**_import_kwargs(source))

    assert batch.summary.candidate_count == 1
    assert batch.summary.extracted_count == 0
    assert batch.summary.excluded_count == 1
    assert batch.inventory_accepted is False
    assert batch.exceptions[0].code == "ENTITY_TYPE_EXTRACTION_FAILED"
    assert batch.exceptions[0].severity == "BLOCKING"

def test_optional_metadata_accessor_failure_is_warning_and_preserves_object(
    tmp_path, monkeypatch
):
    source = tmp_path / "model.ifc"
    source.write_bytes(b"IFC SOURCE")

    class BrokenNameElement(_FakeElement):
        @property
        def Name(self):
            raise RuntimeError("synthetic Name accessor failure")

        @Name.setter
        def Name(self, value):
            pass

    _install_fake_ifcopenshell(
        monkeypatch, [BrokenNameElement("GUID-METADATA", step_id=41)]
    )

    batch = import_ifc_file(**_import_kwargs(source))

    assert len(batch.objects) == 1
    assert batch.objects[0].representation.native_object_id == "GUID-METADATA"
    assert batch.objects[0].name is None
    assert batch.summary.extracted_count == 1
    assert batch.summary.excluded_count == 0
    assert batch.summary.warning_count == 1
    assert batch.summary.blocking_exception_count == 0
    assert batch.inventory_accepted is True
    issue = batch.exceptions[0]
    assert issue.code == "OPTIONAL_METADATA_EXTRACTION_FAILED"
    assert issue.severity == "WARNING"
    assert "Name" in issue.message

def test_placement_and_geometry_are_normalized_to_si_and_fingerprinted(tmp_path, monkeypatch):
    source = tmp_path / "placed.ifc"
    source.write_bytes(b"IFC WITH PLACEMENT AND GEOMETRY")
    element = _FakeElement("GUID-GEOMETRY", step_id=51)
    element.ObjectPlacement = object()
    element.Representation = type("ProductRepresentation", (), {
        "Representations": [
            type("ShapeRepresentation", (), {"RepresentationIdentifier": "Body"})(),
            type("ShapeRepresentation", (), {"RepresentationIdentifier": "Axis"})(),
        ]
    })()
    _install_fake_ifcopenshell(monkeypatch, [element])

    import ifcopenshell
    placement_module = sys.modules["ifcopenshell.util.placement"]
    placement_module.get_local_placement = lambda placement: [
        [1.0, 0.0, 0.0, 1000.0],
        [0.0, 1.0, 0.0, 2000.0],
        [0.0, 0.0, 1.0, 3000.0],
        [0.0, 0.0, 0.0, 1.0],
    ]

    class Settings:
        USE_WORLD_COORDS = "use-world-coords"
        CONVERT_BACK_UNITS = "convert-back-units"
        def set(self, key, value):
            if key == self.USE_WORLD_COORDS:
                assert value is True
            elif key == self.CONVERT_BACK_UNITS:
                assert value is False
            else:
                raise AssertionError(key)

    class Geometry:
        # World-coordinate SI output: deliberately offset and not in source mm.
        verts = [10.0, 20.0, 30.0, 11.0, 20.0, 30.0, 10.0, 21.0, 30.0]
        faces = [0, 1, 2]

    geom_module = ModuleType("ifcopenshell.geom")
    geom_module.settings = Settings
    geom_module.create_shape = lambda settings, entity: type(
        "Shape", (), {"geometry": Geometry()}
    )()
    ifcopenshell.geom = geom_module
    monkeypatch.setitem(sys.modules, "ifcopenshell.geom", geom_module)

    batch = import_ifc_file(**_import_kwargs(source))
    imported = batch.objects[0]

    assert batch.unit_extraction_status == "EXTRACTED"
    assert batch.source_length_unit_name == "MILLIMETRE"
    assert batch.length_unit_to_metre == 0.001
    assert imported.placement_status == "EXTRACTED"
    assert imported.placement_matrix_m[0][3] == 1.0
    assert imported.placement_matrix_m[1][3] == 2.0
    assert imported.placement_matrix_m[2][3] == 3.0
    assert imported.geometry_status == "EXTRACTED"
    assert len(imported.geometry_fingerprint) == 64
    assert imported.geometry_bounds_status == "EXTRACTED"
    assert imported.geometry_bounds_m.min_x_m == 10.0
    assert imported.geometry_bounds_m.max_x_m == 11.0
    assert imported.geometry_bounds_m.max_y_m == 21.0
    assert imported.geometry_bounds_m.dx_m == 1.0
    assert imported.geometry_bounds_m.dy_m == 1.0
    assert imported.geometry_bounds_m.dz_m == 0.0
    assert imported.representation_identifiers == ("Body", "Axis")
    assert imported.representation_provenance_status == "EXTRACTED"
    assert imported.mesh_vertex_count == 3
    assert imported.mesh_triangle_count == 1
    assert imported.mesh_degenerate_triangle_count == 0
    assert imported.mesh_validation_status == "VALID"
    assert batch.summary.warning_count == 0


def test_geometry_failure_is_warning_and_does_not_discard_staging_object(tmp_path, monkeypatch):
    source = tmp_path / "broken-geometry.ifc"
    source.write_bytes(b"IFC WITH BROKEN GEOMETRY")
    element = _FakeElement("GUID-BROKEN-GEOMETRY", step_id=52)
    element.Representation = object()
    _install_fake_ifcopenshell(monkeypatch, [element])
    import ifcopenshell
    geom_module = ModuleType("ifcopenshell.geom")
    geom_module.settings = lambda: type("Settings", (), {
        "USE_WORLD_COORDS": "world",
        "set": lambda self, key, value: None,
    })()
    geom_module.create_shape = lambda settings, entity: (_ for _ in ()).throw(
        RuntimeError("synthetic tessellation failure")
    )
    ifcopenshell.geom = geom_module
    monkeypatch.setitem(sys.modules, "ifcopenshell.geom", geom_module)

    batch = import_ifc_file(**_import_kwargs(source))

    assert len(batch.objects) == 1
    assert batch.objects[0].geometry_status == "FAILED"
    assert batch.objects[0].geometry_fingerprint is None
    assert batch.exceptions[-1].code == "GEOMETRY_EXTRACTION_FAILED"
    assert batch.exceptions[-1].severity == "WARNING"
    assert batch.inventory_accepted is True


def test_missing_project_units_withhold_geometry_fingerprint(tmp_path, monkeypatch):
    source = tmp_path / "unknown-units.ifc"
    source.write_bytes(b"IFC WITH UNKNOWN UNITS")
    element = _FakeElement("GUID-UNKNOWN-UNITS", step_id=53)
    element.Representation = object()
    _install_fake_ifcopenshell(monkeypatch, [element])
    unit_module = sys.modules["ifcopenshell.util.unit"]
    unit_module.calculate_unit_scale = lambda model: (_ for _ in ()).throw(
        RuntimeError("synthetic unit failure")
    )

    batch = import_ifc_file(**_import_kwargs(source))

    assert batch.unit_extraction_status == "FAILED"
    assert batch.length_unit_to_metre is None
    assert batch.objects[0].geometry_status == "WITHHELD_UNKNOWN_UNITS"
    assert batch.objects[0].geometry_bounds_status == "WITHHELD_UNKNOWN_UNITS"
    assert batch.objects[0].mesh_validation_status == "WITHHELD_UNKNOWN_UNITS"
    assert batch.objects[0].geometry_bounds_m is None
    assert batch.objects[0].mesh_vertex_count is None
    assert batch.objects[0].placement_status == "WITHHELD_UNKNOWN_UNITS"
    assert batch.objects[0].geometry_fingerprint is None
    assert any(issue.code == "LENGTH_UNIT_EXTRACTION_FAILED" for issue in batch.exceptions)



def test_empty_triangle_mesh_is_failed_not_fingerprinted(tmp_path, monkeypatch):
    source = tmp_path / "empty-mesh.ifc"
    source.write_bytes(b"IFC WITH EMPTY TRIANGLE MESH")
    element = _FakeElement("GUID-EMPTY-MESH", step_id=54)
    element.Representation = object()
    _install_fake_ifcopenshell(monkeypatch, [element])

    import ifcopenshell

    class Settings:
        USE_WORLD_COORDS = "world"
        CONVERT_BACK_UNITS = "convert-back-units"
        def set(self, key, value):
            pass

    class Geometry:
        verts = [0.0, 0.0, 0.0]
        faces = []

    geom_module = ModuleType("ifcopenshell.geom")
    geom_module.settings = Settings
    geom_module.create_shape = lambda settings, entity: type(
        "Shape", (), {"geometry": Geometry()}
    )()
    ifcopenshell.geom = geom_module
    monkeypatch.setitem(sys.modules, "ifcopenshell.geom", geom_module)

    batch = import_ifc_file(**_import_kwargs(source))

    assert len(batch.objects) == 1
    assert batch.objects[0].geometry_status == "FAILED"
    assert batch.objects[0].geometry_fingerprint is None
    assert batch.exceptions[-1].code == "GEOMETRY_EXTRACTION_FAILED"
    assert batch.inventory_accepted is True



def test_degenerate_mesh_is_counted_without_silent_repair(tmp_path, monkeypatch):
    source = tmp_path / "degenerate.ifc"
    source.write_bytes(b"IFC WITH DEGENERATE TRIANGLE")
    element = _FakeElement("GUID-DEGENERATE", step_id=61)
    element.Representation = type("ProductRepresentation", (), {
        "Representations": [
            type("ShapeRepresentation", (), {"RepresentationIdentifier": "Body"})()
        ]
    })()
    _install_fake_ifcopenshell(monkeypatch, [element])
    import ifcopenshell

    class Settings:
        USE_WORLD_COORDS = "world"
        CONVERT_BACK_UNITS = "convert-back-units"
        def set(self, key, value):
            pass

    class Geometry:
        verts = [0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 2.0, 0.0, 0.0]
        faces = [0, 1, 2]

    geom_module = ModuleType("ifcopenshell.geom")
    geom_module.settings = Settings
    geom_module.create_shape = lambda settings, entity: type("Shape", (), {"geometry": Geometry()})()
    ifcopenshell.geom = geom_module
    monkeypatch.setitem(sys.modules, "ifcopenshell.geom", geom_module)

    batch = import_ifc_file(**_import_kwargs(source))
    imported = batch.objects[0]

    assert imported.geometry_bounds_m.dx_m == 2.0
    assert imported.mesh_vertex_count == 3
    assert imported.mesh_triangle_count == 1
    assert imported.mesh_degenerate_triangle_count == 1
    assert imported.mesh_validation_status == "VALID_WITH_DEGENERATE_TRIANGLES"
    assert imported.representation_identifiers == ("Body",)


@pytest.mark.parametrize("vertices,faces", [
    ([0.0, 0.0, 0.0, float("nan"), 0.0, 0.0, 0.0, 1.0, 0.0], [0, 1, 2]),
    ([0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0, 0.0], [0, 1, 9]),
    ([0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0, 0.0], [0, 1.1, 2]),
])
def test_invalid_mesh_metadata_fails_without_discarding_object(
    tmp_path, monkeypatch, vertices, faces
):
    source = tmp_path / "invalid-mesh.ifc"
    source.write_bytes(b"IFC WITH INVALID MESH")
    element = _FakeElement("GUID-INVALID-MESH", step_id=62)
    element.Representation = object()
    _install_fake_ifcopenshell(monkeypatch, [element])
    import ifcopenshell

    class Settings:
        USE_WORLD_COORDS = "world"
        CONVERT_BACK_UNITS = "convert-back-units"
        def set(self, key, value):
            pass

    class Geometry:
        pass
    Geometry.verts = vertices
    Geometry.faces = faces

    geom_module = ModuleType("ifcopenshell.geom")
    geom_module.settings = Settings
    geom_module.create_shape = lambda settings, entity: type("Shape", (), {"geometry": Geometry()})()
    ifcopenshell.geom = geom_module
    monkeypatch.setitem(sys.modules, "ifcopenshell.geom", geom_module)

    batch = import_ifc_file(**_import_kwargs(source))
    imported = batch.objects[0]

    assert len(batch.objects) == 1
    assert imported.geometry_status == "FAILED"
    assert imported.geometry_bounds_m is None
    assert imported.mesh_validation_status == "FAILED"
    assert imported.geometry_fingerprint is None
    assert any(issue.code == "GEOMETRY_EXTRACTION_FAILED" for issue in batch.exceptions)
