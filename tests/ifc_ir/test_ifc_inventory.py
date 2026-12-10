import pytest

from tessera_ifc.reader import inventory_model, _support_condition, _support_axes_are_global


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
    assert "GEOMETRY_NOT_FULLY_NORMALIZED" in result["issues"]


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
        "has_eccentricity": False,
        "applied_condition": None,
        "has_additional_conditions": False,
        "has_condition_coordinate_system": False,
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

def test_inventory_preserves_load_group_coefficient_as_numeric_value():
    group = FakeEntity("load-group", "IfcStructuralLoadGroup", Coefficient=1.25)
    result = inventory_model(FakeModel({"IfcStructuralLoadGroup": [group]}), b"source")
    assert result["structural_entities"][0]["coefficient"] == pytest.approx(1.25)


def test_inventory_unwraps_ifc_ratio_measure_coefficient():
    class RatioMeasure:
        wrappedValue = 1.75

        def is_a(self):
            return "IfcRatioMeasure"

    group = FakeEntity("load-group", "IfcStructuralLoadGroup", Coefficient=RatioMeasure())
    result = inventory_model(FakeModel({"IfcStructuralLoadGroup": [group]}), b"source")
    assert result["structural_entities"][0]["coefficient"] == pytest.approx(1.75)


def test_real_ifcopenshell_parser_extracts_grouped_truss_axes(tmp_path):
    ifcopenshell = pytest.importorskip("ifcopenshell")
    source = tmp_path / "structural-truss.ifc"
    model = ifcopenshell.file(schema="IFC4")

    origin = model.createIfcCartesianPoint((0.0, 0.0, 0.0))
    world = model.createIfcAxis2Placement3D(origin, None, None)
    context = model.createIfcGeometricRepresentationContext(
        "Model", "Model", 3, 1e-5, world, None
    )
    metre = model.createIfcSIUnit(UnitType="LENGTHUNIT", Name="METRE")
    newton = model.createIfcSIUnit(UnitType="FORCEUNIT", Name="NEWTON")
    torque_unit = model.createIfcDerivedUnit(
        [
            model.createIfcDerivedUnitElement(newton, 1),
            model.createIfcDerivedUnitElement(metre, 1),
        ],
        "TORQUEUNIT",
        None,
    )
    units = model.createIfcUnitAssignment([metre, newton, torque_unit])
    model.create_entity(
        "IfcProject",
        GlobalId=ifcopenshell.guid.new(),
        Name="Truss test project",
        RepresentationContexts=[context],
        UnitsInContext=units,
    )

    analysis = model.create_entity(
        "IfcStructuralAnalysisModel",
        GlobalId=ifcopenshell.guid.new(),
        Name="Three-member truss analysis",
        PredefinedType="LOADING_3D",
    )
    coordinates = [(0.0, 0.0, 0.0), (3.0, 0.0, 0.0), (1.5, 2.0, 0.0)]
    connections = []
    for index, xyz in enumerate(coordinates):
        point = model.createIfcCartesianPoint(xyz)
        placement = model.createIfcAxis2Placement3D(point, None, None)
        local = model.createIfcLocalPlacement(None, placement)
        connections.append(model.create_entity(
            "IfcStructuralPointConnection",
            GlobalId=ifcopenshell.guid.new(),
            Name=f"Node {index + 1}",
            ObjectPlacement=local,
        ))
    # Explicit Boolean boundary conditions: TRUE=fixed, FALSE=free in IFC4.
    support_dofs = [
        (True, True, True, False, False, False),
        (False, True, True, False, False, False),
        (False, False, True, False, False, False),
    ]
    boundary_conditions = []
    for index, dofs in enumerate(support_dofs):
        typed_dofs = [model.create_entity("IfcBoolean", value) for value in dofs]
        condition = model.create_entity(
            "IfcBoundaryNodeCondition",
            Name=f"Support condition {index + 1}",
            TranslationalStiffnessX=typed_dofs[0],
            TranslationalStiffnessY=typed_dofs[1],
            TranslationalStiffnessZ=typed_dofs[2],
            RotationalStiffnessX=typed_dofs[3],
            RotationalStiffnessY=typed_dofs[4],
            RotationalStiffnessZ=typed_dofs[5],
        )
        connections[index].AppliedCondition = condition
        boundary_conditions.append(condition)

    pairs = [(0, 1), (1, 2), (2, 0)]
    members = []
    for index, (i, j) in enumerate(pairs):
        points = [
            model.createIfcCartesianPoint(coordinates[i]),
            model.createIfcCartesianPoint(coordinates[j]),
        ]
        curve = model.createIfcPolyline(points)
        shape = model.createIfcShapeRepresentation(
            context, "Axis", "Curve3D", [curve]
        )
        product_shape = model.createIfcProductDefinitionShape(
            None, None, [shape]
        )
        member = model.create_entity(
            "IfcStructuralCurveMember",
            GlobalId=ifcopenshell.guid.new(),
            Name=f"Truss member {index + 1}",
            PredefinedType="PIN_JOINED_MEMBER",
            Axis=model.createIfcDirection((0.0, 0.0, 1.0)),
            Representation=product_shape,
        )
        members.append(member)
        for node_index in (i, j):
            model.create_entity(
                "IfcRelConnectsStructuralMember",
                GlobalId=ifcopenshell.guid.new(),
                RelatingStructuralMember=member,
                RelatedStructuralConnection=connections[node_index],
            )

    # One explicit point force, assigned to a named live-load group.
    applied_load = model.create_entity(
        "IfcStructuralLoadSingleForce",
        Name="10 kN downward point load",
        ForceX=0.0, ForceY=-10000.0, ForceZ=0.0,
        MomentX=0.0, MomentY=0.0, MomentZ=0.0,
    )
    action = model.create_entity(
        "IfcStructuralPointAction",
        GlobalId=ifcopenshell.guid.new(),
        Name="Joint C point action",
        AppliedLoad=applied_load,
        GlobalOrLocal="GLOBAL_COORDS",
        DestabilizingLoad=False,
    )
    activity_relation = model.create_entity(
        "IfcRelConnectsStructuralActivity",
        GlobalId=ifcopenshell.guid.new(),
        RelatingElement=connections[2],
        RelatedStructuralActivity=action,
    )
    load_group = model.create_entity(
        "IfcStructuralLoadCase",
        GlobalId=ifcopenshell.guid.new(),
        Name="Live load",
        PredefinedType="LOAD_CASE",
        ActionType="VARIABLE_Q",
        ActionSource="LIVE_LOAD_Q",
        Coefficient=1.0,
    )
    load_group_assignment = model.create_entity(
        "IfcRelAssignsToGroup",
        GlobalId=ifcopenshell.guid.new(),
        RelatedObjects=[action],
        RelatingGroup=load_group,
    )

    assignment = model.create_entity(
        "IfcRelAssignsToGroup",
        GlobalId=ifcopenshell.guid.new(),
        RelatedObjects=members + connections,
        RelatingGroup=analysis,
    )
    model.write(str(source))

    from tessera_ifc.reader import read_ifc

    result = read_ifc(source)
    assert result["source"]["ifc_schema"].upper() == "IFC4"
    assert result["source"]["length_scale_to_m"] == pytest.approx(1.0)
    assert result["source"]["force_scale_to_n"] == pytest.approx(1.0)
    assert result["source"]["moment_scale_to_nm"] == pytest.approx(1.0)
    assert result["counts"]["analysis_models"] == 1
    assert result["counts"]["curve_members"] == 3
    assert result["counts"]["connections"] == 3
    assert result["counts"]["member_axes"] == 3
    assert len(result["connection_positions"]) == 3
    assert result["counts"]["analysis_model_assignments"] == 1
    assert result["counts"]["support_conditions"] == 3
    assert result["counts"]["structural_point_actions"] == 1
    assert result["counts"]["load_groups"] == 1
    load_group_record = next(
        item for item in result["structural_entities"]
        if item["ifc_type"] == "IfcStructuralLoadCase"
    )
    assert load_group_record["coefficient"] == pytest.approx(1.0)
    assert result["counts"]["activity_relationships"] == 1
    assert result["analysis_model_assignments"][0]["source_id"] == assignment.GlobalId
    assert set(result["analysis_model_assignments"][0]["related_objects"]) == {
        item.GlobalId for item in members + connections
    }
    assert len(result["structural_relationships"]) == 6
    axes = {item["source_member"]: item for item in result["member_axes"]}
    positions = {item["source_connection"]: item["coordinates_m"] for item in result["connection_positions"]}
    assert positions == {
        item.GlobalId: list(coordinates[index])
        for index, item in enumerate(connections)
    }
    assert set(axes) == {item.GlobalId for item in members}
    for member, (i, j) in zip(members, pairs):
        axis = axes[member.GlobalId]
        assert axis["point_count"] == 2
        assert axis["start_m"] == pytest.approx(list(coordinates[i]))
        assert axis["end_m"] == pytest.approx(list(coordinates[j]))
    assert result["status"] == "INVENTORIED_NOT_NORMALIZED"
    assert "STRUCTURAL_ITEMS_NOT_ASSIGNED_TO_ANALYSIS_MODEL" not in result["issues"]
    assert "SECTION_AND_MATERIAL_ASSIGNMENTS_NOT_NORMALIZED" in result["issues"]
    assert "SUPPORTS_AND_LOADS_NOT_NORMALIZED" in result["issues"]
    assert len(result["support_conditions"]) == 3
    assert all(item["connection_axes_global"] is True for item in result["support_conditions"])
    support_by_node = {item["source_connection"]: item for item in result["support_conditions"]}
    assert support_by_node[connections[0].GlobalId]["dofs"]["TranslationalStiffnessX"] == {
        "kind": "BOOLEAN", "value": support_dofs[0][0]
    }
    assert result["structural_actions"][0]["applied_load_type"] == "IfcStructuralLoadSingleForce"
    assert result["structural_actions"][0]["components"]["ForceY"] == pytest.approx(-10000.0)
    assert result["activity_relationships"][0]["relating_element"] == connections[2].GlobalId
    assert result["load_group_assignments"][0]["load_group"] == load_group.GlobalId
    assert result["load_group_assignments"][0]["actions"] == [action.GlobalId]

    # Convert the same parsed IFC inventory. Scales are explicit external
    # unit mappings; this fixture deliberately uses N and N.m.
    from tessera_ifc.structural_ir import convert_inventory_to_ir
    project_data = {
        "project_id": "IFC4-TRUSS", "name": "IFC4 truss fixture",
        "length_unit": "m", "force_unit": "N", "stress_unit": "Pa",
        "coordinate_system": "local_cartesian", "origin": [0.0, 0.0, 0.0],
    }
    member_ids = [member.GlobalId for member in members]
    ir = convert_inventory_to_ir(
        result,
        project=project_data,
        source_revision="IFC4-FIXTURE-REV-1",
        section_by_member={guid: {
            "id": "SEC-TRUSS", "section_type": "GENERAL", "area_m2": 0.001,
            "provenance": {"state": "SOURCE_EXPLICIT", "source_entities": ["SECTION-CATALOG:SEC-TRUSS"]},
        } for guid in member_ids},
        material_by_member={guid: {
            "id": "MAT-STEEL", "material_type": "STEEL", "elastic_modulus_pa": 200e9,
            "provenance": {"state": "SOURCE_EXPLICIT", "source_entities": ["MATERIAL-CATALOG:MAT-STEEL"]},
        } for guid in member_ids},
        member_type_by_guid={guid: "TRUSS" for guid in member_ids},
    )
    assert len(ir.supports) == 3
    assert len(ir.load_cases) == 1
    assert len(ir.nodal_loads) == 1
    assert ir.sections[0].provenance.source_entities == ["SECTION-CATALOG:SEC-TRUSS"]
    assert ir.materials[0].provenance.source_entities == ["MATERIAL-CATALOG:MAT-STEEL"]
    support_ir_by_node = {item.node_id: item for item in ir.supports}
    assert support_ir_by_node[f"IFC-NODE:{connections[0].GlobalId}"].restrained_dofs == [True, True, True, False, False, False]
    assert support_ir_by_node[f"IFC-NODE:{connections[2].GlobalId}"].restrained_dofs == [False, False, True, False, False, False]
    assert ir.nodal_loads[0].force_n == pytest.approx([0.0, -10000.0, 0.0])
    assert ir.nodal_loads[0].provenance.state == "SOURCE_EXPLICIT"
    assert ir.load_cases[0].category == "LIVE"
    preflight = ir.solver_admissibility_issues()
    assert "NO_SUPPORTS_DEFINED" not in preflight
    assert "NO_LOAD_CASES_DEFINED" not in preflight
    assert "NO_NODAL_LOADS_DEFINED" not in preflight
    assert "IR_NOT_VALIDATED" in preflight
    assert "ENGINEERING_INTERPRETATION_NOT_APPROVED" not in preflight  # approval is a separate release gate

    # End-to-end numerical path: real IFC4 STEP -> inventory -> Structural IR
    # -> existing M3 OpenSeesPy model -> independent direct-stiffness check.
    # This is a local benchmark only; it does not invoke CAL or authorize release.
    from tessera_ifc.opensees_truss import to_opensees_2d_truss
    from tessera_adapters.opensees_truss import compare_solvers

    translated = to_opensees_2d_truss(ir)
    assert translated["execution_authorized"] is False
    assert translated["load_N"] == pytest.approx(10000.0)
    numerical_check = compare_solvers(translated["model"], translated["load_N"])
    assert numerical_check["passed"] is True


def test_support_axes_follow_condition_coordinate_system_not_object_placement():
    condition = FakeEntity("condition-guid", "IfcBoundaryNodeCondition")
    rotated_object_placement = FakeEntity("placement-guid", "IfcLocalPlacement")
    default_axes_connection = FakeEntity(
        "connection-default-axes", "IfcStructuralPointConnection",
        AppliedCondition=condition,
        ObjectPlacement=rotated_object_placement,
        ConditionCoordinateSystem=None,
    )
    default_record = _support_condition(default_axes_connection)
    assert _support_axes_are_global(default_axes_connection) is True
    assert default_record["connection_axes_global"] is True
    assert default_record["source_condition_coordinate_system"] is None

    explicit_coordinate_system = FakeEntity("condition-cs-guid", "IfcAxis2Placement3D")
    explicit_axes_connection = FakeEntity(
        "connection-explicit-axes", "IfcStructuralPointConnection",
        AppliedCondition=condition,
        ObjectPlacement=None,
        ConditionCoordinateSystem=explicit_coordinate_system,
    )
    explicit_record = _support_condition(explicit_axes_connection)
    assert _support_axes_are_global(explicit_axes_connection) is False
    assert explicit_record["connection_axes_global"] is False
    assert explicit_record["source_condition_coordinate_system"] == "condition-cs-guid"


def test_inventory_preserves_factored_group_assignments_separately():
    load_case = FakeEntity("load-case", "IfcStructuralLoadCase")
    combination = FakeEntity("combination", "IfcStructuralLoadGroup")
    relation = FakeEntity(
        "factor-assignment", "IfcRelAssignsToGroupByFactor",
        RelatingGroup=combination, RelatedObjects=[load_case], Factor=1.35,
    )
    result = inventory_model(FakeModel({
        "IfcStructuralLoadGroup": [load_case, combination],
        "IfcRelAssignsToGroup": [relation],
    }), b"source")
    assert result["load_group_assignments"] == []
    assert len(result["factor_group_assignments"]) == 1
    record = result["factor_group_assignments"][0]
    assert record["source_id"] == "factor-assignment"
    assert record["ifc_type"] == "IfcRelAssignsToGroupByFactor"
    assert record["relating_group"] == "combination"
    assert record["related_objects"] == ["load-case"]
    assert record["factor"] == pytest.approx(1.35)


def test_inventory_unwraps_typed_numeric_load_and_self_weight_measures():
    class Measure:
        def __init__(self, value):
            self.wrappedValue = value

        def is_a(self):
            return "IfcForceMeasure"

    applied_load = FakeEntity(
        "load-single-force", "IfcStructuralLoadSingleForce",
        ForceX=Measure(125.0), ForceY=Measure(-250.0), ForceZ=Measure(0.0),
        MomentX=Measure(0.0), MomentY=Measure(0.0), MomentZ=Measure(0.0),
    )
    action = FakeEntity(
        "point-action", "IfcStructuralPointAction",
        AppliedLoad=applied_load, GlobalOrLocal="GLOBAL_COORDS", DestabilizingLoad=False,
    )
    load_case = FakeEntity(
        "load-case", "IfcStructuralLoadCase",
        SelfWeightCoefficients=[Measure(0.0), Measure(0.0), Measure(-1.0)],
    )
    result = inventory_model(FakeModel({
        "IfcStructuralPointAction": [action],
        "IfcStructuralLoadCase": [load_case],
    }), b"source")
    assert result["structural_actions"][0]["components"]["ForceX"] == pytest.approx(125.0)
    case = next(item for item in result["structural_entities"] if item["source_id"] == "load-case")
    assert case["selfWeightCoefficients"] == [0.0, 0.0, -1.0]
