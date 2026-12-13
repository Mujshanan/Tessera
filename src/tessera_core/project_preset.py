"""Validated project-level villa policy presets and fail-closed routing hints.

This layer selects candidate template families from explicit project configuration.
It does not perform structural design checks or certify a selected template.
"""
from __future__ import annotations

import math
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictStr, field_validator, model_validator


class ProjectPreset(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    schema_version: Literal["ghrs-scale.project-preset.v0.1"]
    preset_id: StrictStr = Field(min_length=1)
    project_type: Literal["residential_villa"]
    code_standard: StrictStr = Field(min_length=1)
    ml_role: Literal["candidate_proposer_only"]
    defaults: "VillaDefaults"
    gating_and_fallback: "GatingPolicy"
    governance: "GovernancePolicy"


class SlabPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    default_type: Literal["ribbed", "flat", "waffle"]
    solid_zone_overrides: tuple[StrictStr, ...]
    in_scope_span_m: tuple[float, float]

    @field_validator("in_scope_span_m")
    @classmethod
    def valid_span_bounds(cls, value: tuple[float, float]) -> tuple[float, float]:
        lo, hi = value
        if not math.isfinite(lo) or not math.isfinite(hi) or lo <= 0 or lo >= hi:
            raise ValueError("slab span bounds must be finite, positive, and increasing")
        return value

    @field_validator("solid_zone_overrides")
    @classmethod
    def unique_nonempty_zones(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if not value or any(not zone.strip() for zone in value) or len(set(value)) != len(value):
            raise ValueError("solid-zone overrides must be unique non-empty zone identifiers")
        return value


class CombinedFootingPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    enabled: StrictBool
    max_center_spacing_m: float = Field(gt=0)
    min_center_spacing_m: float = Field(gt=0)
    require_same_story_and_soil_zone: StrictBool
    max_axial_ratio_diff: float = Field(ge=0)

    @model_validator(mode="after")
    def ordered_spacing(self):
        if self.min_center_spacing_m >= self.max_center_spacing_m:
            raise ValueError("minimum footing spacing must be less than maximum spacing")
        if not math.isfinite(self.max_axial_ratio_diff):
            raise ValueError("axial ratio tolerance must be finite")
        return self


class FootingPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    default_type: Literal["isolated"]
    combined_footing_rule: CombinedFootingPolicy


class ColumnGroupingPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    enabled: StrictBool
    group_by_story: StrictBool
    max_dimension_diff_mm: float = Field(ge=0)
    max_rebar_area_diff_pct: float = Field(ge=0)
    max_dcr_delta_after_grouping: float = Field(ge=0)

    @field_validator("max_dimension_diff_mm", "max_rebar_area_diff_pct", "max_dcr_delta_after_grouping")
    @classmethod
    def finite_tolerances(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("grouping tolerances must be finite")
        return value


class VillaDefaults(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    slab: SlabPolicy
    footings: FootingPolicy
    column_grouping: ColumnGroupingPolicy


class GatingPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    precedence: tuple[Literal["ABSTAIN", "FAIL", "PASS"], ...]
    limit_tau: float = Field(gt=0)
    on_out_of_scope: Literal["ABSTAIN"]
    on_budget_exhausted: Literal["ABSTAIN"]
    on_grouping_exceeds_tolerance: Literal["ABSTAIN"]
    exclude_abstain_from_retrain_set: Literal[True]

    @field_validator("precedence")
    @classmethod
    def exact_precedence(cls, value):
        if value != ("ABSTAIN", "FAIL", "PASS"):
            raise ValueError("verdict precedence must be ABSTAIN > FAIL > PASS")
        return value

    @field_validator("limit_tau")
    @classmethod
    def finite_tau(cls, value):
        if not math.isfinite(value):
            raise ValueError("limit_tau must be finite")
        return value


class GovernancePolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    non_pass_artifact_status: Literal["DRAFT_UNVERIFIED"]
    eor_sign_off_required_for_final_package_and_exceptions: Literal[True]


# Resolve forward references after all nested contracts are defined.
ProjectPreset.model_rebuild()


class PolicyDisposition(StrEnum):
    ROUTE = "ROUTE"
    ABSTAIN = "ABSTAIN"


@dataclass_placeholder = None
