import pytest

from tessera_ifc.structural_ir import IFCToIRBlocked, convert_inventory_to_ir


def truss_inventory():
    node_guids = ["NODE-A", "NODE-B", "NODE-C"]
    member_guids = ["MEMBER-1", "MEMBER-2", "MEMBER-3"]
    coordinates = {
        "NODE-A": [0.0, 0.0, 0.0],
        "NODE-B": [3.0, 0.0, 0.0],
        "NODE-C": [1.5, 2.0, 0.0],
    }
    pairs = [
        ("MEMBER-1", "NODE-A", "NODE-B"),
        ("MEMBER-2", "NODE-B", "NODE-C"),
        ("MEMBER-3", "NODE-C", "NODE-A"),
    ]
    entities = [
        {"source_id": guid, "ifc_type": "IfcStructuralAnalysisModel"}
        for guid in ["ANALYSIS-1"]
    ]
    entities += [
        {"source_id": guid, "ifc_type": "IfcStructuralCurveMember"}
        for guid in member_guids
    ]
    entities += [
        {"source_id": guid, "ifc_type": "IfcStructuralPointConnection"}
        for guid in node_guids
    ]
    relationships = []
    axes = []
    for member, start, end in pairs:
        axes.append({
            "source_member": member,
            "curve_type": "IfcPolyline",
            "points_m": [coordinates[start], coordinates[end]],
        })
        relationships.extend([
            {"ifc_type": "IfcRelConnectsStructuralMember", "relating_member": member, "related_connection": start},
            {"ifc_type": "IfcRelConnectsStructuralMember", "relating_member": member, "related_connection": end},
        ])
    return {
        "status": "INVENTORIED_NOT_NORMALIZED",
        "source": {
            "ifc_schema": "IFC4",
            "file_sha256": "a" * 64,
        },
        "structural_entities": entities,
        "structural_relationships": relationships,
        "member_axes": axes,
        "connection_positions": [
            {"source_connection": guid, "coordinates_m": xyz}
            for guid, xyz in coordinates.items()
        ],
    }


PROJECT = {
    "project_id": "TRUSS-001",
    "name": "IFC-derived truss",
    "length_unit": "m",
    "force_unit": "N",
    "stress_unit": "Pa",
    "coordinate_system": "local_cartesian",
    "origin": [0.0, 0.0, 0.0],
}
SECTION = {
    "id": "SEC-01",
    "section_type": "GENERAL",
    "area_m2": 0.001,
    "provenance": {"state": "SOURCE_EXPLICIT", "source_entities": ["SECTION-SOURCE-01"]},
}
MATERIAL = {
    "id": "MAT-01",
    "material_type": "STEEL",
    "elastic_modulus_pa": 200e9,
    "provenance": {"state": "SOURCE_EXPLICIT", "source_entities": ["MATERIAL-SOURCE-01"]},
}


def test_conversion_requires_explicit_section_material_and_member_classification():
    with pytest.raises(IFCToIRBlocked) as error:
        convert_inventory_to_ir(
            truss_inventory(),
            project=PROJECT,
            source_revision="REV-1",
            section_by_member={},
            material_by_member={},
            member_type_by_guid={},
        )
    assert any(issue.startswith("SECTION_MAPPING_MISSING:") for issue in error.value.issues)
    assert any(issue.startswith("MATERIAL_MAPPING_MISSING:") for issue in error.value.issues)
    assert any(issue.startswith("MEMBER_TYPE_MAPPING_MISSING:") for issue in error.value.issues)


def test_conversion_builds_proposed_ir_from_explicit_truss_topology():
    inventory = truss_inventory()
    member_ids = ["MEMBER-1", "MEMBER-2", "MEMBER-3"]
    ir = convert_inventory_to_ir(
        inventory,
        project=PROJECT,
        source_revision="REV-1",
        section_by_member={guid: SECTION for guid in member_ids},
        material_by_member={guid: MATERIAL for guid in member_ids},
        member_type_by_guid={guid: "TRUSS" for guid in member_ids},
    )
    assert len(ir.nodes) == 3
    assert len(ir.members) == 3
    assert len(ir.sections) == 1
    assert len(ir.materials) == 1
    assert ir.assurance.interpretation_status == "PROPOSED"
    assert ir.assurance.validation_status == "NOT_VALIDATED"
    assert ir.assurance.engineering_approval == "NOT_APPROVED"
    assert all(member.provenance.state == "EXTERNALLY_MAPPED" for member in ir.members)
    assert all(section.provenance.state == "EXTERNALLY_MAPPED" for section in ir.sections)
    assert all(material.provenance.state == "EXTERNALLY_MAPPED" for material in ir.materials)
    assert "IR_NOT_VALIDATED" in ir.solver_admissibility_issues()
    assert "ENGINEERING_INTERPRETATION_NOT_APPROVED" not in ir.solver_admissibility_issues()  # approval is not a numerical preflight condition
    assert "NO_SUPPORTS_DEFINED" in ir.solver_admissibility_issues()
    assert "NO_LOAD_CASES_DEFINED" in ir.solver_admissibility_issues()
    assert "NO_NODAL_LOADS_DEFINED" in ir.solver_admissibility_issues()


def test_conversion_rejects_axis_endpoint_relationship_mismatch():
    inventory = truss_inventory()
    inventory["connection_positions"][0]["coordinates_m"] = [99.0, 99.0, 0.0]
    with pytest.raises(IFCToIRBlocked, match="MEMBER_AXIS_CONNECTION_COORDINATES_MISMATCH"):
        convert_inventory_to_ir(
            inventory,
            project=PROJECT,
            source_revision="REV-1",
            section_by_member={guid: SECTION for guid in ["MEMBER-1", "MEMBER-2", "MEMBER-3"]},
            material_by_member={guid: MATERIAL for guid in ["MEMBER-1", "MEMBER-2", "MEMBER-3"]},
            member_type_by_guid={guid: "TRUSS" for guid in ["MEMBER-1", "MEMBER-2", "MEMBER-3"]},
        )

def test_conversion_rejects_non_metre_or_non_local_coordinate_frame():
    project = dict(PROJECT)
    project["length_unit"] = "mm"
    with pytest.raises(IFCToIRBlocked, match="IR_COORDINATE_UNIT_MUST_BE_METRES"):
        convert_inventory_to_ir(
            truss_inventory(),
            project=project,
            source_revision="REV-1",
            section_by_member={guid: SECTION for guid in ["MEMBER-1", "MEMBER-2", "MEMBER-3"]},
            material_by_member={guid: MATERIAL for guid in ["MEMBER-1", "MEMBER-2", "MEMBER-3"]},
            member_type_by_guid={guid: "TRUSS" for guid in ["MEMBER-1", "MEMBER-2", "MEMBER-3"]},
        )


def test_conversion_rejects_nonpositive_or_nonfinite_coordinate_tolerance():
    member_ids = ["MEMBER-1", "MEMBER-2", "MEMBER-3"]
    mappings = {
        "section_by_member": {guid: SECTION for guid in member_ids},
        "material_by_member": {guid: MATERIAL for guid in member_ids},
        "member_type_by_guid": {guid: "TRUSS" for guid in member_ids},
    }
    for tolerance in (0.0, -1.0, float("nan"), float("inf")):
        with pytest.raises(IFCToIRBlocked, match="COORDINATE_TOLERANCE_MUST_BE_FINITE_AND_POSITIVE"):
            convert_inventory_to_ir(
                truss_inventory(), project=PROJECT, source_revision="REV-1",
                coordinate_tolerance_m=tolerance, **mappings,
            )


def test_conversion_rejects_malformed_axis_coordinates_with_stable_issue():
    inventory = truss_inventory()
    inventory["member_axes"][0]["points_m"][0] = [0.0, float("nan"), 0.0]
    member_ids = ["MEMBER-1", "MEMBER-2", "MEMBER-3"]
    with pytest.raises(IFCToIRBlocked, match="INVALID_MEMBER_AXIS_COORDINATES"):
        convert_inventory_to_ir(
            inventory, project=PROJECT, source_revision="REV-1",
            section_by_member={guid: SECTION for guid in member_ids},
            material_by_member={guid: MATERIAL for guid in member_ids},
            member_type_by_guid={guid: "TRUSS" for guid in member_ids},
        )


def _conversion_mappings():
    member_ids = ["MEMBER-1", "MEMBER-2", "MEMBER-3"]
    return {
        "section_by_member": {guid: SECTION for guid in member_ids},
        "material_by_member": {guid: MATERIAL for guid in member_ids},
        "member_type_by_guid": {guid: "TRUSS" for guid in member_ids},
    }


def test_conversion_blocks_unknown_support_dofs_instead_of_assuming_free():
    inventory = truss_inventory()
    inventory["support_conditions"] = [{
        "source_connection": "NODE-A",
        "source_condition": "STEP:900",
        "condition_type": "IfcBoundaryNodeCondition",
        "connection_axes_global": True,
        "dofs": {
            "TranslationalStiffnessX": {"kind": "BOOLEAN", "value": True},
            "TranslationalStiffnessY": {"kind": "BOOLEAN", "value": True},
            "TranslationalStiffnessZ": {"kind": "BOOLEAN", "value": True},
            "RotationalStiffnessX": {"kind": "BOOLEAN", "value": False},
            "RotationalStiffnessY": {"kind": "UNKNOWN", "value": None},
            "RotationalStiffnessZ": {"kind": "BOOLEAN", "value": False},
        },
    }]
    with pytest.raises(IFCToIRBlocked, match="SUPPORT_DOF_UNSPECIFIED_OR_UNSUPPORTED"):
        convert_inventory_to_ir(
            inventory, project=PROJECT, source_revision="REV-1",
            **_conversion_mappings(),
        )


def test_conversion_blocks_elastic_support_without_stiffness_unit_mapping():
    inventory = truss_inventory()
    inventory["support_conditions"] = [{
        "source_connection": "NODE-A",
        "source_condition": "STEP:901",
        "condition_type": "IfcBoundaryNodeCondition",
        "connection_axes_global": True,
        "dofs": {
            "TranslationalStiffnessX": {"kind": "NUMERIC", "value": 125000.0},
            "TranslationalStiffnessY": {"kind": "BOOLEAN", "value": True},
            "TranslationalStiffnessZ": {"kind": "BOOLEAN", "value": True},
            "RotationalStiffnessX": {"kind": "BOOLEAN", "value": False},
            "RotationalStiffnessY": {"kind": "BOOLEAN", "value": False},
            "RotationalStiffnessZ": {"kind": "BOOLEAN", "value": False},
        },
    }]
    with pytest.raises(IFCToIRBlocked, match="ELASTIC_SUPPORT_STIFFNESS_REQUIRES_UNIT_MAPPING"):
        convert_inventory_to_ir(
            inventory, project=PROJECT, source_revision="REV-1",
            **_conversion_mappings(),
        )


def test_conversion_blocks_local_point_action_and_conflicting_unit_mapping():
    inventory = truss_inventory()
    inventory["structural_entities"].append({
        "source_id": "LOAD-GROUP-1",
        "ifc_type": "IfcStructuralLoadGroup",
        "name": "Live",
        "actionSource": "LIVE_LOAD_Q",
    })
    inventory["structural_actions"] = [{
        "source_action": "ACTION-1",
        "action_type": "IfcStructuralPointAction",
        "global_or_local": "LOCAL_COORDS",
        "applied_load_id": "STEP:902",
        "applied_load_type": "IfcStructuralLoadSingleForce",
        "components": {
            "ForceX": 0.0, "ForceY": -100.0, "ForceZ": 0.0,
            "MomentX": 0.0, "MomentY": 0.0, "MomentZ": 0.0,
        },
    }]
    inventory["activity_relationships"] = [{
        "source_id": "ACTIVITY-REL-1",
        "relating_element": "NODE-C",
        "related_activity": "ACTION-1",
    }]
    inventory["load_group_assignments"] = [{
        "source_id": "LOAD-GROUP-REL-1",
        "load_group": "LOAD-GROUP-1",
        "actions": ["ACTION-1"],
    }]
    inventory["source"]["force_scale_to_n"] = 1.0
    inventory["source"]["moment_scale_to_nm"] = 1.0
    with pytest.raises(IFCToIRBlocked) as error:
        convert_inventory_to_ir(
            inventory, project=PROJECT, source_revision="REV-1",
            load_unit_scales={
                "force_to_n": 2.0, "moment_to_nm": 1.0,
                "force_unit": "kN", "moment_unit": "N.m",
                "mapping_id": "CONFLICTING-MAP",
            },
            **_conversion_mappings(),
        )
    assert "EXTERNAL_FORCE_UNIT_MAPPING_CONFLICTS_WITH_IFC_ASSIGNMENT" in error.value.issues
    assert "POINT_ACTION_REQUIRES_GLOBAL_COORDINATES:ACTION-1" in error.value.issues


def test_conversion_allows_internal_joints_without_applied_support_conditions():
    inventory = truss_inventory()
    inventory["support_conditions"] = [{
        "source_connection": "NODE-A",
        "source_condition": "STEP:910",
        "condition_type": "IfcBoundaryNodeCondition",
        "connection_axes_global": True,
        "dofs": {
            "TranslationalStiffnessX": {"kind": "BOOLEAN", "value": True},
            "TranslationalStiffnessY": {"kind": "BOOLEAN", "value": True},
            "TranslationalStiffnessZ": {"kind": "BOOLEAN", "value": True},
            "RotationalStiffnessX": {"kind": "BOOLEAN", "value": False},
            "RotationalStiffnessY": {"kind": "BOOLEAN", "value": False},
            "RotationalStiffnessZ": {"kind": "BOOLEAN", "value": False},
        },
    }]
    ir = convert_inventory_to_ir(
        inventory, project=PROJECT, source_revision="REV-1",
        **_conversion_mappings(),
    )
    assert len(ir.supports) == 1
    assert "NO_SUPPORTS_DEFINED" not in ir.solver_admissibility_issues()


def test_conversion_blocks_duplicate_point_support_conditions():
    inventory = truss_inventory()
    record = {
        "source_connection": "NODE-A",
        "source_condition": "STEP:911",
        "condition_type": "IfcBoundaryNodeCondition",
        "connection_axes_global": True,
        "dofs": {
            "TranslationalStiffnessX": {"kind": "BOOLEAN", "value": True},
            "TranslationalStiffnessY": {"kind": "BOOLEAN", "value": True},
            "TranslationalStiffnessZ": {"kind": "BOOLEAN", "value": True},
            "RotationalStiffnessX": {"kind": "BOOLEAN", "value": False},
            "RotationalStiffnessY": {"kind": "BOOLEAN", "value": False},
            "RotationalStiffnessZ": {"kind": "BOOLEAN", "value": False},
        },
    }
    inventory["support_conditions"] = [record, dict(record)]
    with pytest.raises(IFCToIRBlocked) as error:
        convert_inventory_to_ir(
            inventory, project=PROJECT, source_revision="REV-1",
            **_conversion_mappings(),
        )
    assert "DUPLICATE_SUPPORT_CONDITION_FOR_POINT_CONNECTION" in error.value.issues


def test_conversion_blocks_support_or_load_extraction_errors():
    for issue_key, issue in (
        ("support_issues", "SUPPORT_EXTRACTION_UNAVAILABLE:RuntimeError"),
        ("load_issues", "LOAD_EXTRACTION_UNAVAILABLE:RuntimeError"),
    ):
        inventory = truss_inventory()
        inventory[issue_key] = [issue]
        with pytest.raises(IFCToIRBlocked) as error:
            convert_inventory_to_ir(
                inventory, project=PROJECT, source_revision="REV-1",
                **_conversion_mappings(),
            )
        assert any(issue in item for item in error.value.issues)


def test_conversion_blocks_member_releases_and_rotated_support_frames():
    inventory = truss_inventory()
    inventory["structural_relationships"][0]["applied_condition"] = "STEP:910"
    inventory["support_conditions"] = [{
        "source_connection": "NODE-A",
        "source_condition": "STEP:911",
        "condition_type": "IfcBoundaryNodeCondition",
        "connection_axes_global": False,
        "dofs": {
            "TranslationalStiffnessX": {"kind": "BOOLEAN", "value": True},
            "TranslationalStiffnessY": {"kind": "BOOLEAN", "value": True},
            "TranslationalStiffnessZ": {"kind": "BOOLEAN", "value": True},
            "RotationalStiffnessX": {"kind": "BOOLEAN", "value": False},
            "RotationalStiffnessY": {"kind": "BOOLEAN", "value": False},
            "RotationalStiffnessZ": {"kind": "BOOLEAN", "value": False},
        },
    }]
    with pytest.raises(IFCToIRBlocked) as error:
        convert_inventory_to_ir(
            inventory, project=PROJECT, source_revision="REV-1",
            **_conversion_mappings(),
        )
    assert any(issue.startswith("MEMBER_CONNECTION_RELEASE_CONDITIONS_UNSUPPORTED:") for issue in error.value.issues)
    assert "SUPPORT_CONNECTION_AXES_NOT_GLOBAL:NODE-A" in error.value.issues


def test_conversion_blocks_eccentric_member_connection_relationships():
    inventory = truss_inventory()
    inventory["structural_relationships"][0]["has_eccentricity"] = True
    with pytest.raises(IFCToIRBlocked, match="MEMBER_ECCENTRICITY_UNSUPPORTED"):
        convert_inventory_to_ir(
            inventory, project=PROJECT, source_revision="REV-1",
            **_conversion_mappings(),
        )


def test_conversion_rejects_generic_load_group_as_load_case():
    inventory = truss_inventory()
    inventory["structural_entities"].append({
        "source_id": "LOAD-GROUP-1",
        "ifc_type": "IfcStructuralLoadGroup",
        "predefinedType": "LOAD_GROUP",
        "name": "Live load group",
        "actionSource": "LIVE_LOAD_Q",
        "actionType": "VARIABLE_Q",
        "coefficient": 1.0,
    })
    inventory["structural_actions"] = [{
        "source_action": "ACTION-1",
        "action_type": "IfcStructuralPointAction",
        "global_or_local": "GLOBAL_COORDS",
        "destabilizing_load": False,
        "applied_load_id": "STEP:902",
        "applied_load_type": "IfcStructuralLoadSingleForce",
        "components": {
            "ForceX": 0.0, "ForceY": -100.0, "ForceZ": 0.0,
            "MomentX": 0.0, "MomentY": 0.0, "MomentZ": 0.0,
        },
    }]
    inventory["activity_relationships"] = [{
        "source_id": "ACTIVITY-REL-1",
        "relating_element": "NODE-C",
        "related_activity": "ACTION-1",
    }]
    inventory["load_group_assignments"] = [{
        "source_id": "LOAD-GROUP-REL-1",
        "load_group": "LOAD-GROUP-1",
        "actions": ["ACTION-1"],
    }]
    inventory["source"]["force_scale_to_n"] = 1.0
    inventory["source"]["moment_scale_to_nm"] = 1.0
    with pytest.raises(IFCToIRBlocked) as error:
        convert_inventory_to_ir(
            inventory, project=PROJECT, source_revision="REV-1",
            **_conversion_mappings(),
        )
    assert "POINT_ACTION_REQUIRES_EXPLICIT_IFC_LOAD_CASE:ACTION-1:LOAD-GROUP-1" in error.value.issues


def test_conversion_blocks_negative_elastic_support_stiffness():
    inventory = truss_inventory()
    inventory["support_conditions"] = [{
        "source_connection": "NODE-A",
        "source_condition": "STEP:920",
        "condition_type": "IfcBoundaryNodeCondition",
        "connection_axes_global": True,
        "dofs": {
            "TranslationalStiffnessX": {"kind": "NUMERIC", "value": -1000.0},
            "TranslationalStiffnessY": {"kind": "BOOLEAN", "value": True},
            "TranslationalStiffnessZ": {"kind": "BOOLEAN", "value": True},
            "RotationalStiffnessX": {"kind": "BOOLEAN", "value": False},
            "RotationalStiffnessY": {"kind": "BOOLEAN", "value": False},
            "RotationalStiffnessZ": {"kind": "BOOLEAN", "value": False},
        },
    }]
    with pytest.raises(IFCToIRBlocked) as error:
        convert_inventory_to_ir(
            inventory, project=PROJECT, source_revision="REV-1",
            **_conversion_mappings(),
        )
    assert "NEGATIVE_SUPPORT_STIFFNESS_REQUIRES_STABILITY_REVIEW:NODE-A:TranslationalStiffnessX" in error.value.issues


def test_conversion_blocks_factored_load_case_combination_assignments():
    inventory = truss_inventory()
    inventory["structural_entities"].extend([
        {
            "source_id": "LOAD-CASE-1", "ifc_type": "IfcStructuralLoadCase",
            "predefinedType": "LOAD_CASE", "name": "Live load case",
            "actionSource": "LIVE_LOAD_Q", "actionType": "VARIABLE_Q", "coefficient": 1.0,
        },
        {
            "source_id": "COMBINATION-1", "ifc_type": "IfcStructuralLoadGroup",
            "predefinedType": "LOAD_COMBINATION", "name": "ULS combination",
        },
    ])
    inventory["structural_actions"] = [{
        "source_action": "ACTION-1", "action_type": "IfcStructuralPointAction",
        "global_or_local": "GLOBAL_COORDS", "destabilizing_load": False,
        "applied_load_id": "STEP:921", "applied_load_type": "IfcStructuralLoadSingleForce",
        "components": {
            "ForceX": 0.0, "ForceY": -100.0, "ForceZ": 0.0,
            "MomentX": 0.0, "MomentY": 0.0, "MomentZ": 0.0,
        },
    }]
    inventory["activity_relationships"] = [{
        "source_id": "ACTIVITY-REL-1", "relating_element": "NODE-C",
        "related_activity": "ACTION-1",
    }]
    inventory["load_group_assignments"] = [{
        "source_id": "LOAD-CASE-REL-1", "load_group": "LOAD-CASE-1",
        "actions": ["ACTION-1"],
    }]
    inventory["factor_group_assignments"] = [{
        "source_id": "COMBINATION-FACTOR-REL-1",
        "ifc_type": "IfcRelAssignsToGroupByFactor",
        "relating_group": "COMBINATION-1",
        "related_objects": ["LOAD-CASE-1"], "factor": 1.35,
    }]
    inventory["source"]["force_scale_to_n"] = 1.0
    inventory["source"]["moment_scale_to_nm"] = 1.0
    with pytest.raises(IFCToIRBlocked) as error:
        convert_inventory_to_ir(
            inventory, project=PROJECT, source_revision="REV-1",
            **_conversion_mappings(),
        )
    assert "LOAD_COMBINATION_FACTORS_UNSUPPORTED:COMBINATION-FACTOR-REL-1" in error.value.issues


def test_conversion_blocks_nested_load_groups_and_self_weight_coefficients():
    inventory = truss_inventory()
    inventory["structural_entities"].append({
        "source_id": "LOAD-CASE-1",
        "ifc_type": "IfcStructuralLoadCase",
        "predefinedType": "LOAD_CASE",
        "name": "Dead load case",
        "actionSource": "DEAD_LOAD_G",
        "actionType": "PERMANENT_G",
        "coefficient": 1.0,
        "selfWeightCoefficients": [0.0, 0.0, -1.0],
    })
    inventory["structural_actions"] = [{
        "source_action": "ACTION-1",
        "action_type": "IfcStructuralPointAction",
        "global_or_local": "GLOBAL_COORDS",
        "destabilizing_load": False,
        "applied_load_id": "STEP:920",
        "applied_load_type": "IfcStructuralLoadSingleForce",
        "components": {
            "ForceX": 0.0, "ForceY": -100.0, "ForceZ": 0.0,
            "MomentX": 0.0, "MomentY": 0.0, "MomentZ": 0.0,
        },
    }]
    inventory["activity_relationships"] = [{
        "source_id": "ACTIVITY-REL-1",
        "relating_element": "NODE-C",
        "related_activity": "ACTION-1",
    }]
    inventory["load_group_assignments"] = [{
        "source_id": "LOAD-CASE-REL-1",
        "load_group": "LOAD-CASE-1",
        "actions": ["ACTION-1"],
        "other_related_objects": ["NESTED-GROUP-1"],
    }]
    inventory["source"]["force_scale_to_n"] = 1.0
    inventory["source"]["moment_scale_to_nm"] = 1.0
    inventory["source"]["unit_assignment_id"] = "STEP:921"
    with pytest.raises(IFCToIRBlocked) as error:
        convert_inventory_to_ir(
            inventory, project=PROJECT, source_revision="REV-1",
            **_conversion_mappings(),
        )
    assert "NESTED_LOAD_GROUP_CONTENT_UNSUPPORTED:LOAD-CASE-1" in error.value.issues
    assert "LOAD_CASE_SELF_WEIGHT_COEFFICIENTS_UNSUPPORTED:LOAD-CASE-1" in error.value.issues


def test_conversion_blocks_factor_assignments_to_load_cases():
    inventory = truss_inventory()
    inventory["structural_entities"].append({
        "source_id": "LOAD-CASE-1",
        "ifc_type": "IfcStructuralLoadCase",
        "predefinedType": "LOAD_CASE",
        "name": "Live case",
        "actionSource": "LIVE_LOAD_Q",
        "actionType": "VARIABLE_Q",
        "coefficient": 1.0,
    })
    inventory["factor_group_assignments"] = [{
        "source_id": "FACTOR-REL-1",
        "related_objects": ["LOAD-CASE-1"],
        "relating_group": "COMBINATION-1",
        "factor": 1.35,
    }]
    with pytest.raises(IFCToIRBlocked, match="LOAD_COMBINATION_FACTORS_UNSUPPORTED"):
        convert_inventory_to_ir(
            inventory, project=PROJECT, source_revision="REV-1",
            **_conversion_mappings(),
        )


def test_external_load_unit_mapping_requires_its_own_identity_and_labels():
    inventory = truss_inventory()
    inventory["structural_entities"].append({
        "source_id": "LOAD-CASE-1", "ifc_type": "IfcStructuralLoadCase",
        "predefinedType": "LOAD_CASE", "name": "Live load case",
        "actionSource": "LIVE_LOAD_Q", "actionType": "VARIABLE_Q", "coefficient": 1.0,
    })
    inventory["structural_actions"] = [{
        "source_action": "ACTION-1", "action_type": "IfcStructuralPointAction",
        "global_or_local": "GLOBAL_COORDS", "destabilizing_load": False,
        "applied_load_id": "STEP:930", "applied_load_type": "IfcStructuralLoadSingleForce",
        "components": {
            "ForceX": 0.0, "ForceY": -100.0, "ForceZ": 0.0,
            "MomentX": 0.0, "MomentY": 0.0, "MomentZ": 0.0,
        },
    }]
    inventory["activity_relationships"] = [{
        "source_id": "ACTIVITY-REL-1", "relating_element": "NODE-C",
        "related_activity": "ACTION-1",
    }]
    inventory["load_group_assignments"] = [{
        "source_id": "LOAD-CASE-REL-1", "load_group": "LOAD-CASE-1",
        "actions": ["ACTION-1"],
    }]
    inventory["source"].update({
        "force_scale_to_n": 1.0, "moment_scale_to_nm": 1.0,
        "unit_assignment_id": "STEP:UNIT-ASSIGNMENT",
    })
    incomplete_mappings = [
        {
            "force_to_n": 1.0, "moment_to_nm": 1.0,
            "force_unit": "N", "moment_unit": "N.m",
        },
        {
            "force_to_n": None, "moment_to_nm": 1.0,
            "force_unit": "N", "moment_unit": "N.m", "mapping_id": "MAP-001",
        },
    ]
    for scales in incomplete_mappings:
        with pytest.raises(IFCToIRBlocked) as error:
            convert_inventory_to_ir(
                inventory, project=PROJECT, source_revision="REV-1",
                load_unit_scales=scales, **_conversion_mappings(),
            )
        assert "LOAD_FORCE_AND_MOMENT_UNIT_MAPPING_REQUIRED" in error.value.issues
