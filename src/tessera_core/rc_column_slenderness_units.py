"""Unit-tagged SI boundary adapter for §6.2.5.1 inputs."""
from __future__ import annotations
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

class Length(StrictModel):
    value: float = Field(gt=0, allow_inf_nan=False)
    unit: Literal["mm", "m"]
    def to_mm(self) -> float:
        return self.value if self.unit == "mm" else self.value * 1000.0

class AxisUnitTaggedInput(StrictModel):
    axis: Literal["X", "Y"]
    frame_classification: Literal["BRACED", "SWAY"]
    unsupported_length: Length
    effective_length_factor: float = Field(gt=0, allow_inf_nan=False)
    radius_of_gyration: Length
    end_moment_1_kNm: float = Field(allow_inf_nan=False)
    end_moment_2_kNm: float = Field(allow_inf_nan=False)
    transverse_load_between_supports: bool
    source_record_id: str = Field(min_length=1)
    review_record_id: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_moments_and_k(self):
        if self.end_moment_2_kNm == 0:
            raise ValueError("SLENDERNESS_M2_ZERO_REQUIRES_REVIEW")
        if abs(self.end_moment_1_kNm) > abs(self.end_moment_2_kNm):
            raise ValueError("SLENDERNESS_M1_EXCEEDS_M2")
        if self.frame_classification == "SWAY" and self.effective_length_factor < 1:
            raise ValueError("SLENDERNESS_SWAY_K_BELOW_ONE")
        return self

def normalize_axis_input(value: AxisUnitTaggedInput) -> dict:
    """Convert tagged lengths to canonical mm; never infer units from magnitude."""
    return {
        "axis": value.axis,
        "frame_classification": value.frame_classification,
        "unsupported_length_mm": value.unsupported_length.to_mm(),
        "effective_length_factor": value.effective_length_factor,
        "radius_mm": value.radius_of_gyration.to_mm(),
        "end_moment_1_kNm": value.end_moment_1_kNm,
        "end_moment_2_kNm": value.end_moment_2_kNm,
        "transverse_load_between_supports": value.transverse_load_between_supports,
        "source_record_id": value.source_record_id,
        "review_record_id": value.review_record_id,
        "source_units": {
            "unsupported_length": value.unsupported_length.unit,
            "radius_of_gyration": value.radius_of_gyration.unit,
        },
        "canonical_units": {"length": "mm", "moment": "kN*m"},
    }
