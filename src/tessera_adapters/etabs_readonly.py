"""Read-only ETABS result adapter contract.

This module isolates ETABS API result extraction from Tessera's canonical
engineering workflow. The bridge is deliberately injected: the live CSI
COM/.NET binding must be implemented and smoke-tested on a Windows host with
the matching licensed ETABS installation.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path


class EtabsApiError(RuntimeError):
    pass


class EtabsDataError(ValueError):
    pass


@dataclass(frozen=True)
class EtabsModelIdentity:
    model_path: str
    api_version: str
    etabs_version: str


def _require_success(operation, return_code):
    if isinstance(return_code, bool) or not isinstance(return_code, int):
        raise EtabsApiError(f"{operation}: bridge must return an integer status code")
    if return_code != 0:
        raise EtabsApiError(f"{operation}: ETABS API returned code {return_code}")


def _numeric_array(name, values, expected_length):
    if not isinstance(values, (list, tuple)):
        raise EtabsDataError(f"{name} must be an array")
    if len(values) != expected_length:
        raise EtabsDataError(f"{name} length does not match NumberResults")
    result = []
    for index, value in enumerate(values):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise EtabsDataError(f"{name}[{index}] must be numeric")
        if not math.isfinite(value):
            raise EtabsDataError(f"{name}[{index}] must be finite")
        result.append(float(value))
    return result


def _string_array(name, values, expected_length):
    if not isinstance(values, (list, tuple)):
        raise EtabsDataError(f"{name} must be an array")
    if len(values) != expected_length:
        raise EtabsDataError(f"{name} length does not match NumberResults")
    if any(not isinstance(value, str) for value in values):
        raise EtabsDataError(f"{name} values must be strings")
    return list(values)


def _validate_result_count(value):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise EtabsDataError("NumberResults must be a non-negative integer")
    return value


class EtabsReadOnlyAdapter:
    """Extract analysis results through a narrow, injected ETABS API bridge.

    Required bridge methods:
      - open_model(path) -> integer return code
      - get_model_identity() -> {api_version, etabs_version, model_path}
      - get_present_units() -> {force, length, temperature}
      - select_output_case(case_name) -> integer return code (bridge first clears prior output selections)
      - get_frame_forces(frame_object) -> {return_code, NumberResults, arrays...}
      - get_base_reactions() -> {return_code, NumberResults, arrays...}

    The bridge must not expose or call model-editing, analysis-run, save, or
    design-code mutation methods through this read-only adapter.
    """

    FRAME_FIELDS = (
        "Obj", "ObjSta", "Elm", "ElmSta", "LoadCase", "StepType",
        "StepNum", "P", "V2", "V3", "T", "M2", "M3",
    )
    FRAME_NUMERIC = ("ObjSta", "ElmSta", "StepNum", "P", "V2", "V3", "T", "M2", "M3")
    REACTION_FIELDS = (
        "LoadCase", "StepType", "StepNum", "Fx", "Fy", "Fz",
        "Mx", "My", "Mz", "gx", "gy", "gz",
    )
    REACTION_NUMERIC = ("StepNum", "Fx", "Fy", "Fz", "Mx", "My", "Mz", "gx", "gy", "gz")

    def __init__(self, bridge):
        required = (
            "open_model", "get_model_identity", "get_present_units",
            "select_output_case", "get_frame_forces", "get_base_reactions",
        )
        missing = [name for name in required if not callable(getattr(bridge, name, None))]
        if missing:
            raise TypeError(f"ETABS bridge missing methods: {missing}")
        self.bridge = bridge
        self.identity = None
        self.units = None

    def open_model(self, model_path):
        path = str(Path(model_path))
        _require_success("OpenFile", self.bridge.open_model(path))
        identity = self.bridge.get_model_identity()
        units = self.bridge.get_present_units()
        if not isinstance(identity, dict) or not isinstance(units, dict):
            raise EtabsDataError("ETABS identity and units must be mappings")
        for field in ("api_version", "etabs_version", "model_path"):
            if not isinstance(identity.get(field), str) or not identity[field]:
                raise EtabsDataError(f"Missing ETABS identity field: {field}")
        for field in ("force", "length", "temperature"):
            if not isinstance(units.get(field), str) or not units[field]:
                raise EtabsDataError(f"Missing ETABS unit field: {field}")
        self.identity = EtabsModelIdentity(
            model_path=identity["model_path"],
            api_version=identity["api_version"],
            etabs_version=identity["etabs_version"],
        )
        self.units = {key: units[key] for key in ("force", "length", "temperature")}
        return {
            "model_identity": self.identity.__dict__.copy(),
            "present_units": dict(self.units),
            "model_mutated": False,
        }

    def _require_open(self):
        if self.identity is None or self.units is None:
            raise EtabsApiError("Open an ETABS model before requesting results")

    def _read_frame_rows(self, frame_object, payload):
        if not isinstance(payload, dict):
            raise EtabsDataError("FrameForce bridge response must be a mapping")
        _require_success("FrameForce", payload.get("return_code"))
        n = _validate_result_count(payload.get("NumberResults"))
        arrays = {}
        for name in self.FRAME_FIELDS:
            if name in self.FRAME_NUMERIC:
                arrays[name] = _numeric_array(name, payload.get(name), n)
            else:
                arrays[name] = _string_array(name, payload.get(name), n)
        rows = []
        for i in range(n):
            rows.append({
                "object": arrays["Obj"][i],
                "object_station": arrays["ObjSta"][i],
                "element": arrays["Elm"][i],
                "element_station": arrays["ElmSta"][i],
                "load_case": arrays["LoadCase"][i],
                "step_type": arrays["StepType"][i],
                "step_number": arrays["StepNum"][i],
                "P": arrays["P"][i], "V2": arrays["V2"][i],
                "V3": arrays["V3"][i], "T": arrays["T"][i],
                "M2": arrays["M2"][i], "M3": arrays["M3"][i],
            })
        return {"frame_object": frame_object, "rows": rows}

    def _read_reaction_rows(self, payload):
        if not isinstance(payload, dict):
            raise EtabsDataError("BaseReact bridge response must be a mapping")
        _require_success("BaseReact", payload.get("return_code"))
        n = _validate_result_count(payload.get("NumberResults"))
        arrays = {}
        for name in self.REACTION_FIELDS:
            if name in self.REACTION_NUMERIC:
                arrays[name] = _numeric_array(name, payload.get(name), n)
            else:
                arrays[name] = _string_array(name, payload.get(name), n)
        return [
            {
                "load_case": arrays["LoadCase"][i],
                "step_type": arrays["StepType"][i],
                "step_number": arrays["StepNum"][i],
                "Fx": arrays["Fx"][i], "Fy": arrays["Fy"][i],
                "Fz": arrays["Fz"][i], "Mx": arrays["Mx"][i],
                "My": arrays["My"][i], "Mz": arrays["Mz"][i],
                "global_x": arrays["gx"][i], "global_y": arrays["gy"][i],
                "global_z": arrays["gz"][i],
            }
            for i in range(n)
        ]

    def extract_results(self, *, frame_objects, load_cases):
        self._require_open()
        if not frame_objects or not load_cases:
            raise ValueError("At least one frame object and load case are required")
        if len(set(frame_objects)) != len(frame_objects):
            raise ValueError("Duplicate frame object requested")
        if len(set(load_cases)) != len(load_cases):
            raise ValueError("Duplicate load case requested")

        frame_results = []
        base_reactions = []
        for case_name in load_cases:
            if not isinstance(case_name, str) or not case_name:
                raise ValueError("Load case names must be non-empty strings")
            _require_success(
                f"SelectCase:{case_name}",
                self.bridge.select_output_case(case_name),
            )
            for frame_name in frame_objects:
                if not isinstance(frame_name, str) or not frame_name:
                    raise ValueError("Frame object names must be non-empty strings")
                payload = self.bridge.get_frame_forces(frame_name)
                frame_results.append(self._read_frame_rows(frame_name, payload))
            base_reactions.extend(self._read_reaction_rows(self.bridge.get_base_reactions()))

        output = {
            "schema": "TESSERA-ETABS-RESULTS-0.1",
            "source": "ETABS_CSI_API",
            "model_identity": self.identity.__dict__.copy(),
            "present_units": dict(self.units),
            "selected_load_cases": list(load_cases),
            "frame_results": frame_results,
            "base_reactions": base_reactions,
            "model_mutated": False,
            "result_selection_state_modified": True,
            "analysis_executed": False,
            "saved_to_source_model": False,
        }
        encoded = json.dumps(output, sort_keys=True, separators=(",", ":"), allow_nan=False)
        output["result_fingerprint"] = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
        return output
