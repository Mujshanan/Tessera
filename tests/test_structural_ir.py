import pytest
from pydantic import ValidationError

from tessera_core.structural_ir import (
    StructuralLoadCase2D,
    StructuralMaterial,
    StructuralMember2D,
    StructuralModel2D,
    StructuralNode2D,
    StructuralNodalLoad2D,
    StructuralSection2D,
    StructuralSupport2D,
)


def make_model(**overrides):
    data = {
        "model_id": "MODEL-TSIAB-01",
        "project_id": "PROJECT-TSIAB-01",
        "revision_id": "REV-001",
        "nodes": (
            StructuralNode2D(id="N1", x_m=0.0, y_m=0.0),
            StructuralNode2D(id="N2", x_m=4.0, y_m=0.0),
            StructuralNode2D(id="N3", x_m=2.0, y_m=3.0),
        ),
        "materials": (
            StructuralMaterial(
                id="STEEL-S355",
                elastic_modulus_pa=200e9,
                density_kg_m3=7850.0,
            ),
        ),
        "sections": (StructuralSection2D(id="SHS-100", area_m2=0.001),),
        "members": (
            StructuralMember2D(
                id="M1", node_i="N1", node_j="N2",
                material_id="STEEL-S355", section_id="SHS-100",
            ),
            StructuralMember2D(
                id="M2", node_i="N1", node_j="N3",
                material_id="STEEL-S355", section_id="SHS-100",
            ),
            StructuralMember2D(
                id="M3", node_i="N2", node_j="N3",
                material_id="STEEL-S355", section_id="SHS-100",
            ),
        ),
        "supports": (
            StructuralSupport2D(node_id="N1", fix_x=True, fix_y=True),
            StructuralSupport2D(node_id="N2", fix_x=False, fix_y=True),
        ),
        "load_cases": (
            StructuralLoadCase2D(
                id="LC-01",
                name="Apex vertical load",
                nodal_loads=(
                    StructuralNodalLoad2D(node_id="N3", fx_n=0.0, fy_n=-100_000.0),
                ),
            ),
        ),
    }
    data.update(overrides)
    return StructuralModel2D(**data)


def test_three_member_truss_model_is_valid_and_uses_explicit_si_units():
    model = make_model()
    assert model.schema_version == "TESSERA-STRUCTURAL-IR-0.1"
    assert model.units == "SI"
    assert model.model_type == "PLANAR_TRUSS"
    assert len(model.nodes) == 3
    assert len(model.members) == 3
    assert model.load_cases[0].nodal_loads[0].fy_n == -100_000.0


def test_model_serializes_to_json_compatible_dictionary():
    model = make_model()
    payload = model.to_json_dict()
    assert payload["schema"] == "TESSERA-STRUCTURAL-IR-0.1"
    assert payload["revision_id"] == "REV-001"
    assert payload["nodes"][2] == {"id": "N3", "x_m": 2.0, "y_m": 3.0}
    assert payload["materials"][0]["elastic_modulus_pa"] == 200e9


def test_model_and_nested_records_are_immutable():
    model = make_model()
    with pytest.raises(ValidationError):
        model.revision_id = "REV-002"
    with pytest.raises(ValidationError):
        model.nodes[0].x_m = 10.0


def test_non_finite_and_boolean_geometry_are_rejected():
    with pytest.raises(ValidationError):
        StructuralNode2D(id="N1", x_m=float("nan"), y_m=0.0)
    with pytest.raises(ValidationError):
        StructuralNode2D(id="N1", x_m=True, y_m=0.0)


def test_non_positive_material_and_section_properties_are_rejected():
    with pytest.raises(ValidationError):
        StructuralMaterial(
            id="BAD", elastic_modulus_pa=0.0, density_kg_m3=7850.0
        )
    with pytest.raises(ValidationError):
        StructuralSection2D(id="BAD", area_m2=0.0)


def test_member_references_must_resolve():
    members = (
        StructuralMember2D(
            id="M1", node_i="N1", node_j="N99",
            material_id="STEEL-S355", section_id="SHS-100",
        ),
    )
    with pytest.raises(ValidationError, match="unknown node"):
        make_model(members=members)


def test_member_cannot_connect_a_node_to_itself():
    members = (
        StructuralMember2D(
            id="M1", node_i="N1", node_j="N1",
            material_id="STEEL-S355", section_id="SHS-100",
        ),
    )
    with pytest.raises(ValidationError, match="cannot connect a node to itself"):
        make_model(members=members)


def test_member_cannot_have_zero_geometric_length():
    nodes = (
        StructuralNode2D(id="N1", x_m=0.0, y_m=0.0),
        StructuralNode2D(id="N2", x_m=0.0, y_m=0.0),
        StructuralNode2D(id="N3", x_m=2.0, y_m=3.0),
    )
    with pytest.raises(ValidationError, match="zero geometric length"):
        make_model(nodes=nodes)


def test_supports_and_loads_must_reference_known_nodes():
    with pytest.raises(ValidationError, match="support references an unknown node"):
        make_model(supports=(
            StructuralSupport2D(node_id="N99", fix_x=True, fix_y=True),
        ))
    bad_case = StructuralLoadCase2D(
        id="LC-BAD",
        name="Bad node",
        nodal_loads=(StructuralNodalLoad2D(node_id="N99", fy_n=-1.0),),
    )
    with pytest.raises(ValidationError, match="references an unknown node"):
        make_model(load_cases=(bad_case,))


def test_duplicate_identifiers_and_duplicate_nodal_loads_are_rejected():
    duplicate_nodes = (
        StructuralNode2D(id="N1", x_m=0.0, y_m=0.0),
        StructuralNode2D(id="N1", x_m=4.0, y_m=0.0),
    )
    with pytest.raises(ValidationError, match="node identifiers must be unique"):
        make_model(nodes=duplicate_nodes)

    with pytest.raises(ValidationError, match="at most one nodal load"):
        duplicate_loads = StructuralLoadCase2D(
            id="LC-01",
            name="Duplicate",
            nodal_loads=(
                StructuralNodalLoad2D(node_id="N3", fy_n=-1.0),
                StructuralNodalLoad2D(node_id="N3", fy_n=-2.0),
            ),
        )
        make_model(load_cases=(duplicate_loads,))


def test_support_record_must_constrain_at_least_one_degree_of_freedom():
    with pytest.raises(ValidationError, match="at least one translational DOF"):
        StructuralSupport2D(node_id="N1", fix_x=False, fix_y=False)


def test_model_requires_explicit_supports_and_load_cases():
    with pytest.raises(ValidationError, match="requires explicit support"):
        make_model(supports=())
    with pytest.raises(ValidationError, match="requires at least one load case"):
        make_model(load_cases=())
