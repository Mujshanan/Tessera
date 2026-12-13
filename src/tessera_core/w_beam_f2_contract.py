"""Strict input contract for the bounded AISC 360-22 W-beam F2 template.

This module validates data shape and provenance only. It does not calculate
section classification, AISC resistance, demand, or a design verdict.
"""
from __future__ import annotations

from hashlib import sha256
import json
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
    fy_pa: float = Field(gt=0, allow_inf_nan=False)
    elastic_modulus_pa: float = Field(gt=0, allow_inf_nan=False)

    design_method: Literal["LRFD", "ASD"]
    bending_axis: Literal["major_x"]
    unbraced_length_m: float = Field(gt=0, allow_inf_nan=False)
    cb: float = Field(gt=0, allow_inf_nan=False)

    # Exactly one demand is supplied, matching the explicitly selected method.
    mu_nm: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    ma_nm: float | None = Field(default=None, gt=0, allow_inf_nan=False)

    moment_diagram_evidence: SourceEvidence
    restraint_evidence: SourceEvidence
    analysis_identity: AnalysisIdentity

    @model_validator(mode="after")
    def validate_cross_field_contract(self) -> "WBeamF2Input":
        if not _SHA256_RE.fullmatch(self.catalog_manifest_sha256):
            raise ValueError("CATALOG_MANIFEST_SHA256_MUST_BE_LOWERCASE_SHA256")
        if self.design_method == "LRFD":
            if self.mu_nm is None or self.ma_nm is not None:
                raise ValueError("LRFD_REQUIRES_MU_AND_FORBIDS_MA")
        elif self.ma_nm is None or self.mu_nm is not None:
            raise ValueError("ASD_REQUIRES_MA_AND_FORBIDS_MU")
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
