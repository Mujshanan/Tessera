"""Strict input contract for the bounded AISC 360-22 W-beam F2 template.

This module validates data shape and provenance only. It does not calculate
section classification, AISC resistance, demand, or a design verdict.
"""
from __future__ import annotations

from hashlib import sha256
import json
import math
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class StrictContractModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        strict=True,
        str_strip_whitespace=True,
    )


class AnalysisIdentity(StrictContractModel):
    solver: str = Field(min_length=1)
    solver_version: str = Field(min_length=1)
    model_fingerprint_sha256: str
    result_sha256: str
    load_combination_id: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_hashes(self) -> "AnalysisIdentity":
        for name in ("model_fingerprint_sha256", "result_sha256"):
            if not _SHA256_RE.fullmatch(getattr(self, name)):
                raise ValueError(f"{name.upper()}_MUST_BE_LOWERCASE_SHA256")
        return self


class SourceEvidence(StrictContractModel):
    source_sha256: str
    description: str = Field(min_length=1)
    reviewer_disposition: Literal["ACCEPTED", "PENDING", "REJECTED"]

    @model_validator(mode="after")
    def validate_hash(self) -> "SourceEvidence":
        if not _SHA256_RE.fullmatch(self.source_sha256):
            raise ValueError("SOURCE_SHA256_MUST_BE_LOWERCASE_SHA256")
        return self


class CbMomentDiagramEvidence(StrictContractModel):
    """F1-1 inputs sampled from one identified unbraced-segment moment diagram.

    Ordinates are absolute moment magnitudes in N*m at the quarter, midpoint,
    and three-quarter stations. m_max_abs_nm is the maximum absolute moment
    over the entire segment, not merely the maximum of those three samples.
    This contract binds the claimed ordinates to an analysis result hash; a
    downstream verifier must independently inspect/recompute the diagram.
    """

    segment_id: str = Field(min_length=1)
    source_result_sha256: str
    unbraced_segment_start_m: float = Field(ge=0, allow_inf_nan=False)
    unbraced_segment_end_m: float = Field(gt=0, allow_inf_nan=False)
    m_max_abs_nm: float = Field(ge=0, allow_inf_nan=False)
    m_quarter_abs_nm: float = Field(ge=0, allow_inf_nan=False)
    m_midspan_abs_nm: float = Field(ge=0, allow_inf_nan=False)
    m_three_quarter_abs_nm: float = Field(ge=0, allow_inf_nan=False)
    derivation_method: Literal["AISC_F1_1_FROM_ANALYSIS_MOMENT_DIAGRAM"]

    @model_validator(mode="after")
    def validate_segment_and_ordinates(self) -> "CbMomentDiagramEvidence":
        if not _SHA256_RE.fullmatch(self.source_result_sha256):
            raise ValueError("CB_SOURCE_RESULT_SHA256_MUST_BE_LOWERCASE_SHA256")
        if self.unbraced_segment_end_m <= self.unbraced_segment_start_m:
            raise ValueError("CB_UNBRACED_SEGMENT_LENGTH_MUST_BE_POSITIVE")
        ordinates = (
            self.m_quarter_abs_nm,
            self.m_midspan_abs_nm,
            self.m_three_quarter_abs_nm,
        )
        if self.m_max_abs_nm < max(ordinates):
            raise ValueError("CB_MMAX_MUST_ENCLOSE_ALL_SAMPLED_ORDINATES")
        denominator = (
            2.5 * self.m_max_abs_nm
            + 3.0 * self.m_quarter_abs_nm
            + 4.0 * self.m_midspan_abs_nm
            + 3.0 * self.m_three_quarter_abs_nm
        )
        if denominator <= 0:
            raise ValueError("CB_F1_1_UNDEFINED_FOR_ZERO_MOMENT_DIAGRAM")
        return self

    @property
    def cb_factor(self) -> float:
        """Return the F1-1 factor from validated absolute ordinates."""
        denominator = (
            2.5 * self.m_max_abs_nm
            + 3.0 * self.m_quarter_abs_nm
            + 4.0 * self.m_midspan_abs_nm
            + 3.0 * self.m_three_quarter_abs_nm
        )
        return 12.5 * self.m_max_abs_nm / denominator


class WSectionProperties(StrictContractModel):
    """SI section properties required by the bounded rolled-W F2 calculation."""

    shape_family: Literal["W"]
    manufacturing_process: Literal["ROLLED"]
    symmetry: Literal["DOUBLY_SYMMETRIC"]
    is_modified: Literal[False]
    d_m: float = Field(gt=0, allow_inf_nan=False)
    bf_m: float = Field(gt=0, allow_inf_nan=False)
    tf_m: float = Field(gt=0, allow_inf_nan=False)
    tw_m: float = Field(gt=0, allow_inf_nan=False)
    kdes_m: float = Field(gt=0, allow_inf_nan=False)
    ho_m: float = Field(gt=0, allow_inf_nan=False)
    Zx_m3: float = Field(gt=0, allow_inf_nan=False)
    Sx_m3: float = Field(gt=0, allow_inf_nan=False)
    ry_m: float = Field(gt=0, allow_inf_nan=False)
    Iy_m4: float = Field(gt=0, allow_inf_nan=False)
    Cw_m6: float = Field(gt=0, allow_inf_nan=False)
    J_m4: float = Field(gt=0, allow_inf_nan=False)
    evidence: SourceEvidence

    @model_validator(mode="after")
    def validate_rolled_w_dimensions(self) -> "WSectionProperties":
        if 2.0 * self.kdes_m >= self.d_m:
            raise ValueError("KDES_MUST_BE_LESS_THAN_HALF_DEPTH")
        if self.Zx_m3 < self.Sx_m3:
            raise ValueError("PLASTIC_MODULUS_MUST_NOT_BE_LESS_THAN_ELASTIC_MODULUS")
        if not math.isclose(
            self.ho_m,
            self.d_m - self.tf_m,
            rel_tol=5e-3,
            abs_tol=1e-9,
        ):
            raise ValueError("HO_MUST_MATCH_FLANGE_CENTROID_GEOMETRY")
        return self

    @property
    def h_b4_m(self) -> float:
        """Rolled-W clear web slenderness dimension: d - 2*kdes."""
        return self.d_m - 2.0 * self.kdes_m


class WBeamF2Input(StrictContractModel):
    """Versioned SI-only input; applicability remains a separate engineering gate."""

    template_id: Literal["w_beam_aisc360_f2"]
    template_version: Literal["0.1.0"]
    code_edition: Literal["AISC 360-22"]

    project_id: str = Field(min_length=1)
    revision_id: str = Field(min_length=1)
    run_id: str = Field(min_length=1)
    member_id: str = Field(min_length=1)

    section_id: str = Field(min_length=1)
    section_catalog_record_id: str = Field(min_length=1)
    catalog_manifest_sha256: str

    material_id: str = Field(min_length=1)
    material_standard: str = Field(min_length=1)
    material_grade: str = Field(min_length=1)
    fy_pa: float = Field(gt=0, allow_inf_nan=False)
    elastic_modulus_pa: float = Field(gt=0, allow_inf_nan=False)
    material_evidence: SourceEvidence
    section_properties: WSectionProperties

    design_method: Literal["LRFD", "ASD"]
    bending_axis: Literal["major_x"]
    unbraced_length_m: float = Field(gt=0, allow_inf_nan=False)
    cb_moment_diagram: CbMomentDiagramEvidence | None = None

    # Exactly one demand is supplied, matching the explicitly selected method.
    # Zero is valid; None means the method-specific demand was not supplied.
    mu_nm: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    ma_nm: float | None = Field(default=None, ge=0, allow_inf_nan=False)

    moment_diagram_evidence: SourceEvidence
    restraint_evidence: SourceEvidence
    analysis_identity: AnalysisIdentity

    @model_validator(mode="after")
    def validate_cross_field_contract(self) -> "WBeamF2Input":
        if not _SHA256_RE.fullmatch(self.catalog_manifest_sha256):
            raise ValueError("CATALOG_MANIFEST_SHA256_MUST_BE_LOWERCASE_SHA256")
        if self.cb_moment_diagram is not None:
            if self.cb_moment_diagram.source_result_sha256 != self.analysis_identity.result_sha256:
                raise ValueError("CB_DIAGRAM_HASH_MUST_MATCH_ANALYSIS_RESULT_HASH")
            cb_segment_length = (
                self.cb_moment_diagram.unbraced_segment_end_m
                - self.cb_moment_diagram.unbraced_segment_start_m
            )
            if not math.isclose(
                cb_segment_length,
                self.unbraced_length_m,
                rel_tol=1e-9,
                abs_tol=1e-12,
            ):
                raise ValueError("CB_SEGMENT_LENGTH_MUST_MATCH_UNBRACED_LENGTH")
        if self.design_method == "LRFD":
            if self.mu_nm is None or self.ma_nm is not None:
                raise ValueError("LRFD_REQUIRES_MU_AND_FORBIDS_MA")
        elif self.ma_nm is None or self.mu_nm is not None:
            raise ValueError("ASD_REQUIRES_MA_AND_FORBIDS_MU")
        segment_demand = self.mu_nm if self.design_method == "LRFD" else self.ma_nm
        if segment_demand == 0.0:
            if self.cb_moment_diagram is not None:
                raise ValueError("ZERO_DEMAND_MUST_NOT_CARRY_Cb_DIAGRAM")
        else:
            if self.cb_moment_diagram is None:
                raise ValueError("NONZERO_DEMAND_REQUIRES_Cb_DIAGRAM")
            if not math.isclose(
                segment_demand,
                self.cb_moment_diagram.m_max_abs_nm,
                rel_tol=1e-6,
                abs_tol=1e-9,
            ):
                raise ValueError("SEGMENT_DEMAND_MUST_MATCH_MOMENT_DIAGRAM_MAXIMUM")
        return self


def canonical_input_sha256(value: WBeamF2Input) -> str:
    """Hash the validated, normalized JSON representation deterministically."""
    payload = value.model_dump(mode="json", exclude_none=True)
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return sha256(encoded).hexdigest()
