import importlib.util
from pathlib import Path

import pytest


MODULE_PATH = (
    Path(__file__).parents[1]
    / "prototypes"
    / "opensees_native_force_capture.py"
)
SPEC = importlib.util.spec_from_file_location("opensees_native_force_capture", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class FakeOpenSees:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def eleResponse(self, tag, query):
        self.calls.append((tag, query))
        return self.responses.get(tag)


def declaration(tag, length=6):
    return {
        "element_tag": tag,
        "element_type": "elasticBeamColumn",
        "response_length": length,
        "response_layout_id": "OPENSEES-ELASTICBEAMCOLUMN-2D-LOCALFORCE-0.1",
        "local_axes_id": "MODEL-LOCAL-AXES-REV-A",
    }


def capture(ops, elements=None):
    return MODULE.capture_local_force_responses(
        ops,
        solver_version="3.8.0.0",
        analysis_result_sha256="a" * 64,
        model_fingerprint_sha256="b" * 64,
        load_case_id="LC-01",
        units={"force": "N", "length": "m", "moment": "N*m"},
        elements=elements or [declaration(11)],
    )


def test_capture_preserves_raw_vector_and_binds_source_identity():
    ops = FakeOpenSees({11: [1, 2, 3, 4, 5, 6]})
    artifact = capture(ops)

    assert artifact["schema"] == MODULE.SCHEMA
    assert artifact["analysis_result_sha256"] == "a" * 64
    assert artifact["model_fingerprint_sha256"] == "b" * 64
    assert artifact["elements"][0]["raw_response"] == [1, 2, 3, 4, 5, 6]
    assert artifact["elements"][0]["response_layout_id"].endswith("0.1")
    assert artifact["interpretation_status"] == "NOT_INTERPRETED"
    assert ops.calls == [(11, "localForce")]
    assert MODULE.verify_capture_artifact(artifact)


def test_capture_is_deterministic_and_sorts_element_tags():
    ops = FakeOpenSees({
        11: [1, 2, 3, 4, 5, 6],
        7: [7, 8, 9, 10, 11, 12],
    })
    elements = [declaration(11), declaration(7)]
    first = capture(ops, elements)
    second = capture(ops, list(reversed(elements)))

    assert first == second
    assert [row["element_tag"] for row in first["elements"]] == [7, 11]


def test_capture_rejects_missing_native_response():
    with pytest.raises(MODULE.ForceCaptureError, match="RESPONSE_UNAVAILABLE"):
        capture(FakeOpenSees({}))


def test_capture_rejects_wrong_response_length():
    with pytest.raises(MODULE.ForceCaptureError, match="LENGTH_MISMATCH"):
        capture(FakeOpenSees({11: [1, 2, 3]}))


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf"), True, "3"])
def test_capture_rejects_nonfinite_or_non_numeric_values(bad):
    with pytest.raises(MODULE.ForceCaptureError):
        capture(FakeOpenSees({11: [1, 2, 3, 4, 5, bad]}))


def test_capture_rejects_duplicate_element_tags():
    with pytest.raises(MODULE.ForceCaptureError, match="DUPLICATE"):
        capture(
            FakeOpenSees({11: [1, 2, 3, 4, 5, 6]}),
            [declaration(11), declaration(11)],
        )


def test_capture_requires_explicit_response_layout_and_local_axes():
    invalid = declaration(11)
    invalid.pop("response_layout_id")
    with pytest.raises(MODULE.ForceCaptureError, match="FIELDS_INVALID"):
        capture(FakeOpenSees({11: [1, 2, 3, 4, 5, 6]}), [invalid])


def test_artifact_integrity_detects_tampering():
    artifact = capture(FakeOpenSees({11: [1, 2, 3, 4, 5, 6]}))
    artifact["elements"][0]["raw_response"][2] = 999.0

    assert not MODULE.verify_capture_artifact(artifact)


def test_capture_rejects_invalid_source_digest_and_missing_units():
    ops = FakeOpenSees({11: [1, 2, 3, 4, 5, 6]})
    with pytest.raises(MODULE.ForceCaptureError, match="SHA-256"):
        MODULE.capture_local_force_responses(
            ops,
            solver_version="3.8.0.0",
            analysis_result_sha256="not-a-digest",
            model_fingerprint_sha256="b" * 64,
            load_case_id="LC-01",
            units={"force": "N"},
            elements=[declaration(11)],
        )
    with pytest.raises(MODULE.ForceCaptureError, match="UNITS_MISSING"):
        MODULE.capture_local_force_responses(
            ops,
            solver_version="3.8.0.0",
            analysis_result_sha256="a" * 64,
            model_fingerprint_sha256="b" * 64,
            load_case_id="LC-01",
            units={},
            elements=[declaration(11)],
        )
