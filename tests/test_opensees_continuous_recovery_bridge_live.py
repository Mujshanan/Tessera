import pytest


def test_live_openseespy_uniform_load_capture_to_continuous_recovery():
    """Exercise native capture, independent reactions, and exact M(x) recovery."""
    import openseespy.opensees as ops

    from prototypes.opensees_capture_layout_adapter import capture_with_registered_layouts
    from prototypes.opensees_continuous_recovery_bridge import (
        recover_from_opensees_native_capture,
    )
    from prototypes.opensees_native_force_capture import canonical_sha256

    length = 4.0
    load_intensity = 1000.0
    element_tag = 81
    member_id = "B-UDL-01"
    local_axis_id = "GLOBAL-X-ALIGNED-LOCAL-XY-0.1"
    load_case_id = "LC-UDL-01"
    load_combination_id = "ULS-UDL-01"

    ops.wipe()
    try:
        ops.model("basic", "-ndm", 2, "-ndf", 3)
        ops.node(101, 0.0, 0.0)
        ops.node(102, length, 0.0)
        # Simply supported beam: translations restrained, rotations released.
        ops.fix(101, 1, 1, 0)
        ops.fix(102, 0, 1, 0)
        ops.geomTransf("Linear", 1)
        ops.element("elasticBeamColumn", element_tag, 101, 102, 0.01, 200e9, 1.0e-5, 1)
        ops.timeSeries("Linear", 1)
        ops.pattern("Plain", 1, 1)
        ops.eleLoad("-ele", element_tag, "-type", "-beamUniform", -load_intensity)
        ops.constraints("Transformation")
        ops.numberer("RCM")
        ops.system("BandGeneral")
        ops.test("NormDispIncr", 1e-12, 30)
        ops.algorithm("Linear")
        ops.integrator("LoadControl", 1.0)
        ops.analysis("Static")
        assert ops.analyze(1) == 0

        ops.reactions()
        reaction_i = ops.nodeReaction(101)
        reaction_j = ops.nodeReaction(102)
        assert reaction_i[1] == pytest.approx(load_intensity * length / 2, rel=1e-8)
        assert reaction_j[1] == pytest.approx(load_intensity * length / 2, rel=1e-8)
        assert reaction_i[2] == pytest.approx(0.0, abs=1e-7)
        assert reaction_j[2] == pytest.approx(0.0, abs=1e-7)

        native_local_force = list(map(float, ops.eleResponse(element_tag, "localForce")))
        model_payload = {
            "schema": "TESSERA-ANALYSIS-MODEL-0.1",
            "solver": {"name": "OpenSeesPy", "version": "3.8.0.0"},
            "elements": [{
                "element_tag": element_tag,
                "element_type": "elasticBeamColumn",
                "member_id": member_id,
                "node_i": 101,
                "node_j": 102,
            }],
        }
        model_fingerprint = canonical_sha256(model_payload)
        model_artifact = {**model_payload, "model_fingerprint_sha256": model_fingerprint}
        result_hash = canonical_sha256({
            "native_local_force": native_local_force,
            "reaction_i": list(map(float, reaction_i)),
            "reaction_j": list(map(float, reaction_j)),
            "displacement_i": list(map(float, ops.nodeDisp(101))),
            "displacement_j": list(map(float, ops.nodeDisp(102))),
        })

        capture = capture_with_registered_layouts(
            ops,
            ndm=2,
            ndf_per_node=3,
            solver_version="3.8.0.0",
            analysis_result_sha256=result_hash,
            model_fingerprint_sha256=model_fingerprint,
            load_case_id=load_case_id,
            units={"force": "N", "length": "m", "moment": "N*m"},
            elements=[{
                "element_tag": element_tag,
                "element_type": "elasticBeamColumn",
                "response_length": 6,
                "response_layout_id": "OPENSEES-ELASTICBEAMCOLUMN-2D-LOCALFORCE-0.1",
                "local_axes_id": local_axis_id,
            }],
        )
        geometry_artifact = {
            "schema": "TESSERA-MEMBER-GEOMETRY-0.1",
            "member_id": member_id,
            "element_tag": element_tag,
            "node_i": 101,
            "node_j": 102,
            "coordinate": "ELEMENT_I_TO_J",
            "length_m": length,
            "local_axis_id": local_axis_id,
        }
        load_artifact = {
            "schema": "TESSERA-MEMBER-DISTRIBUTED-LOAD-0.1",
            "member_id": member_id,
            "element_tag": element_tag,
            "load_case_id": load_case_id,
            "load_combination_id": load_combination_id,
            "local_axis_id": local_axis_id,
            "model_fingerprint_sha256": model_fingerprint,
            "units": {"force": "N", "length": "m", "moment": "N*m"},
            "intervals": [{
                "x_start_m": 0.0,
                "x_end_m": length,
                "q_coefficients_n_per_m": [load_intensity],
            }],
        }
        end_actions_artifact = {
            "schema": "TESSERA-MEMBER-END-ACTIONS-0.1",
            "member_id": member_id,
            "element_tag": element_tag,
            "load_case_id": load_case_id,
            "load_combination_id": load_combination_id,
            "local_axis_id": local_axis_id,
            "model_fingerprint_sha256": model_fingerprint,
            "analysis_result_sha256": result_hash,
            "units": {"force": "N", "length": "m", "moment": "N*m"},
            # Signed recovery actions are obtained from independent support
            # reactions, not inferred from raw native localForce signs.
            "start_shear_n": float(reaction_i[1]),
            "start_moment_nm": 0.0,
            "terminal_shear_n": -float(reaction_j[1]),
            "terminal_moment_nm": 0.0,
        }

        bridged = recover_from_opensees_native_capture(
            capture,
            expected_capture_sha256=capture["artifact_sha256"],
            model_artifact=model_artifact,
            geometry_artifact=geometry_artifact,
            load_artifact=load_artifact,
            end_actions_artifact=end_actions_artifact,
            member_id=member_id,
            element_tag=element_tag,
        )
        assert bridged.recovery.maximum_absolute_moment == pytest.approx(
            load_intensity * length**2 / 8, rel=1e-8,
        )
        assert bridged.recovery.x_at_maximum == pytest.approx(length / 2, abs=1e-8)
        assert bridged.reviewer_disposition == "PENDING"
    finally:
        ops.wipe()
