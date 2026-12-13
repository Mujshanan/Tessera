import pytest
from pydantic import ValidationError

from tessera_core.project_preset import (
    ProjectPreset,
    PolicyDisposition,
    resolve_column_grouping,
    resolve_combined_footing,
    resolve_slab_family,
)


PRESET = {
    "schema_version": "ghrs-scale.project-preset.v0.1",
    "preset_id": "ksa_villa_standard_v1",
    "project_type": "residential_villa",
    "code_standard": "ACI 318-25 SI",
    "ml_role": "candidate_proposer_only",
    "defaults": {
        "slab": {
            "default_type": "ribbed",
            "default_zone_tags": ["typical_bay"],
            "solid_zone_overrides": [
                "wet_areas_and_toilets",
                "stair_and_elevator_cores",
                "cantilever_balconies_and_shades",
            ],
            "in_scope_span_m": [3.0, 7.5],
        },
        "footings": {
            "default_type": "isolated",
            "combined_footing_rule": {
                "enabled": True,
                "max_center_spacing_m": 3.2,
                "min_center_spacing_m": 0.6,
                "require_same_story_and_soil_zone": True,
                "max_axial_ratio_diff": 0.35,
            },
        },
        "column_grouping": {
            "enabled": True,
            "group_by_story": True,
            "max_dimension_diff_mm": 50.0,
            "max_rebar_area_diff_pct": 15.0,
            "max_dcr_delta_after_grouping": 0.08,
        },
    },
    "gating_and_fallback": {
        "precedence": ["ABSTAIN", "FAIL", "PASS"],
        "limit_tau": 1.0,
        "on_out_of_scope": "ABSTAIN",
        "on_budget_exhausted": "ABSTAIN",
        "on_grouping_exceeds_tolerance": "ABSTAIN",
        "exclude_abstain_from_retrain_set": True,
    },
    "governance": {
        "non_pass_artifact_status": "DRAFT_UNVERIFIED",
        "eor_sign_off_required_for_final_package_and_exceptions": True,
    },
}


def preset():
    return ProjectPreset.model_validate(PRESET)


def test_typical_slab_uses_explicit_project_default():
    decision = resolve_slab_family(preset(), zone_tags=("typical_bay",), span_m=5.2)
    assert decision.disposition is PolicyDisposition.ROUTE
    assert decision.template_family == "ribbed"


def test_solid_zone_override_routes_to_solid_slab_template():
    decision = resolve_slab_family(preset(), zone_tags=("stair_and_elevator_cores",), span_m=5.2)
    assert decision.disposition is PolicyDisposition.ROUTE
    assert decision.template_family == "solid"


@pytest.mark.parametrize("span", [2.9, 7.6])
def test_slab_outside_span_domain_abstains(span):
    assert resolve_slab_family(preset(), zone_tags=(), span_m=span).disposition is PolicyDisposition.ABSTAIN


def test_unknown_zone_tag_abstains_instead_of_silently_using_default():
    assert resolve_slab_family(preset(), zone_tags=("unclassified_transfer_zone",), span_m=5.2).disposition is PolicyDisposition.ABSTAIN


def test_combined_footing_is_only_a_candidate_when_all_policy_predicates_match():
    decision = resolve_combined_footing(
        preset(), center_spacing_m=2.4, same_story=True, same_soil_zone=True,
        axial_ratio_diff=0.2, geometry_overlap=False, property_line_conflict=False,
    )
    assert decision.disposition is PolicyDisposition.ROUTE
    assert decision.template_family == "combined"


def test_close_footings_with_property_line_conflict_abstain():
    decision = resolve_combined_footing(
        preset(), center_spacing_m=2.4, same_story=True, same_soil_zone=True,
        axial_ratio_diff=0.2, geometry_overlap=False, property_line_conflict=True,
    )
    assert decision.disposition is PolicyDisposition.ABSTAIN


def test_too_close_footings_abstain_instead_of_forcing_combined_rule():
    decision = resolve_combined_footing(
        preset(), center_spacing_m=0.4, same_story=True, same_soil_zone=True,
        axial_ratio_diff=0.2, geometry_overlap=True, property_line_conflict=False,
    )
    assert decision.disposition is PolicyDisposition.ABSTAIN


def test_far_apart_footings_keep_isolated_default():
    decision = resolve_combined_footing(
        preset(), center_spacing_m=4.0, same_story=True, same_soil_zone=True,
        axial_ratio_diff=0.2, geometry_overlap=False, property_line_conflict=False,
    )
    assert decision.disposition is PolicyDisposition.ROUTE
    assert decision.template_family == "isolated"


def test_column_grouping_requires_all_configured_and_post_group_checks():
    decision = resolve_column_grouping(
        preset(), same_story=True, dimension_diff_mm=20.0, rebar_area_diff_pct=8.0,
        dcr_delta_after_grouping=0.04, grouped_dcr=0.91, enclosure_slack=0.95,
    )
    assert decision.disposition is PolicyDisposition.ROUTE
    assert decision.template_family == "grouped_column"


def test_column_grouping_abstains_when_dcr_or_slack_exceeds_tau():
    decision = resolve_column_grouping(
        preset(), same_story=True, dimension_diff_mm=20.0, rebar_area_diff_pct=8.0,
        dcr_delta_after_grouping=0.04, grouped_dcr=1.02, enclosure_slack=0.7,
    )
    assert decision.disposition is PolicyDisposition.ABSTAIN


def test_column_grouping_abstains_when_tolerance_exceeded():
    decision = resolve_column_grouping(
        preset(), same_story=True, dimension_diff_mm=60.0, rebar_area_diff_pct=8.0,
        dcr_delta_after_grouping=0.04, grouped_dcr=0.8, enclosure_slack=0.8,
    )
    assert decision.disposition is PolicyDisposition.ABSTAIN


def test_project_preset_rejects_hidden_or_unknown_fields():
    raw = {**PRESET, "in_scope": True}
    with pytest.raises(ValidationError):
        ProjectPreset.model_validate(raw)


def test_project_preset_rejects_wrong_verdict_precedence():
    raw = {**PRESET, "gating_and_fallback": {**PRESET["gating_and_fallback"], "precedence": ["PASS", "FAIL", "ABSTAIN"]}}
    with pytest.raises(ValidationError):
        ProjectPreset.model_validate(raw)
