"""Live reversed-connectivity fixture for the registered 2D localForce layout."""

import pytest


LAYOUT_ID = "OPENSEES-ELASTICBEAMCOLUMN-2D-LOCALFORCE-0.1"


def test_reversed_connectivity_keeps_i_j_labels_attached_to_element_nodes():
    import openseespy.opensees as ops

    length = 2.0
    load = 1000.0
    ops.wipe()
    try:
        ops.model("basic", "-ndm", 2, "-ndf", 3)
        # Deliberately number the free end first and the fixed end second.
        ops.node(1, length, 0.0)
        ops.node(2, 0.0, 0.0)
        ops.fix(2, 1, 1, 1)
        ops.geomTransf("Linear", 1)
        # Element local x points from global +X toward global -X.
        ops.element("elasticBeamColumn", 51, 1, 2, 0.01, 200e9, 1.0e-5, 1)
        ops.timeSeries("Linear", 1)
        ops.pattern("Plain", 1, 1)
        # Global -Y is local +y for this reversed connectivity.
        ops.load(1, 0.0, -load, 0.0)
        ops.constraints("Transformation")
        ops.numberer("RCM")
        ops.system("BandGeneral")
        ops.test("NormDispIncr", 1e-12, 20)
        ops.algorithm("Linear")
        ops.integrator("LoadControl", 1.0)
        ops.analysis("Static")
        assert ops.analyze(1) == 0

        from prototypes.opensees_capture_layout_adapter import (
            capture_with_registered_layouts,
        )
        from prototypes.opensees_native_force_capture import verify_capture_artifact

        artifact = capture_with_registered_layouts(
            ops,
            ndm=2,
            ndf_per_node=3,
            solver_version="3.8.0.0",
            analysis_result_sha256="3" * 64,
            model_fingerprint_sha256="4" * 64,
            load_case_id="REVERSED-CONNECTIVITY-CANTILEVER",
            units={"force": "N", "length": "m", "moment": "N*m"},
            elements=[{
                "element_tag": 51,
                "element_type": "elasticBeamColumn",
                "response_length": 6,
                "response_layout_id": LAYOUT_ID,
                "local_axes_id": "ELEMENT-I-TO-J-REVERSED-GLOBAL-X-0.1",
            }],
        )

        row = artifact["elements"][0]
        raw = row["raw_response"]
        mapped = row["registered_components"]

        # The free end is element i, despite being globally to the right.
        # The fixed end is element j, despite being globally to the left.
        assert mapped == dict(zip(
            ("N_i", "V_i", "M_i", "N_j", "V_j", "M_j"),
            map(float, raw),
            strict=True,
        ))
        assert abs(mapped["N_i"]) == pytest.approx(0.0, abs=1e-7)
        assert abs(mapped["V_i"]) == pytest.approx(load, rel=1e-9)
        assert abs(mapped["M_i"]) == pytest.approx(0.0, abs=1e-7)
        assert abs(mapped["N_j"]) == pytest.approx(0.0, abs=1e-7)
        assert abs(mapped["V_j"]) == pytest.approx(load, rel=1e-9)
        assert abs(mapped["M_j"]) == pytest.approx(load * length, rel=1e-9)

        ops.reactions()
        fixed_reaction = ops.nodeReaction(2)
        assert abs(fixed_reaction[1]) == pytest.approx(load, rel=1e-9)
        assert abs(fixed_reaction[2]) == pytest.approx(load * length, rel=1e-9)
        assert verify_capture_artifact(artifact)
        assert artifact["interpretation_status"] == "LAYOUT_MAPPED_NOT_ENGINEERING_INTERPRETED"
    finally:
        ops.wipe()
