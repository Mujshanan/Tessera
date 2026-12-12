import pytest
from pydantic import ValidationError
from tessera_core.rc_column_slenderness_units import AxisUnitTaggedInput, Length, normalize_axis_input

def _payload(unit="m", value=3.0):
    return {"axis":"X","frame_classification":"BRACED",
      "unsupported_length":{"value":value,"unit":unit},"effective_length_factor":1.0,
      "radius_of_gyration":{"value":120.0 if unit=="mm" else 0.12,"unit":unit},
      "end_moment_1_kNm":-10.0,"end_moment_2_kNm":20.0,
      "transverse_load_between_supports":False,"source_record_id":"MODEL-X",
      "review_record_id":"REVIEW-X"}

def test_metres_are_explicitly_converted_to_mm():
    value=AxisUnitTaggedInput.model_validate(_payload())
    result=normalize_axis_input(value)
    assert result["unsupported_length_mm"] == 3000.0
    assert result["radius_mm"] == 120.0
    assert result["source_units"]["unsupported_length"] == "m"

def test_millimetres_remain_millimetres():
    result=normalize_axis_input(AxisUnitTaggedInput.model_validate(_payload("mm",3000.0)))
    assert result["unsupported_length_mm"] == 3000.0

def test_unitless_length_is_rejected():
    payload=_payload()
    del payload["unsupported_length"]["unit"]
    with pytest.raises(ValidationError):
        AxisUnitTaggedInput.model_validate(payload)

def test_wrong_unit_dimension_is_rejected():
    payload=_payload()
    payload["unsupported_length"]["unit"]="kN"
    with pytest.raises(ValidationError):
        AxisUnitTaggedInput.model_validate(payload)

def test_zero_m2_is_rejected():
    payload=_payload()
    payload["end_moment_2_kNm"]=0.0
    with pytest.raises(ValidationError, match="M2_ZERO"):
        AxisUnitTaggedInput.model_validate(payload)
