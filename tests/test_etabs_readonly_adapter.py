import copy

import pytest

from tessera_adapters.etabs_readonly import (
    EtabsApiError, EtabsDataError, EtabsReadOnlyAdapter,
)


class FakeEtabsBridge:
    def __init__(self):
        self.calls = []
        self.case = None
        self.fail_open = 0
        self.fail_select = 0

    def open_model(self, path):
        self.calls.append(("open_model", path))
        return self.fail_open

    def get_model_identity(self):
        return {
            "api_version": "ETABSv1-2.x",
            "etabs_version": "22.7.0",
            "model_path": r"C:\Models\frame.edb",
        }

    def get_present_units(self):
        return {"force": "kN", "length": "m", "temperature": "C"}

    def select_output_case(self, case_name):
        self.calls.append(("select_output_case", case_name))
        self.case = case_name
        return self.fail_select

    def get_frame_forces(self, frame_object):
        self.calls.append(("frame_forces", frame_object, self.case))
        return {
            "return_code": 0, "NumberResults": 2,
            "Obj": [frame_object, frame_object],
            "ObjSta": [0.0, 3.0], "Elm": ["E1", "E1"],
            "ElmSta": [0.0, 3.0],
            "LoadCase": [self.case, self.case],
            "StepType": ["", ""], "StepNum": [0.0, 0.0],
            "P": [-10.0, -10.0], "V2": [1.0, -1.0],
            "V3": [0.0, 0.0], "T": [0.0, 0.0],
            "M2": [0.0, 0.0], "M3": [2.0, -2.0],
        }

    def get_base_reactions(self):
        self.calls.append(("base_reactions", self.case))
        return {
            "return_code": 0, "NumberResults": 1,
            "LoadCase": [self.case], "StepType": [""], "StepNum": [0.0],
            "Fx": [0.0], "Fy": [100.0], "Fz": [0.0],
            "Mx": [0.0], "My": [0.0], "Mz": [0.0],
            "gx": [0.0], "gy": [0.0], "gz": [0.0],
        }


def test_read_only_etabs_adapter_extracts_normalized_results_and_provenance():
    bridge = FakeEtabsBridge()
    adapter = EtabsReadOnlyAdapter(bridge)
    identity = adapter.open_model(r"C:\Models\frame.edb")
    assert identity["model_mutated"] is False
    assert identity["present_units"] == {
        "force": "kN", "length": "m", "temperature": "C"
    }

    result = adapter.extract_results(
        frame_objects=["F1"], load_cases=["DEAD", "LIVE"]
    )
    assert result["source"] == "ETABS_CSI_API"
    assert result["model_mutated"] is False
    assert result["analysis_executed"] is False
    assert result["saved_to_source_model"] is False
    assert len(result["frame_results"]) == 2
    assert result["frame_results"][0]["rows"][0]["P"] == -10.0
    assert result["frame_results"][1]["rows"][1]["load_case"] == "LIVE"
    assert [row["load_case"] for row in result["base_reactions"]] == ["DEAD", "LIVE"]
    assert len(result["result_fingerprint"]) == 64
    assert not any(call[0] in {"run_analysis", "save_model", "edit_model"} for call in bridge.calls)


def test_etabs_adapter_rejects_nonzero_api_return_codes():
    bridge = FakeEtabsBridge()
    bridge.fail_open = 5
    adapter = EtabsReadOnlyAdapter(bridge)
    with pytest.raises(EtabsApiError, match="OpenFile"):
        adapter.open_model(r"C:\Models\frame.edb")

    bridge = FakeEtabsBridge()
    adapter = EtabsReadOnlyAdapter(bridge)
    adapter.open_model(r"C:\Models\frame.edb")
    bridge.fail_select = 2
    with pytest.raises(EtabsApiError, match="SelectCase"):
        adapter.extract_results(frame_objects=["F1"], load_cases=["DEAD"])


def test_etabs_adapter_rejects_inconsistent_or_nonfinite_result_arrays():
    bridge = FakeEtabsBridge()
    adapter = EtabsReadOnlyAdapter(bridge)
    adapter.open_model(r"C:\Models\frame.edb")
    bridge.select_output_case("DEAD")
    payload = bridge.get_frame_forces("F1")
    payload["P"] = [-10.0]
    with pytest.raises(EtabsDataError, match="NumberResults"):
        adapter._read_frame_rows("F1", payload)

    payload = bridge.get_frame_forces("F1")
    payload["P"][0] = float("nan")
    with pytest.raises(EtabsDataError, match="finite"):
        adapter._read_frame_rows("F1", payload)


def test_etabs_adapter_requires_open_session_and_unique_requests():
    adapter = EtabsReadOnlyAdapter(FakeEtabsBridge())
    with pytest.raises(EtabsApiError, match="Open"):
        adapter.extract_results(frame_objects=["F1"], load_cases=["DEAD"])
    adapter.open_model(r"C:\Models\frame.edb")
    with pytest.raises(ValueError, match="Duplicate"):
        adapter.extract_results(frame_objects=["F1", "F1"], load_cases=["DEAD"])
