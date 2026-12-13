"""Versioned, fail-closed registry for OpenSeesPy response-vector layouts.

A registered layout identifies component slots only. It does not transform
local actions to global axes, normalize signs, recover interior forces, or
establish engineering design demands.
"""
from __future__ import annotations

import math
from collections.abc import Sequence


class ResponseLayoutError(ValueError):
    """Raised when a native response layout is unknown or incompatible."""


class ResponseLayout:
    __slots__ = (
        "layout_id", "solver", "element_type", "response_query", "ndm",
        "ndf_per_node", "response_length", "component_slots",
        "interpretation_scope", "validated_fixtures",
    )

    def __init__(
        self, *, layout_id, solver, element_type, response_query, ndm,
        ndf_per_node, response_length, component_slots,
        interpretation_scope, validated_fixtures,
    ):
        self.layout_id = layout_id
        self.solver = solver
        self.element_type = element_type
        self.response_query = response_query
        self.ndm = ndm
        self.ndf_per_node = ndf_per_node
        self.response_length = response_length
        self.component_slots = tuple(component_slots)
        self.interpretation_scope = interpretation_scope
        self.validated_fixtures = tuple(validated_fixtures)


# Deliberately narrow initial registry. The slot mapping is established only
# for the named 2D elasticBeamColumn localForce response and its six entries.
# Local-to-global transforms and sign normalization are explicitly excluded.
_LAYOUTS = {
    "OPENSEES-ELASTICBEAMCOLUMN-2D-LOCALFORCE-0.1": ResponseLayout(
        layout_id="OPENSEES-ELASTICBEAMCOLUMN-2D-LOCALFORCE-0.1",
        solver="OpenSeesPy",
        element_type="elasticBeamColumn",
        response_query="localForce",
        ndm=2,
        ndf_per_node=3,
        response_length=6,
        component_slots=("N_i", "V_i", "M_i", "N_j", "V_j", "M_j"),
        interpretation_scope=(
            "2D elasticBeamColumn local end-action slot mapping only; "
            "raw signs are preserved; no axis transformation or design interpretation"
        ),
        validated_fixtures=(
            "2D global-X-aligned tip-loaded cantilever",
            "2D 30-degree rotated tip-loaded cantilever",
            "2D tip-loaded cantilever with reversed element i/j connectivity",
        ),
    )
}


def registered_layout_ids() -> tuple[str, ...]:
    """Return registered layout identifiers in deterministic order."""
    return tuple(sorted(_LAYOUTS))


def resolve_response_layout(
    *,
    layout_id: str,
    solver: str,
    element_type: str,
    response_query: str,
    ndm: int,
    ndf_per_node: int,
    response_length: int,
) -> ResponseLayout:
    """Resolve an exact supported layout; reject unknown or mismatched claims."""
    layout = _LAYOUTS.get(layout_id)
    if layout is None:
        raise ResponseLayoutError(f"RESPONSE_LAYOUT_UNSUPPORTED: {layout_id}")
    actual = {
        "solver": solver,
        "element_type": element_type,
        "response_query": response_query,
        "ndm": ndm,
        "ndf_per_node": ndf_per_node,
        "response_length": response_length,
    }
    expected = {
        "solver": layout.solver,
        "element_type": layout.element_type,
        "response_query": layout.response_query,
        "ndm": layout.ndm,
        "ndf_per_node": layout.ndf_per_node,
        "response_length": layout.response_length,
    }
    mismatches = [
        key for key in expected
        if actual[key] != expected[key]
    ]
    if mismatches:
        raise ResponseLayoutError(
            "RESPONSE_LAYOUT_CONTEXT_MISMATCH: " + ", ".join(mismatches)
        )
    return layout


def map_raw_response_slots(
    layout: ResponseLayout,
    raw_response: Sequence[float],
) -> dict[str, float]:
    """Name registered slots without changing values, signs, or coordinate frame."""
    if isinstance(raw_response, (str, bytes)) or not isinstance(raw_response, Sequence):
        raise ResponseLayoutError("RAW_RESPONSE_INVALID")
    if len(raw_response) != layout.response_length:
        raise ResponseLayoutError("RAW_RESPONSE_LENGTH_MISMATCH")
    values = []
    for value in raw_response:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ResponseLayoutError("RAW_RESPONSE_NON_NUMERIC")
        number = float(value)
        if not math.isfinite(number):
            raise ResponseLayoutError("RAW_RESPONSE_NONFINITE")
        values.append(number)
    return dict(zip(layout.component_slots, values, strict=True))
