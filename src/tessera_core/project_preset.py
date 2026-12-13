"""Validated project-level villa presets and fail-closed routing hints.

Selectors choose candidate template families only. They do not perform design
checks, establish template scope, or certify engineering outputs.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictStr, field_validator, model_validator


class SlabPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    default_type: Literal["ribbed", "flat", "waffle"]
    default_zone_tags: tuple[StrictStr, ...]
    solid_zone_overrides: tuple[StrictStr, ...]
    in_scope_span_m: tuple[float, float]

    @field_validator("in_scope_span_m")
    @classmethod
    def valid_span_bounds(cls, value):
        lo, hi = value
        if not math.isfinite(lo) or not math.isfinite(hi) or lo <= 0 or lo >= hi:
            raise ValueError("slab span bounds must be finite, positive, and increasing")
        return value

    @field_validator("default_zone_tags")
    @classmethod
    def unique_default_zones(cls, value):
        if not value or any(not zone.strip() for zone in value) or len(set(value)) != len(value):
            raise ValueError("default zone tags must be unique non-empty identifiers")
        return value

    @field_validator("solid_zone_overrides")
    @classmethod
    def unique_nonempty_zones(cls, value):
        if not value or any(not zone.strip() for zone in value) or len(set(value)) != len(value):
            raise ValueError("solid-zone overrides must be unique non-empty identifiers")
        return value


class CombinedFootingPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    enabled: StrictBool
    max_center_spacing_m: float = Field(gt=0)
    min_center_spacing_m: float = Field(gt=0)
    require_same_story_and_soil_zone: StrictBool
    max_axial_ratio_diff: float = Field(ge=0)

    @field_validator("max_center_spacing_m", "min_center_spacing_m", "max_axial_ratio_diff")
    @classmethod
    def finite_footing_bounds(cls, value):
        if not math.isfinite(value):
            raise ValueError("footing rule values must be finite")
        return value

    @model_validator(mode="after")
    def ordered_spacing(self):
        if self.min_center_spacing_m >= self.max_center_spacing_m:
            raise ValueError("minimum footing spacing must be less than maximum spacing")
        if not math.isfinite(self.max_axial_ratio_diff):
            raise ValueError("axial ratio tolerance must be finite")
        return self


class FootingPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    default_type: Literal["isolated"]
    combined_footing_rule: CombinedFootingPolicy


class ColumnGroupingPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    enabled: StrictBool
    group_by_story: StrictBool
    max_dimension_diff_mm: float = Field(ge=0)
    max_rebar_area_diff_pct: float = Field(ge=0)
    max_dcr_delta_after_grouping: float = Field(ge=0)

    @field_validator("max_dimension_diff_mm", "max_rebar_area_diff_pct", "max_dcr_delta_after_grouping")
    @classmethod
    def finite_tolerances(cls, value):
        if not math.isfinite(value):
            raise ValueError("grouping tolerances must be finite")
        return value


class VillaDefaults(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    slab: SlabPolicy
    footings: FootingPolicy
    column_grouping: ColumnGroupingPolicy


class GatingPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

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
    model_config = ConfigDict(extra="forbid", frozen=True)

    non_pass_artifact_status: Literal["DRAFT_UNVERIFIED"]
    eor_sign_off_required_for_final_package_and_exceptions: Literal[True]


class ProjectPreset(BaseModel):
    """Immutable, explicit project policy; ML cannot supply or override it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["ghrs-scale.project-preset.v0.1"]
    preset_id: StrictStr = Field(min_length=1)
    project_type: Literal["residential_villa"]
    code_standard: StrictStr = Field(min_length=1)
    ml_role: Literal["candidate_proposer_only"]
    defaults: VillaDefaults
    gating_and_fallback: GatingPolicy
    governance: GovernancePolicy


class PolicyDisposition(StrEnum):
    ROUTE = "ROUTE"
    ABSTAIN = "ABSTAIN"


@dataclass(frozen=True)
class PolicyDecision:
    disposition: PolicyDisposition
    template_family: str | None
    reasons: tuple[str, ...] = ()


def _finite_nonnegative(value: float) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0


def resolve_slab_family(preset: ProjectPreset, *, zone_tags: tuple[str, ...], span_m: float) -> PolicyDecision:
    if not isinstance(preset, ProjectPreset):
        return PolicyDecision(PolicyDisposition.ABSTAIN, None, ("INVALID_PROJECT_PRESET",))
    if not _finite_nonnegative(span_m) or span_m <= 0:
        return PolicyDecision(PolicyDisposition.ABSTAIN, None, ("INVALID_SPAN",))
    solid_zones = set(preset.defaults.slab.solid_zone_overrides)
    default_zones = set(preset.defaults.slab.default_zone_tags)
    if not zone_tags:
        return PolicyDecision(PolicyDisposition.ABSTAIN, None, ("MISSING_SLAB_ZONE_TAG",))
    if any(not isinstance(tag, str) or not tag for tag in zone_tags) or set(zone_tags) - (solid_zones | default_zones):
        return PolicyDecision(PolicyDisposition.ABSTAIN, None, ("UNKNOWN_OR_INVALID_SLAB_ZONE",))
    if set(zone_tags) & solid_zones:
        # The solid-slab template performs its own span and geometry scope checks.
        return PolicyDecision(PolicyDisposition.ROUTE, "solid", ("EXPLICIT_SOLID_ZONE_OVERRIDE",))
    lo, hi = preset.defaults.slab.in_scope_span_m
    if not lo <= span_m <= hi:
        return PolicyDecision(PolicyDisposition.ABSTAIN, None, ("SLAB_SPAN_OUT_OF_PRESET_RANGE",))
    return PolicyDecision(PolicyDisposition.ROUTE, preset.defaults.slab.default_type, ("PROJECT_SLAB_DEFAULT",))


def resolve_combined_footing(
    preset: ProjectPreset, *, center_spacing_m: float, same_story: bool,
    same_soil_zone: bool, axial_ratio_diff: float, geometry_overlap: bool,
    property_line_conflict: bool,
) -> PolicyDecision:
    if not isinstance(preset, ProjectPreset):
        return PolicyDecision(PolicyDisposition.ABSTAIN, None, ("INVALID_PROJECT_PRESET",))
    if not _finite_nonnegative(center_spacing_m) or not _finite_nonnegative(axial_ratio_diff):
        return PolicyDecision(PolicyDisposition.ABSTAIN, None, ("INVALID_FOOTING_CANDIDATE_INPUT",))
    flags = (same_story, same_soil_zone, geometry_overlap, property_line_conflict)
    if not all(isinstance(flag, bool) for flag in flags):
        return PolicyDecision(PolicyDisposition.ABSTAIN, None, ("INVALID_FOOTING_PREDICATE",))
    rule = preset.defaults.footings.combined_footing_rule
    if geometry_overlap or property_line_conflict:
        return PolicyDecision(PolicyDisposition.ABSTAIN, None, ("FOOTING_OVERLAP_OR_PROPERTY_LINE_CONFLICT",))
    if not rule.enabled or center_spacing_m > rule.max_center_spacing_m:
        return PolicyDecision(PolicyDisposition.ROUTE, "isolated", ("ISOLATED_FOOTING_DEFAULT",))
    if center_spacing_m < rule.min_center_spacing_m:
        return PolicyDecision(PolicyDisposition.ABSTAIN, None, ("FOOTINGS_BELOW_COMBINED_RULE_MIN_SPACING",))
    if rule.require_same_story_and_soil_zone and not (same_story and same_soil_zone):
        return PolicyDecision(PolicyDisposition.ABSTAIN, None, ("COMBINED_FOOTING_STORY_OR_SOIL_MISMATCH",))
    if axial_ratio_diff > rule.max_axial_ratio_diff:
        return PolicyDecision(PolicyDisposition.ABSTAIN, None, ("COMBINED_FOOTING_AXIAL_RATIO_TOLERANCE_EXCEEDED",))
    return PolicyDecision(PolicyDisposition.ROUTE, "combined", ("COMBINED_FOOTING_CANDIDATE",))


def resolve_column_grouping(
    preset: ProjectPreset, *, same_story: bool, dimension_diff_mm: float,
    rebar_area_diff_pct: float, dcr_delta_after_grouping: float,
    grouped_dcr: float, enclosure_slack: float,
) -> PolicyDecision:
    if not isinstance(preset, ProjectPreset):
        return PolicyDecision(PolicyDisposition.ABSTAIN, None, ("INVALID_PROJECT_PRESET",))
    values = (dimension_diff_mm, rebar_area_diff_pct, dcr_delta_after_grouping, grouped_dcr, enclosure_slack)
    if not all(_finite_nonnegative(value) for value in values) or not isinstance(same_story, bool):
        return PolicyDecision(PolicyDisposition.ABSTAIN, None, ("INVALID_GROUPING_EVALUATION",))
    policy = preset.defaults.column_grouping
    if not policy.enabled:
        return PolicyDecision(PolicyDisposition.ROUTE, "individual_column", ("COLUMN_GROUPING_DISABLED",))
    if policy.group_by_story and not same_story:
        return PolicyDecision(PolicyDisposition.ABSTAIN, None, ("COLUMN_GROUP_CROSSES_STORIES",))
    if dimension_diff_mm > policy.max_dimension_diff_mm or rebar_area_diff_pct > policy.max_rebar_area_diff_pct:
        return PolicyDecision(PolicyDisposition.ABSTAIN, None, ("COLUMN_GROUPING_TOLERANCE_EXCEEDED",))
    if dcr_delta_after_grouping > policy.max_dcr_delta_after_grouping:
        return PolicyDecision(PolicyDisposition.ABSTAIN, None, ("COLUMN_GROUPING_DCR_DELTA_EXCEEDED",))
    tau = preset.gating_and_fallback.limit_tau
    if grouped_dcr > tau or enclosure_slack > tau:
        return PolicyDecision(PolicyDisposition.ABSTAIN, None, ("COLUMN_GROUPING_GATE_LIMIT_EXCEEDED",))
    return PolicyDecision(PolicyDisposition.ROUTE, "grouped_column", ("COLUMN_GROUPING_CANDIDATE",))
