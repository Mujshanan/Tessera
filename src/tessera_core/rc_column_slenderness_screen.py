"""ACI 318-25 SI §6.2.5.1 slenderness screening (review-gated).

Implements only the confirmed equation branches and radius alternatives.
The M1/M2 lower clamp and transverse-load special treatment remain unresolved:
affected cases return ABSTAIN rather than guessing. This is not a full stability
analysis or a design certificate.
"""
from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class AxisSlendernessInput(StrictModel):
    axis: Literal["X", "Y"]
    frame_classification: Literal["BRACED", "SWAY"]
    unsupported_length_mm: float = Field(gt=0, allow_inf_nan=False)
    effective_length_factor: float = Field(gt=0, allow_inf_nan=False)
    radius_method: Literal["IG_OVER_AG", "RECTANGULAR_030H", "CIRCULAR_025D"]
    gross_I_mm4: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    gross_A_mm2: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    dimension_in_axis_direction_mm: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    diameter_mm: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    end_moment_1_kNm: float = Field(allow_inf_nan=False)
    end_moment_2_kNm: float = Field(allow_inf_nan=False)
    transverse_load_between_supports: bool
    source_record_id: str = Field(min_length=1)
    review_record_id: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_radius_inputs(self):
        if self.radius_method == "IG_OVER_AG":
            if self.gross_I_mm4 is None or self.gross_A_mm2 is None:
                raise ValueError("SLENDERNESS_GROSS_IG_AND_AG_REQUIRED")
            if self.dimension_in_axis_direction_mm is not None or self.diameter_mm is not None:
                raise ValueError("SLENDERNESS_UNUSED_RADIUS_INPUT")
        elif self.radius_method == "RECTANGULAR_030H":
            if self.dimension_in_axis_direction_mm is None:
                raise ValueError("SLENDERNESS_AXIS_DIMENSION_REQUIRED")
            if self.gross_I_mm4 is not None or self.gross_A_mm2 is not None or self.diameter_mm is not None:
                raise ValueError("SLENDERNESS_UNUSED_RADIUS_INPUT")
        else:
            if self.diameter_mm is None:
                raise ValueError("SLENDERNESS_DIAMETER_REQUIRED")
            if self.gross_I_mm4 is not None or self.gross_A_mm2 is not None or self.dimension_in_axis_direction_mm is not None:
                raise ValueError("SLENDERNESS_UNUSED_RADIUS_INPUT")
        if abs(self.end_moment_2_kNm) == 0:
            raise ValueError("SLENDERNESS_M2_ZERO_REQUIRES_REVIEW")
        if abs(self.end_moment_1_kNm) > abs(self.end_moment_2_kNm):
            raise ValueError("SLENDERNESS_M1_EXCEEDS_M2")
        if self.frame_classification == "SWAY" and self.effective_length_factor < 1.0:
            raise ValueError("SLENDERNESS_SWAY_K_BELOW_ONE")
        return self


class AxisSlendernessResult(StrictModel):
    axis: Literal["X", "Y"]
    status: Literal["SCREENED_NEGLECT", "SECOND_ORDER_REQUIRED", "ABSTAIN"]
    slenderness_ratio: float = Field(ge=0, allow_inf_nan=False)
    radius_of_gyration_mm: float = Field(gt=0, allow_inf_nan=False)
    moment_ratio: float | None
    governing_limit: float | None
    branch: Literal["BRACED", "SWAY"]
    reason_codes: tuple[str, ...]
    scope: Literal["ACI_6_2_5_1_SCREEN_ONLY_NOT_DESIGN_CERTIFICATION"] = (
        "ACI_6_2_5_1_SCREEN_ONLY_NOT_DESIGN_CERTIFICATION"
    )


def _radius(i: AxisSlendernessInput) -> float:
    if i.radius_method == "IG_OVER_AG":
        assert i.gross_I_mm4 is not None and i.gross_A_mm2 is not None
        return math.sqrt(i.gross_I_mm4 / i.gross_A_mm2)
    if i.radius_method == "RECTANGULAR_030H":
        assert i.dimension_in_axis_direction_mm is not None
        return 0.30 * i.dimension_in_axis_direction_mm
    assert i.diameter_mm is not None
    return 0.25 * i.diameter_mm


def evaluate_axis_slenderness(i: AxisSlendernessInput) -> AxisSlendernessResult:
    r = _radius(i)
    ratio = i.effective_length_factor * i.unsupported_length_mm / r
    mratio = i.end_moment_1_kNm / i.end_moment_2_kNm
    if i.transverse_load_between_supports:
        return AxisSlendernessResult(
            axis=i.axis, status="ABSTAIN", slenderness_ratio=ratio,
            radius_of_gyration_mm=r, moment_ratio=mratio, governing_limit=None,
            branch=i.frame_classification,
            reason_codes=("SLENDERNESS_TRANSVERSE_LOAD_RULE_REQUIRES_REVIEW",),
        )
    if i.frame_classification == "SWAY":
        limit = 22.0
    else:
        if mratio < -0.5:
            return AxisSlendernessResult(
                axis=i.axis, status="ABSTAIN", slenderness_ratio=ratio,
                radius_of_gyration_mm=r, moment_ratio=mratio, governing_limit=None,
                branch="BRACED",
                reason_codes=("SLENDERNESS_MOMENT_RATIO_LOWER_BOUND_REQUIRES_REVIEW",),
            )
        limit = min(34.0 + 12.0 * mratio, 40.0)
    status = "SCREENED_NEGLECT" if ratio <= limit else "SECOND_ORDER_REQUIRED"
    return AxisSlendernessResult(
        axis=i.axis, status=status, slenderness_ratio=ratio,
        radius_of_gyration_mm=r, moment_ratio=mratio, governing_limit=limit,
        branch=i.frame_classification, reason_codes=(),
    )


def evaluate_column_slenderness(
    x: AxisSlendernessInput, y: AxisSlendernessInput
) -> tuple[AxisSlendernessResult, AxisSlendernessResult]:
    if x.axis != "X" or y.axis != "Y":
        raise ValueError("SLENDERNESS_AXIS_IDENTITY_MISMATCH")
    return evaluate_axis_slenderness(x), evaluate_axis_slenderness(y)
