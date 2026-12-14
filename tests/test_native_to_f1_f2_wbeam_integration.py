"""End-to-end native OpenSees capture -> recovery -> F1-1 -> F2 -> verifier.

The accepted evidence dispositions below are TEST-ONLY fixture decisions used
to exercise the numerical path. The production bridge and F1 profile remain
PENDING; this test does not establish source authenticity, design approval,
or a CAL verdict.
"""
import pytest

from prototypes.opensees_capture_layout_adapter import capture_with_registered_layouts
from prototypes.opensees_continuous_recovery_bridge import (
    recover_from_opensees_native_capture,
)
from prototypes.opensees_native_force_capture import canonical_sha256
from tessera_core.continuous_moment_f1_adapter import build_continuous_cb_handoff
from tessera_core.w_beam_f2 import (
    WBeamF2CalculationError,
    calculate_w_beam_f2,
)
from tessera_core.w_beam_f2_contract import WBeamF2Input
from tessera_core.w_beam_f2_verifier import verify_w_beam_f2

INCH = 0.0254
KSI_PA = 6_894_757.293168


def _source(disposition, description, digest):
    return {
        "source_sha256": digest,
        "description": description,
        "reviewer_disposition": disposition,
    }


def test_live_native_capture_to_recovery_f1_f2_and_independent_verification():
    import openseespy.opensees as ops

    length = 4.0
    w = 1000.0
    tag = 881
    member = "W18X50-E2E-01"
    load_case = "LC-W18X50-UDL"
    combo = "ULS-W18X50-UDL"
    axis = "GLOBAL-X-ALIGNED-LOCAL-XY-0.1"
    units = {"force": "N", "length": "m", "moment": "N*m"}

    ops.wipe()
    try:
        ops.model("basic", "-ndm", 2, "-ndf", 3)
        ops.node(801, 0.0, 0.0)
        ops.node(802, length, 0.0)
        ops.fix(801, 1, 1, 0)
        ops.fix(802, 0, 1, 0)
        ops.geomTransf("Linear", 1)
        # Elastic line stiffness is an analysis fixture, not a section catalog
        # claim. W18x50 F2 properties are separately test-fixture inputs below.
        ops.element("elasticBeamColumn", tag, 801, 802, 0.01, 200e9, 1.0e-5, 1)
        ops.timeSeries("Linear", 1)
        ops.pattern("Plain", 1, 1)
        ops.eleLoad("-ele", tag, "-type", "-beamUniform", -w)
        ops.constraints("Transformation")
        ops.numberer("RCM")
        ops.system("BandGeneral")
        ops.test("NormDispIncr", 1e-12, 30)
        ops.algorithm("Linear")
        ops.integrator("LoadControl", 1.0)
        ops.analysis("Static")
        assert ops.analyze(1) == 0

        ops.reactions()
        ri = list(map(float, ops.nodeReaction(801)))
        rj = list(map(float, ops.nodeReaction(802)))
        assert ri[1] == pytest.approx(w * length / 2.0, rel=1e-8)
        assert rj[1] == pytest.approx(w * length / 2.0, rel=1e-8)

        native = list(map(float, ops.eleResponse(tag, "localForce")))
        model_payload = {
            "schema": "TESSERA-ANALYSIS-MODEL-0.1",
            "solver": {"name": "OpenSeesPy", "version": "3.8.0.0"},
            "elements": [{
                "element_tag": tag, "element_type": "elasticBeamColumn",
                "member_id": member, "node_i": 801, "node_j": 802,
            }],
        }
        model_hash = canonical_sha256(model_payload)
        model_artifact = {**model_payload, "model_fingerprint_sha256": model_hash}
        result_hash = canonical_sha256({
            "local_force": native, "reaction_i": ri, "reaction_j": rj,
            "disp_i": list(map(float, ops.nodeDisp(801))),
            "disp_j": list(map(float, ops.nodeDisp(802))),
        })
        capture = capture_with_registered_layouts(
            ops, ndm=2, ndf_per_node=3, solver_version="3.8.0.0",
            analysis_result_sha256=result_hash,
            model_fingerprint_sha256=model_hash, load_case_id=load_case,
            units=units,
            elements=[{
                "element_tag": tag, "element_type": "elasticBeamColumn",
                "response_length": 6,
                "response_layout_id": "OPENSEES-ELASTICBEAMCOLUMN-2D-LOCALFORCE-0.1",
                "local_axes_id": axis,
            }],
        )
        geometry = {
            "schema": "TESSERA-MEMBER-GEOMETRY-0.1", "member_id": member,
            "element_tag": tag, "node_i": 801, "node_j": 802,
            "coordinate": "ELEMENT_I_TO_J", "length_m": length,
            "local_axis_id": axis,
        }
        load = {
            "schema": "TESSERA-MEMBER-DISTRIBUTED-LOAD-0.1",
            "member_id": member, "element_tag": tag, "load_case_id": load_case,
            "load_combination_id": combo, "local_axis_id": axis,
            "model_fingerprint_sha256": model_hash, "units": units,
            "intervals": [{
                "x_start_m": 0.0, "x_end_m": length,
                "q_coefficients_n_per_m": [w],
            }],
        }
        end_actions = {
            "schema": "TESSERA-MEMBER-END-ACTIONS-0.1",
            "member_id": member, "element_tag": tag, "load_case_id": load_case,
            "load_combination_id": combo, "local_axis_id": axis,
            "model_fingerprint_sha256": model_hash,
            "analysis_result_sha256": result_hash, "units": units,
            "start_shear_n": ri[1], "start_moment_nm": 0.0,
            "terminal_shear_n": -rj[1], "terminal_moment_nm": 0.0,
        }
        bridged = recover_from_opensees_native_capture(
            capture, expected_capture_sha256=capture["artifact_sha256"],
            model_artifact=model_artifact, geometry_artifact=geometry,
            load_artifact=load, end_actions_artifact=end_actions,
            member_id=member, element_tag=tag,
        )
        recovery = bridged.recovery
        assert bridged.reviewer_disposition == "PENDING"
        assert bridged.engineering_status == "RECOVERY_ONLY_NOT_DESIGN_VERIFIED"
        assert recovery.maximum_absolute_moment == pytest.approx(w * length**2 / 8.0)
        assert recovery.x_at_maximum == pytest.approx(length / 2.0)

        from tessera_core.w_beam_f2_contract import AnalysisIdentity
        identity = AnalysisIdentity(
            solver="OpenSeesPy", solver_version="3.8.0.0",
            model_fingerprint_sha256=model_hash, result_sha256=result_hash,
            load_combination_id=combo,
        )
        handoff = build_continuous_cb_handoff(
            recovery, analysis_identity=identity, member_id=member,
            segment_id=f"{member}-U1", segment_start_m=0.0,
            segment_end_m=length, expected_local_axis_id=axis,
            expected_units="N,m",
        )
        assert handoff.profile_evidence.reviewer_disposition == "PENDING"
        assert handoff.cb_evidence.m_max_abs_nm == pytest.approx(2000.0)
        assert handoff.cb_evidence.m_quarter_abs_nm == pytest.approx(1500.0)
        assert handoff.cb_evidence.m_midspan_abs_nm == pytest.approx(2000.0)
        assert handoff.cb_evidence.m_three_quarter_abs_nm == pytest.approx(1500.0)

        # The PENDING profile is correctly blocked. The accepted copies below
        # are explicit synthetic test fixture decisions, not live approval.
        test_accepted_profile = handoff.profile_evidence.model_copy(
            update={"reviewer_disposition": "ACCEPTED"}
        )
        test_accepted_cb_source = _source(
            "ACCEPTED", "TEST-ONLY: accepted synthetic OpenSees profile fixture",
            handoff.profile_sha256,
        )
        section_source = _source(
            "ACCEPTED", "TEST-ONLY: provisional W18x50 properties fixture",
            "a" * 64,
        )
        material_source = _source(
            "ACCEPTED", "TEST-ONLY: ASTM A992 Fy fixture", "b" * 64,
        )
        restraint_source = _source(
            "ACCEPTED", "TEST-ONLY: declared single-segment restraint fixture",
            "c" * 64,
        )
        payload = {
            "template_id": "w_beam_aisc360_f2", "template_version": "0.1.0",
            "code_edition": "AISC 360-22", "project_id": "E2E-SYNTHETIC",
            "revision_id": "R0", "run_id": "NATIVE-F1-F2-001",
            "member_id": member, "section_id": "W18X50",
            "section_catalog_record_id": "TEST-ONLY-W18X50",
            "catalog_manifest_sha256": "d" * 64,
            "material_id": "A992", "material_standard": "ASTM A992/A992M",
            "material_grade": "50", "fy_pa": 50 * KSI_PA,
            "elastic_modulus_pa": 29000 * KSI_PA,
            "material_evidence": material_source,
            "section_properties": {
                "shape_family": "W", "manufacturing_process": "ROLLED",
                "symmetry": "DOUBLY_SYMMETRIC", "is_modified": False,
                "bf_m": 7.50 * INCH, "tf_m": 0.570 * INCH,
                "tw_m": 0.355 * INCH, "d_m": 18.0 * INCH,
                "kdes_m": 0.972 * INCH, "ho_m": 17.4 * INCH,
                "Zx_m3": 101.0 * INCH**3, "Sx_m3": 88.9 * INCH**3,
                "ry_m": 1.65 * INCH, "Iy_m4": 40.1 * INCH**4,
                "Cw_m6": 3040.0 * INCH**6, "J_m4": 1.24 * INCH**4,
                "evidence": section_source,
            },
            "design_method": "LRFD", "bending_axis": "major_x",
            "unbraced_length_m": length,
            "cb_moment_diagram": handoff.cb_evidence.model_dump(mode="python"),
            "mu_nm": recovery.maximum_absolute_moment, "ma_nm": None,
            "moment_diagram_evidence": test_accepted_cb_source,
            "restraint_evidence": restraint_source,
            "analysis_identity": identity.model_dump(mode="python"),
        }
        value = WBeamF2Input.model_validate(payload)
        result = calculate_w_beam_f2(value)
        independent = verify_w_beam_f2(value, result.as_dict())
        assert independent["independent_calculation_agrees"] is True
        assert result.cb == pytest.approx(handoff.cb_evidence.cb_factor)
        assert result.required_moment_nm == pytest.approx(
            recovery.maximum_absolute_moment
        )
        assert independent["engineering_approval"] == "NOT_PROVIDED"
        assert independent["cal_disposition"] == "NOT_ISSUED_BY_THIS_VERIFIER"

        # Re-run with the actual PENDING source evidence: fail closed before F2.
        blocked_payload = dict(payload)
        blocked_payload["moment_diagram_evidence"] = handoff.profile_evidence.model_dump()
        blocked_payload["section_properties"] = dict(payload["section_properties"])
        blocked_payload["section_properties"]["evidence"] = section_source
        blocked = WBeamF2Input.model_validate(blocked_payload)
        with pytest.raises(WBeamF2CalculationError, match="REQUIRED_EVIDENCE_NOT_ACCEPTED"):
            calculate_w_beam_f2(blocked)
    finally:
        ops.wipe()
