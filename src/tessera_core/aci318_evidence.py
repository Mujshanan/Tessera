"""Hash-bound evidence for nominal RC-column interaction-cloud verification.

The record proves reproducible input/grid/parameter binding and numerical
agreement with an independently implemented reference sampler. It does NOT
prove ACI compliance, design-envelope completeness, or professional approval.
"""
from __future__ import annotations

from hashlib import sha256
import json
import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from tessera_core.aci318_interaction import (
    ACI318NominalInteractionCloud,
    ACI318NominalInteractionGrid,
    generate_nominal_interaction_cloud,
)
from tessera_core.aci318_section import ACI318SectionParameters
from tessera_core.aci318_section_verifier import (
    independently_sample_nominal_interaction_cloud,
)
from tessera_core.rc_column import RCColumnDesignInput


def _canonical_hash(payload: object) -> str:
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return sha256(encoded).hexdigest()


class ACI318NominalCloudEvidence(BaseModel):
    """Deterministic, immutable verification evidence (not a design certificate)."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    schema_id: Literal["TESSERA-ACI318-NOMINAL-CLOUD-EVIDENCE-0.1"] = (
        "TESSERA-ACI318-NOMINAL-CLOUD-EVIDENCE-0.1"
    )
    verification_status: Literal["PASS", "FAIL"]
    verification_scope: Literal["INDEPENDENT_NOMINAL_POINT_CLOUD_NUMERICAL_PARITY"] = (
        "INDEPENDENT_NOMINAL_POINT_CLOUD_NUMERICAL_PARITY"
    )
    design_input_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    parameter_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    grid_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    production_output_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    independent_output_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    point_count: int = Field(ge=1)
    absolute_tolerance: float = Field(ge=0, allow_inf_nan=False)
    relative_tolerance: float = Field(ge=0, allow_inf_nan=False)
    maximum_absolute_errors: dict[str, float]
    parameter_review_status: Literal["UNREVIEWED", "ENGINEER_REVIEWED"]
    calculation_status: Literal["NOMINAL_ONLY_NOT_CODE_APPROVED"] = (
        "NOMINAL_ONLY_NOT_CODE_APPROVED"
    )


def verify_nominal_interaction_cloud(
    design: RCColumnDesignInput,
    *,
    parameters: ACI318SectionParameters,
    grid: ACI318NominalInteractionGrid,
    absolute_tolerance: float = 1e-8,
    relative_tolerance: float = 1e-9,
) -> tuple[ACI318NominalInteractionCloud, ACI318NominalCloudEvidence]:
    """Generate, independently resample, compare and hash one nominal cloud."""
    if (not math.isfinite(absolute_tolerance) or absolute_tolerance < 0
            or not math.isfinite(relative_tolerance) or relative_tolerance < 0):
        raise ValueError("EVIDENCE_TOLERANCES_MUST_BE_NONNEGATIVE_FINITE")

    cloud = generate_nominal_interaction_cloud(
        design, parameters=parameters, grid=grid
    )
    independent_rows = independently_sample_nominal_interaction_cloud(
        design,
        alpha1=parameters.alpha1,
        beta1=parameters.beta1,
        epsilon_cu=parameters.epsilon_cu,
        steel_modulus_mpa=parameters.steel_modulus_mpa,
        neutral_axis_depths_mm=grid.neutral_axis_depths_mm,
        compression_angles_rad=grid.compression_angles_rad,
    )

    fields = (
        "pn_kN", "mnx_kNm", "mny_kNm", "concrete_pn_kN", "steel_pn_kN",
        "compression_block_area_mm2", "compression_block_centroid_x_mm",
        "compression_block_centroid_y_mm", "maximum_steel_strain",
        "minimum_steel_strain", "maximum_tensile_steel_strain",
    )
    max_errors = {name: 0.0 for name in fields}
    passed = len(cloud.points) == len(independent_rows)
    for actual, reference in zip(cloud.points, independent_rows):
        for name in fields:
            actual_value = float(getattr(actual.result, name))
            reference_value = float(reference[name])
            if not math.isfinite(actual_value) or not math.isfinite(reference_value):
                passed = False
                error = math.inf
            else:
                error = abs(actual_value - reference_value)
                allowance = absolute_tolerance + relative_tolerance * max(
                    abs(actual_value), abs(reference_value)
                )
                if error > allowance:
                    passed = False
            max_errors[name] = max(max_errors[name], error)

    input_hash = design.fingerprint()
    parameter_payload = parameters.model_dump(mode="json")
    grid_payload = grid.model_dump(mode="json")
    production_payload = cloud.model_dump(mode="json")
    independent_payload = independent_rows
    parameter_hash = _canonical_hash(parameter_payload)
    grid_hash = _canonical_hash(grid_payload)
    production_hash = _canonical_hash(production_payload)
    independent_hash = _canonical_hash(independent_payload)

    evidence_basis = {
        "schema_id": "TESSERA-ACI318-NOMINAL-CLOUD-EVIDENCE-0.1",
        "verification_status": "PASS" if passed else "FAIL",
        "verification_scope": "INDEPENDENT_NOMINAL_POINT_CLOUD_NUMERICAL_PARITY",
        "design_input_sha256": input_hash,
        "parameter_sha256": parameter_hash,
        "grid_sha256": grid_hash,
        "production_output_sha256": production_hash,
        "independent_output_sha256": independent_hash,
        "point_count": len(cloud.points),
        "absolute_tolerance": absolute_tolerance,
        "relative_tolerance": relative_tolerance,
        "maximum_absolute_errors": max_errors,
        "parameter_review_status": parameters.review_status,
        "calculation_status": "NOMINAL_ONLY_NOT_CODE_APPROVED",
    }
    evidence_hash = _canonical_hash(evidence_basis)
    evidence = ACI318NominalCloudEvidence(
        **evidence_basis,
        evidence_sha256=evidence_hash,
    )
    return cloud, evidence
