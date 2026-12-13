import importlib.util
from pathlib import Path

import pytest


MODULE_PATH = (
    Path(__file__).parents[1]
    / "prototypes"
    / "opensees_native_force_capture.py"
)
SPEC = importlib.util.spec_from_file_location("opensees_native_force_capture_live", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_live_openseespy_elastic_beam_column_local_force_capture():
    import openseespy.opensees as ops

    ops.wipe()
    try:
        ops.model("basic", "-ndm", 2, "-ndf", 3)
        ops.node(1, 0.0, 0.0)
        ops.node(2, 2.0, 0.0)
        ops.fix(1, 1, 1, 1)
        ops.geomTransf("Linear", 1)
        ops.element("elasticBeamColumn", 21, 1, 2, 0.01, 200e9, 1.0e-5, 1)
        ops.timeSeries("Linear", 1)
        ops.pattern("Plain", 1, 1)
        ops.load(2, 0.0, -1000.0, 0.0)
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
            analysis_result_sha256="c" * 64,
            model_fingerprint_sha256="d" * 64,
            load_case_id="CANTILEVER-TIP-LOAD",
            units={"force": "N", "length": "m", "moment": "N*m"},
            elements=[{
                "element_tag": 21,
                "element_type": "elasticBeamColumn",
                "response_length": 6,
                "response_layout_id": "OPENSEES-ELASTICBEAMCOLUMN-2D-LOCALFORCE-0.1",
                "local_axes_id": "GLOBAL-X-ALIGNED-LOCAL-X-0.1",
            }],
        )

        raw = artifact["elements"][0]["raw_response"]
        # Cantilever analytical solution: |V| = 1 kN and |M_fixed| = 2 kN*m.
        # This checks the declared [N_i, V_i, M_i, N_j, V_j, M_j] slots
        # by magnitude without asserting OpenSees' sign convention.
        assert raw == pytest.approx([0.0, raw[1], raw[2], 0.0, raw[4], 0.0])
        assert abs(raw[0]) == pytest.approx(0.0, abs=1e-9)
        assert abs(raw[1]) == pytest.approx(1000.0, rel=1e-9)
        assert abs(raw[2]) == pytest.approx(2000.0, rel=1e-9)
        assert abs(raw[3]) == pytest.approx(0.0, abs=1e-9)
        assert abs(raw[4]) == pytest.approx(1000.0, rel=1e-9)
        assert abs(raw[5]) == pytest.approx(0.0, abs=1e-9)
        assert raw[1] == pytest.approx(-raw[4], rel=1e-9)
        assert MODULE.verify_capture_artifact(artifact)
    finally:
        ops.wipe()
