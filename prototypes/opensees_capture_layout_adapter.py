"""Registry-backed adapter for bounded OpenSeesPy localForce interpretation.

Raw capture remains the source of truth. This adapter adds only exact-match,
sign-preserving component names; it does not transform axes or infer design
actions.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from prototypes.opensees_native_force_capture import (
    ForceCaptureError,
    canonical_sha256,
    capture_local_force_responses,
)
from prototypes.opensees_response_layout_registry import (
    ResponseLayoutError,
    map_raw_response_slots,
    resolve_response_layout,
)


def capture_with_registered_layouts(
    ops,
    *,
    ndm: int,
    ndf_per_node: int,
    solver_version: str,
    analysis_result_sha256: str,
    model_fingerprint_sha256: str,
    load_case_id: str,
    units: Mapping[str, str],
    elements: Sequence[Mapping[str, object]],
) -> dict:
    """Capture raw localForce vectors and add exact registered slot names.

    Every element must match a registered (solver, formulation, query,
    dimension, DOF, response-length) tuple. Unsupported or mismatched layouts
    fail closed. The raw vector is retained unchanged.
    """
    artifact = capture_local_force_responses(
        ops,
        solver_version=solver_version,
        analysis_result_sha256=analysis_result_sha256,
        model_fingerprint_sha256=model_fingerprint_sha256,
        load_case_id=load_case_id,
        units=units,
        elements=elements,
    )
    try:
        for row in artifact["elements"]:
            layout = resolve_response_layout(
                layout_id=row["response_layout_id"],
                solver="OpenSeesPy",
                element_type=row["element_type"],
                response_query=row["response_query"],
                ndm=ndm,
                ndf_per_node=ndf_per_node,
                response_length=len(row["raw_response"]),
            )
            row["registered_components"] = map_raw_response_slots(
                layout, row["raw_response"]
            )
            row["interpretation_scope"] = layout.interpretation_scope
            row["validated_fixtures"] = list(layout.validated_fixtures)
    except ResponseLayoutError as exc:
        raise ForceCaptureError(f"RESPONSE_LAYOUT_REJECTED: {exc}") from exc

    artifact["interpretation_status"] = "LAYOUT_MAPPED_NOT_ENGINEERING_INTERPRETED"
    artifact["limitations"].append(
        "Registered component names preserve raw local signs and axes; "
        "they are not global actions or design demands."
    )
    artifact.pop("artifact_sha256", None)
    artifact["artifact_sha256"] = canonical_sha256(artifact)
    return artifact
