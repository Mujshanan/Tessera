import pytest


def test_live_forcebeamcolumn_section_forces_under_uniform_load():
    """Check forceBeamColumn section responses at known Lobatto points.

    A single 4 m cantilever carries a 1 kN/m transverse uniform load.
    The exact elastic moment field is |M(x)| = w (L-x)^2 / 2.
    Five-point Lobatto places section 1 at x=0, section 3 at x=L/2,
    and section 5 at x=L.
    """
    import openseespy.opensees as ops

    ops.wipe()
    try:
        ops.model("basic", "-ndm", 2, "-ndf", 3)
        ops.node(1, 0.0, 0.0)
        ops.node(2, 4.0, 0.0)
        ops.fix(1, 1, 1, 1)
        ops.geomTransf("Linear", 1)

        ops.section("Elastic", 1, 200e9, 0.01, 1.0e-5)
        ops.beamIntegration("Lobatto", 1, 1, 5)
        ops.element("forceBeamColumn", 21, 1, 2, 1, 1)

        ops.timeSeries("Linear", 1)
        ops.pattern("Plain", 1, 1)
        ops.eleLoad("-ele", 21, "-type", "-beamUniform", -1000.0)

        ops.constraints("Transformation")
        ops.numberer("RCM")
        ops.system("BandGeneral")
        ops.test("NormDispIncr", 1e-12, 30)
        ops.algorithm("Linear")
        ops.integrator("LoadControl", 1.0)
        ops.analysis("Static")
        assert ops.analyze(1) == 0

        points = ops.eleResponse(21, "integrationPoints")
        assert points is not None
        assert len(points) == 5

        root = ops.eleResponse(21, "section", 1, "force")
        mid = ops.eleResponse(21, "section", 3, "force")
        tip = ops.eleResponse(21, "section", 5, "force")

        # A 2D Elastic section returns [P, Mz].
        assert len(root) == len(mid) == len(tip) == 2
        assert abs(root[0]) == pytest.approx(0.0, abs=1e-7)
        assert abs(mid[0]) == pytest.approx(0.0, abs=1e-7)
        assert abs(tip[0]) == pytest.approx(0.0, abs=1e-7)
        assert abs(root[1]) == pytest.approx(8000.0, rel=1e-8)
        assert abs(mid[1]) == pytest.approx(2000.0, rel=1e-8)
        assert abs(tip[1]) == pytest.approx(0.0, abs=1e-7)
    finally:
        ops.wipe()
