from copy import deepcopy

import pytest

from prototypes.opensees_capture_layout_adapter import capture_with_registered_layouts
from prototypes.opensees_continuous_recovery_bridge import (
    NativeRecoveryBridgeAbstain,
    recover_from_opensees_native_capture,
)

LAYOUT_ID = "OPENSEES-ELASTICBEAMCOLUMN-2D-LOCALFORCE-0.1"
MODEL_HASH = "a" * 64
RESULT_HASH = "b" * 64
LOCAL_AXIS = "MEMBER-I-TO-J-LOCAL-XY-0.1"


class FakeOpenSees:
    def eleResponse(self, tag, query):
        assert tag == 41
        assert query == "localForce"
        # Native signs are deliberately not used to create recovery actions.
        return [0.0, -2000.0, 0.0, 0.0, 2000.0, 0.0]


def make_inputs():
    capture = capture_with_registered_layouts(
        FakeOpenSees(),
        ndm=2,
        ndf_per_node=3,
        solver_version="3.8.0.0",
        analysis_result_sha256=RESULT_HASH,
        model_fingerprint_sha256=MODEL_HASH,
        load_case_id="LC-SERVICE-01",
        units={"force": "N", "length": "m", "moment": "N*m"},
        elements=[{
            "element_tag": 41,
            "element_type": "elasticBeamColumn",
            "response_length": 6,
            "response_layout_id": LAYOUT_ID,
            "local_axes_id": LOCAL_AXIS,
        }],
    )
    model = {
        "schema": "TESSERA-ANALYSIS-MODEL-0.1",
        "model_fingerprint_sha256": MODEL_HASH,
        "solver": {"name": "OpenSeesPy", "version": "3.8.0.0"},
        "elements": [{
            "element_tag": 41,
            "element_type": "elasticBeamColumn",
            "member_id": "B-01",
            "node_i": 101,
            "node_j": 102,
        }],
    }
    geometry = {
        "schema": "TESSERA-MEMBER-GEOMETRY-0.1",
        "member_id": "B-01",
        "element_tag": 41,
        "node_i": 101,
        "node_j": 102,
        "coordinate": "ELEMENT_I_TO_J",
        "length_m": 4.0,
        "local_axis_id": LOCAL_AXIS,
    }
    load = {
        "schema": "TESSERA-MEMBER-DISTRIBUTED-LOAD-0.1",
        "member_id": "B-01",
        "element_tag": 41,
        "load_case_id": "LC-SERVICE-01",
        "load_combination_id": "ULS-01",
        "local_axis_id": LOCAL_AXIS,
        "model_fingerprint_sha256": MODEL_HASH,
        "units": {"force": "N", "length": "m", "moment": "N*m"},
        "intervals": [{
            "x_start_m": 0.0,
            "x_end_m": 4.0,
            "q_coefficients_n_per_m": [1000.0],
        }],
    }
    end_actions = {
        "schema": "TESSERA-MEMBER-END-ACTIONS-0.1",
        "member_id": "B-01",
        "element_tag": 41,
        "load_case_id": "LC-SERVICE-01",
        "load_combination_id": "ULS-01",
        "local_axis_id": LOCAL_AXIS,
        "model_fingerprint_sha256": MODEL_HASH,
        "analysis_result_sha256": RESULT_HASH,
        "units": {"force": "N", "length": "m", "moment": "N*m"},
        # Signed values come from separately supplied end-action evidence.
        "start_shear_n": 2000.0,
        "start_moment_nm": 0.0,
        "terminal_shear_n": -2000.0,
        "terminal_moment_nm": 0.0,
    }
    return capture, model, geometry, load, end_actions


def run(inputs=None, **kwargs):
    capture, model, geometry, load, ends = make_inputs() if inputs is None else inputs
    args = {
        "expected_capture_sha256": capture["artifact_sha256"],
        "model_artifact": model,
        "geometry_artifact": geometry,
        "load_artifact": load,
        "end_actions_artifact": ends,
        "member_id": "B-01",
        "element_tag": 41,
    }
    args.update(kwargs)
    return recover_from_opensees_native_capture(capture, **args)


def test_native_capture_load_and_signed_end_actions_recover_continuous_envelope():
    result = run()
    assert result.recovery.status == "ANALYTIC_EQUILIBRIUM_RECOVERY_BOUNDED"
    assert result.recovery.maximum_absolute_moment == pytest.approx(2000.0)
    assert result.recovery.x_at_maximum == pytest.approx(2.0)
    ordinates = result.recovery.f1_1_segment_ordinates(0.0, 4.0)
    assert ordinates.m_quarter_abs == pytest.approx(1500.0)
    assert ordinates.m_midspan_abs == pytest.approx(2000.0)
    assert ordinates.m_three_quarter_abs == pytest.approx(1500.0)
    assert result.reviewer_disposition == "PENDING"
    assert result.engineering_status == "RECOVERY_ONLY_NOT_DESIGN_VERIFIED"
    assert result.sign_mapping_status.startswith("CROSS_CHECKED")


def test_capture_hash_and_internal_integrity_are_both_required():
    inputs = list(make_inputs())
    with pytest.raises(NativeRecoveryBridgeAbstain, match="CAPTURE_DIGEST_MISMATCH"):
        run(inputs, expected_capture_sha256="c" * 64)
    tampered = deepcopy(inputs[0])
    tampered["elements"][0]["raw_response"][1] = -3000.0
    inputs[0] = tampered
    with pytest.raises(NativeRecoveryBridgeAbstain, match="INTEGRITY_FAILED"):
        run(tuple(inputs))


def test_bridge_rejects_unbound_member_or_connectivity():
    inputs = list(make_inputs())
    inputs[2]["node_i"] = 999
    with pytest.raises(NativeRecoveryBridgeAbstain, match="MODEL_NODE_I_MISMATCH"):
        run(tuple(inputs))


def test_bridge_rejects_load_and_end_action_identity_mismatch():
    inputs = list(make_inputs())
    inputs[3]["load_case_id"] = "OTHER-CASE"
    with pytest.raises(NativeRecoveryBridgeAbstain, match="LOAD_LOAD_CASE_ID_MISMATCH"):
        run(tuple(inputs))

    inputs = list(make_inputs())
    inputs[4]["analysis_result_sha256"] = "d" * 64
    with pytest.raises(NativeRecoveryBridgeAbstain, match="END_ACTIONS_ANALYSIS_RESULT_SHA256_MISMATCH"):
        run(tuple(inputs))


def test_bridge_rejects_native_end_action_magnitude_mismatch():
    inputs = list(make_inputs())
    inputs[4]["terminal_moment_nm"] = 100.0
    with pytest.raises(NativeRecoveryBridgeAbstain, match="NATIVE_END_ACTION_MAGNITUDE_MISMATCH:M_j"):
        run(tuple(inputs))


def test_bridge_rejects_incomplete_or_unsupported_load_partition():
    inputs = list(make_inputs())
    inputs[3]["intervals"][0]["x_end_m"] = 3.0
    with pytest.raises(NativeRecoveryBridgeAbstain, match="LOAD_INTERVALS_DO_NOT_COVER_MEMBER"):
        run(tuple(inputs))

    inputs = list(make_inputs())
    inputs[3]["intervals"][0]["q_coefficients_n_per_m"] = [1000.0, 0.0, 0.0]
    with pytest.raises(NativeRecoveryBridgeAbstain, match="LOAD_POLYNOMIAL_DEGREE_UNSUPPORTED"):
        run(tuple(inputs))


def test_bridge_rejects_forcebeamcolumn_and_multiple_elements():
    inputs = list(make_inputs())
    inputs[0]["elements"][0]["element_type"] = "forceBeamColumn"
    from prototypes.opensees_native_force_capture import canonical_sha256
    payload = dict(inputs[0])
    payload.pop("artifact_sha256")
    inputs[0]["artifact_sha256"] = canonical_sha256(payload)
    with pytest.raises(NativeRecoveryBridgeAbstain, match="ELEMENT_FORMULATION_MISMATCH"):
        run(tuple(inputs))

    inputs = list(make_inputs())
    inputs[0]["elements"].append(dict(inputs[0]["elements"][0], element_tag=42))
    payload = dict(inputs[0])
    payload.pop("artifact_sha256")
    inputs[0]["artifact_sha256"] = canonical_sha256(payload)
    with pytest.raises(NativeRecoveryBridgeAbstain, match="EXACTLY_ONE_CAPTURED_ELEMENT"):
        run(tuple(inputs))
