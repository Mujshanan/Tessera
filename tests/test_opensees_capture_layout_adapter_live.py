"""Live OpenSeesPy checks for registry-backed localForce capture."""

import math

import pytest

from prototypes.opensees_capture_layout_adapter import capture_with_registered_layouts
from prototypes.opensees_native_force_capture import verify_capture_artifact


LAYOUT_ID = "OPENSEES-ELASTICBEAMCOLUMN-2D-LOCALFORCE-0.1"


def _run_cantilever(*, rotated: bool):
    import openseespy.opensees as ops

    length = 2.0
    load = 1000.0
    angle = math.radians(30.0) if rotated else 0.0
    c, s = math.cos(angle), math.sin(angle)
    ops.wipe()
    try:
        ops.model("basic", "-ndm", 2, "-ndf", 3)
        ops.node(1, 0.0, 0.0)
        ops.node(2, length * c, length * s)
        ops.fix(1, 1, 1, 1)
        ops.geomTransf("Linear", 1)
        ops.element("elasticBeamColumn", 41, 1, 2, 0.01, 200e9, 1.0e-5, 1)
        ops.timeSeries("Linear", 1)
        ops.pattern("Plain", 1, 1)
        if rotated:
            ops.load(2, -load * s, load * c, 0.0)
        else:
            ops.load(2, 0.0, -load, 0.0)
        ops.constraints("Transformation")
        ops.numberer("RCM")
        ops.system("BandGeneral")
        ops.test("NormDispIncr", 1e-12, 20)
        ops.algorithm("Linear")
        ops.integrator("LoadControl", 1.0)
        ops.analysis("Static")
        assert ops.analyze(1) == 0

        artifact = capture_with_registered_layouts(
            ops,
            ndm=2,
            ndf_per_node=3,
            solver_version="3.8.0.0",
            analysis_result_sha256="1" * 64,
            model_fingerprint_sha256="2" * 64,
            load_case_id="LIVE-ROTATED" if rotated else "LIVE-ALIGNED",
            units={"force": "N", "length": "m", "moment": "N*m"},
            elements=[{
                "element_tag": 41,
                "element_type": "elasticBeamColumn",
                "response_length": 6,
                "response_layout_id": LAYOUT_ID,
                "local_axes_id": "GEOMETRY-DEFINED-30-DEG" if rotated else "GLOBAL-X-ALIGNED",
            }],
        )
        return artifact
    finally:
        ops.wipe()


@pytest.mark.parametrize("rotated", [False, True], ids=["aligned", "rotated-30deg"])
def test_live_adapter_maps_registered_slots_and_preserves_raw_response(rotated):
    artifact = _run_cantilever(rotated=rotated)
    row = artifact["elements"][0]

    assert artifact["interpretation_status"] == "LAYOUT_MAPPED_NOT_ENGINEERING_INTERPRETED"
    assert row["registered_components"] == dict(zip(
        ("N_i", "V_i", "M_i", "N_j", "V_j", "M_j"),
        row["raw_response"],
        strict=True,
    ))
    assert row["interpretation_scope"]
    assert row["validated_fixtures"]
    assert verify_capture_artifact(artifact)

    # For both explicitly covered cantilever fixtures, the transverse
    # end-shear and fixed-end moment magnitudes are analytically known.
    values = row["registered_components"]
    assert abs(values["N_i"]) == pytest.approx(0.0, abs=1e-7)
    assert abs(values["V_i"]) == pytest.approx(1000.0, rel=1e-9)
    assert abs(values["M_i"]) == pytest.approx(2000.0, rel=1e-9)
    assert abs(values["N_j"]) == pytest.approx(0.0, abs=1e-7)
    assert abs(values["V_j"]) == pytest.approx(1000.0, rel=1e-9)
    assert abs(values["M_j"]) == pytest.approx(0.0, abs=1e-7)
