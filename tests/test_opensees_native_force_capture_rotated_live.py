"""Live rotated-member parity check for OpenSeesPy localForce capture."""

import importlib.util
import math
from pathlib import Path

import pytest


MODULE_PATH = (
    Path(__file__).parents[1]
    / "prototypes"
    / "opensees_native_force_capture.py"
)
SPEC = importlib.util.spec_from_file_location(
    "opensees_native_force_capture_rotated_live", MODULE_PATH
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_live_rotated_elastic_beam_column_local_force_and_global_reaction_parity():
    import openseespy.opensees as ops

    length = 2.0
    angle = math.radians(30.0)
    load = 1000.0
    cosine = math.cos(angle)
    sine = math.sin(angle)
    local_x = (cosine, sine)
    local_y = (-sine, cosine)

    ops.wipe()
    try:
        ops.model("basic", "-ndm", 2, "-ndf", 3)
        ops.node(1, 0.0, 0.0)
        ops.node(2, length * cosine, length * sine)
        ops.fix(1, 1, 1, 1)
        ops.geomTransf("Linear", 1)
        ops.element("elasticBeamColumn", 31, 1, 2, 0.01, 200e9, 1.0e-5, 1)
        ops.timeSeries("Linear", 1)
        ops.pattern("Plain", 1, 1)
        # Apply a transverse tip load in the member's local-y direction.
        ops.load(2, -load * sine, load * cosine, 0.0)
        ops.constraints("Transformation")
        ops.numberer("RCM")
        ops.system("BandGeneral")
        ops.test("NormDispIncr", 1e-12, 20)
        ops.algorithm("Linear")
        ops.integrator("LoadControl", 1.0)
        ops.analysis("Static")
        assert ops.analyze(1) == 0

        artifact = MODULE.capture_local_force_responses(
            ops,
            solver_version="3.8.0.0",
            analysis_result_sha256="e" * 64,
            model_fingerprint_sha256="f" * 64,
            load_case_id="ROTATED-CANTILEVER-LOCAL-Y-TIP-LOAD",
            units={"force": "N", "length": "m", "moment": "N*m"},
            elements=[{
                "element_tag": 31,
                "element_type": "elasticBeamColumn",
                "response_length": 6,
                "response_layout_id": "OPENSEES-ELASTICBEAMCOLUMN-2D-LOCALFORCE-0.1",
                "local_axes_id": "GEOMETRY-DERIVED-LOCAL-XY-ROTATED-30DEG-0.1",
            }],
        )
        raw = artifact["elements"][0]["raw_response"]

        # This layout is explicitly scoped to the 2D elasticBeamColumn
        # fixture: [N_i, V_i, M_i, N_j, V_j, M_j].
        assert abs(raw[0]) == pytest.approx(0.0, abs=1e-7)
        assert abs(raw[1]) == pytest.approx(load, rel=1e-9)
        assert abs(raw[2]) == pytest.approx(load * length, rel=1e-9)
        assert abs(raw[3]) == pytest.approx(0.0, abs=1e-7)
        assert abs(raw[4]) == pytest.approx(load, rel=1e-9)
        assert abs(raw[5]) == pytest.approx(0.0, abs=1e-7)
        assert raw[1] == pytest.approx(-raw[4], rel=1e-9)

        # Independently query global support reactions, then project them
        # onto the geometry-derived local axes. This checks the local/global
        # relationship for this one explicitly declared orientation.
        ops.reactions()
        reaction = ops.nodeReaction(1)
        reaction_local_x = reaction[0] * local_x[0] + reaction[1] * local_x[1]
        reaction_local_y = reaction[0] * local_y[0] + reaction[1] * local_y[1]
        assert abs(reaction_local_x) == pytest.approx(0.0, abs=1e-7)
        assert abs(reaction_local_y) == pytest.approx(load, rel=1e-9)
        assert abs(reaction[2]) == pytest.approx(load * length, rel=1e-9)
        assert abs(raw[1]) == pytest.approx(abs(reaction_local_y), rel=1e-9)
        assert abs(raw[2]) == pytest.approx(abs(reaction[2]), rel=1e-9)
        assert MODULE.verify_capture_artifact(artifact)
    finally:
        ops.wipe()
