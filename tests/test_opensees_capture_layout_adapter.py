import importlib.util
from pathlib import Path

import pytest

from prototypes.opensees_capture_layout_adapter import (
    capture_with_registered_layouts,
)
from prototypes.opensees_native_force_capture import ForceCaptureError, verify_capture_artifact


class FakeOpenSees:
    def __init__(self, responses):
        self.responses = responses

    def eleResponse(self, tag, query):
        assert query == "localForce"
        return self.responses.get(tag)


def declaration(tag=11, layout_id="OPENSEES-ELASTICBEAMCOLUMN-2D-LOCALFORCE-0.1"):
    return {
        "element_tag": tag,
        "element_type": "elasticBeamColumn",
        "response_length": 6,
        "response_layout_id": layout_id,
        "local_axes_id": "MODEL-LOCAL-AXES-REV-A",
    }


def capture(*, element=None, ndm=2, ndf=3):
    return capture_with_registered_layouts(
        FakeOpenSees({11: [-1, 2, -3, 4, -5, 6]}),
        ndm=ndm,
        ndf_per_node=ndf,
        solver_version="3.8.0.0",
        analysis_result_sha256="a" * 64,
        model_fingerprint_sha256="b" * 64,
        load_case_id="LC-01",
        units={"force": "N", "length": "m", "moment": "N*m"},
        elements=[element or declaration()],
    )


def test_adapter_maps_registered_slots_without_changing_raw_vector():
    artifact = capture()
    row = artifact["elements"][0]

    assert row["raw_response"] == [-1, 2, -3, 4, -5, 6]
    assert row["registered_components"] == {
        "N_i": -1.0, "V_i": 2.0, "M_i": -3.0,
        "N_j": 4.0, "V_j": -5.0, "M_j": 6.0,
    }
    assert artifact["interpretation_status"] == "LAYOUT_MAPPED_NOT_ENGINEERING_INTERPRETED"
    assert verify_capture_artifact(artifact)


@pytest.mark.parametrize(
    ("layout_id", "ndm", "ndf"),
    [
        ("UNKNOWN-LAYOUT", 2, 3),
        ("OPENSEES-ELASTICBEAMCOLUMN-2D-LOCALFORCE-0.1", 3, 6),
        ("OPENSEES-ELASTICBEAMCOLUMN-2D-LOCALFORCE-0.1", 2, 6),
    ],
)
def test_adapter_abstains_on_unsupported_or_mismatched_layout(layout_id, ndm, ndf):
    with pytest.raises(ForceCaptureError, match="RESPONSE_LAYOUT_REJECTED"):
        capture(element=declaration(layout_id=layout_id), ndm=ndm, ndf=ndf)
