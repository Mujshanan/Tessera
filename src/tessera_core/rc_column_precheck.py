"""Deterministic input-readiness precheck for CC-001.

This module checks the declared input snapshot and presence of provenance
references. It does not validate the truth/content of referenced documents,
interpret ACI provisions, or establish structural adequacy.
"""
from __future__ import annotations

import math
from typing import Any, Mapping

from pydantic import BaseModel, ConfigDict, Field

from tessera_core.rc_column import RCColumnDesignInput
from tessera_core.rc_column_reference_models import (
    ClauseCheckResult, ClauseVerdictSummary, aggregate_clause_results,
)

PRECHECK_REQUIRED_IDS = (
    "CC001.PRECHECK.INPUT_SCHEMA",
    "CC001.PRECHECK.SECTION_GEOMETRY",
    "CC001.PRECHECK.CODE_BASIS_REFERENCE",
    "CC001.PRECHECK.LOAD_COMBINATION_REFERENCE",
    "CC001.PRECHECK.RESTRAINT_MODEL_REFERENCE",
    "CC001.PRECHECK.EFFECTIVE_HEIGHT_REFERENCE",
    "CC001.PRECHECK.REINFORCEMENT_LAYOUT_REFERENCE",
    "CC001.PRECHECK.COVER_BASIS_REFERENCE",
    "CC001.PRECHECK.CONCRETE_MATERIAL_REFERENCE",
    "CC001.PRECHECK.REINFORCEMENT_MATERIAL_REFERENCE",
    "CC001.PRECHECK.LATERAL_RESTRAINT_DECLARATION",
)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class RCColumnPrecheckEvidence(StrictModel):
    """References required to trace the design inputs to source records.

    A non-empty record ID establishes presence only. It does not authenticate,
    review, or validate the referenced document's contents.
    """

    code_basis_record_id: str | None = Field(default=None, min_length=1)
    load_combination_record_id: str | None = Field(default=None, min_length=1)
    restraint_model_record_id: str | None = Field(default=None, min_length=1)
    effective_height_record_id: str | None = Field(default=None, min_length=1)
    reinforcement_layout_record_id: str | None = Field(default=None, min_length=1)
    cover_basis_record_id: str | None = Field(default=None, min_length=1)
    concrete_material_record_id: str | None = Field(default=None, min_length=1)
    reinforcement_material_record_id: str | None = Field(default=None, min_length=1)


class RCColumnPrecheckResult(StrictModel):
    schema_id: str = "TESSERA-RC-COLUMN-PRECHECK-0.1"
    input_fingerprint: str
    readiness: str
    metrics: dict[str, float | int]
    clause_results: tuple[ClauseCheckResult, ...]
    summary: ClauseVerdictSummary
    scope: str = "INPUT_READINESS_ONLY_NOT_CODE_COMPLIANCE"


def _predicate(
    clause_id: str,
    *,
    passed: bool,
    metric_name: str,
    source_record_id: str | None = None,
    failure_reason: str,
) -> ClauseCheckResult:
    return ClauseCheckResult(
        clause_id=clause_id,
        category="PRECHECK",
        required=True,
        status="PASS" if passed else "ABSTAIN",
        verification_status="VERIFIED",
        reason_code=None if passed else failure_reason,
        metric_name=metric_name,
        source_record_id=source_record_id,
    )


def evaluate_rc_column_precheck(
    design: RCColumnDesignInput | Mapping[str, Any],
    evidence: RCColumnPrecheckEvidence | Mapping[str, Any],
) -> RCColumnPrecheckResult:
    """Check schema, geometry, declarations and source-reference presence.

    Pydantic input validation is intentionally fail-closed: invalid or
    incomplete design payloads raise ValidationError and must be converted by
    the workflow boundary into an ABSTAIN, never treated as a structural FAIL.
    """
    frozen_design = (
        design if isinstance(design, RCColumnDesignInput)
        else RCColumnDesignInput.model_validate(design)
    )
    refs = (
        evidence if isinstance(evidence, RCColumnPrecheckEvidence)
        else RCColumnPrecheckEvidence.model_validate(evidence)
    )

    coordinates = tuple(
        (bar.x_mm, bar.y_mm) for bar in frozen_design.longitudinal_bar_coordinates
    )
    bar_count = len(coordinates)
    bar_area = math.pi * frozen_design.longitudinal_bar_diameter_mm**2 / 4.0
    steel_area = bar_count * bar_area
    gross_area = frozen_design.width_mm * frozen_design.depth_mm
    steel_ratio = steel_area / gross_area

    # Independently restate the geometric cover envelope for this precheck.
    centre_offset = (
        frozen_design.nominal_cover_to_link_outer_face_mm
        + frozen_design.link_diameter_mm
        + frozen_design.longitudinal_bar_diameter_mm / 2.0
    )
    x_limit = frozen_design.width_mm / 2.0 - centre_offset
    y_limit = frozen_design.depth_mm / 2.0 - centre_offset
    geometry_ok = (
        x_limit > 0 and y_limit > 0
        and len(set(coordinates)) == bar_count
        and all(abs(x) <= x_limit and abs(y) <= y_limit for x, y in coordinates)
    )

    rows = [
        _predicate(
            "CC001.PRECHECK.INPUT_SCHEMA", passed=True,
            metric_name="strict_input_schema_valid",
            source_record_id=frozen_design.fingerprint(),
            failure_reason="PRECHECK_INPUT_SCHEMA_INVALID",
        ),
        _predicate(
            "CC001.PRECHECK.SECTION_GEOMETRY", passed=geometry_ok,
            metric_name="reinforcement_centres_inside_cover_envelope",
            source_record_id=frozen_design.fingerprint(),
            failure_reason="PRECHECK_SECTION_GEOMETRY_INVALID",
        ),
    ]

    references = (
        ("CC001.PRECHECK.CODE_BASIS_REFERENCE", refs.code_basis_record_id,
         "code_basis_record_present", "PRECHECK_CODE_BASIS_REFERENCE_MISSING"),
        ("CC001.PRECHECK.LOAD_COMBINATION_REFERENCE", refs.load_combination_record_id,
         "load_combination_record_present", "PRECHECK_LOAD_COMBINATION_REFERENCE_MISSING"),
        ("CC001.PRECHECK.RESTRAINT_MODEL_REFERENCE", refs.restraint_model_record_id,
         "restraint_model_record_present", "PRECHECK_RESTRAINT_MODEL_REFERENCE_MISSING"),
        ("CC001.PRECHECK.EFFECTIVE_HEIGHT_REFERENCE", refs.effective_height_record_id,
         "effective_height_justification_record_present", "PRECHECK_EFFECTIVE_HEIGHT_REFERENCE_MISSING"),
        ("CC001.PRECHECK.REINFORCEMENT_LAYOUT_REFERENCE", refs.reinforcement_layout_record_id,
         "reinforcement_layout_record_present", "PRECHECK_REINFORCEMENT_LAYOUT_REFERENCE_MISSING"),
        ("CC001.PRECHECK.COVER_BASIS_REFERENCE", refs.cover_basis_record_id,
         "cover_basis_record_present", "PRECHECK_COVER_BASIS_REFERENCE_MISSING"),
        ("CC001.PRECHECK.CONCRETE_MATERIAL_REFERENCE", refs.concrete_material_record_id,
         "concrete_material_record_present", "PRECHECK_CONCRETE_MATERIAL_REFERENCE_MISSING"),
        ("CC001.PRECHECK.REINFORCEMENT_MATERIAL_REFERENCE", refs.reinforcement_material_record_id,
         "reinforcement_material_record_present", "PRECHECK_REINFORCEMENT_MATERIAL_REFERENCE_MISSING"),
    )
    for clause_id, record_id, metric, reason in references:
        rows.append(_predicate(
            clause_id, passed=record_id is not None, metric_name=metric,
            source_record_id=record_id, failure_reason=reason,
        ))

    rows.append(_predicate(
        "CC001.PRECHECK.LATERAL_RESTRAINT_DECLARATION",
        passed=frozen_design.all_longitudinal_bars_laterally_restrained,
        metric_name="all_longitudinal_bars_declared_laterally_restrained",
        source_record_id=refs.reinforcement_layout_record_id,
        failure_reason="PRECHECK_LATERAL_RESTRAINT_NOT_ESTABLISHED",
    ))

    summary = aggregate_clause_results(rows, required_clause_ids=PRECHECK_REQUIRED_IDS)
    return RCColumnPrecheckResult(
        input_fingerprint=frozen_design.fingerprint(),
        readiness="READY_FOR_ENGINEERING_CHECKS" if summary.verdict == "PASS" else "BLOCKED",
        metrics={
            "bar_count": bar_count,
            "bar_area_mm2": bar_area,
            "longitudinal_steel_area_mm2": steel_area,
            "gross_section_area_mm2": gross_area,
            "longitudinal_steel_ratio": steel_ratio,
            "reinforcement_x_clearance_limit_mm": x_limit,
            "reinforcement_y_clearance_limit_mm": y_limit,
        },
        clause_results=tuple(rows),
        summary=summary,
    )
