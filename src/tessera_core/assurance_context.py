"""Versioned, claim-scoped CAL assurance context manifests.

The manifest binds a verification claim to its physical, regulatory,
computational, verification, domain, provenance and scope context. It is
integrity metadata, not proof that a source is truthful or authenticated.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping

from tessera_core.assurance import stable_digest


SCHEMA = "TESSERA-CAL-ASSURANCE-CONTEXT-0.1"

_TOP_LEVEL = {
    "schema", "identity", "physical_basis", "regulatory_basis",
    "computational_basis", "verification_basis", "qualified_domain",
    "provenance", "scope",
}
_SECTIONS = {
    "identity": {"project_id", "revision_id", "claim_id"},
    "physical_basis": {
        "model_family", "geometry_sha256", "load_case_sha256",
        "support_conditions_sha256", "material_law", "units",
    },
    "regulatory_basis": {"disposition", "authority", "code", "edition", "rationale"},
    "computational_basis": {
        "solver", "solver_version", "analysis_type", "dimensionality",
        "model_idealization",
    },
    "verification_basis": {
        "primary_method", "independent_method", "ruleset_sha256",
        "acceptance_claim",
    },
    "qualified_domain": {
        "domain_id", "domain_status", "parameter_point", "envelope_claim",
    },
    "provenance": {
        "trust_level", "authentication", "root_artifacts",
    },
    "scope": {"included_claims", "excluded_claims", "unknown_risk_register"},
}
_HASH_FIELDS = {
    ("physical_basis", "geometry_sha256"),
    ("physical_basis", "load_case_sha256"),
    ("physical_basis", "support_conditions_sha256"),
    ("verification_basis", "ruleset_sha256"),
}


class AssuranceContextError(ValueError):
    """Raised when a context manifest is incomplete or internally invalid."""


def _nonempty(value: Any, field: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise AssuranceContextError(f"{field} must be a non-empty string")


def _sha256(value: Any, field: str) -> None:
    if not isinstance(value, str) or len(value) != 64:
        raise AssuranceContextError(f"{field} must be a 64-character SHA-256 digest")
    try:
        int(value, 16)
    except ValueError as exc:
        raise AssuranceContextError(f"{field} must be hexadecimal") from exc


def validate_assurance_context(context: Mapping[str, Any]) -> dict[str, Any]:
    """Validate exact keys and required dispositions; return a defensive copy."""
    if not isinstance(context, Mapping):
        raise AssuranceContextError("assurance context must be a mapping")
    value = deepcopy(dict(context))
    if set(value) != _TOP_LEVEL:
        raise AssuranceContextError(
            f"context keys must be exactly {sorted(_TOP_LEVEL)}"
        )
    if value["schema"] != SCHEMA:
        raise AssuranceContextError(f"unsupported context schema: {value['schema']!r}")
    for section, required in _SECTIONS.items():
        block = value.get(section)
        if not isinstance(block, Mapping) or set(block) != required:
            raise AssuranceContextError(
                f"{section} keys must be exactly {sorted(required)}"
            )

    for key in ("project_id", "revision_id", "claim_id"):
        _nonempty(value["identity"][key], f"identity.{key}")

    for section, key in _HASH_FIELDS:
        _sha256(value[section][key], f"{section}.{key}")

    physical = value["physical_basis"]
    for key in ("model_family", "material_law"):
        _nonempty(physical[key], f"physical_basis.{key}")
    units = physical["units"]
    if not isinstance(units, Mapping) or not units or any(
        not isinstance(k, str) or not isinstance(v, str) or not v.strip()
        for k, v in units.items()
    ):
        raise AssuranceContextError("physical_basis.units must map quantities to units")

    regulatory = value["regulatory_basis"]
    if regulatory["disposition"] not in {"ASSESSED", "NOT_APPLICABLE", "NOT_ASSESSED"}:
        raise AssuranceContextError("regulatory_basis.disposition is invalid")
    if regulatory["disposition"] == "NOT_ASSESSED":
        raise AssuranceContextError("regulatory basis cannot be silently unassessed")
    for key in ("authority", "code", "edition", "rationale"):
        if regulatory[key] is not None:
            _nonempty(regulatory[key], f"regulatory_basis.{key}")
    if regulatory["disposition"] == "NOT_APPLICABLE" and not regulatory["rationale"]:
        raise AssuranceContextError("NOT_APPLICABLE requires an explicit rationale")
    if regulatory["disposition"] == "ASSESSED" and not all(
        regulatory[key] for key in ("authority", "code", "edition")
    ):
        raise AssuranceContextError("ASSESSED requires authority, code and edition")

    computational = value["computational_basis"]
    for key in ("solver", "solver_version", "analysis_type", "model_idealization"):
        _nonempty(computational[key], f"computational_basis.{key}")
    if isinstance(computational["dimensionality"], bool) or computational["dimensionality"] not in (1, 2, 3):
        raise AssuranceContextError("computational_basis.dimensionality must be 1, 2 or 3")

    verification = value["verification_basis"]
    for key in ("primary_method", "independent_method", "acceptance_claim"):
        _nonempty(verification[key], f"verification_basis.{key}")
    if verification["primary_method"] == verification["independent_method"]:
        raise AssuranceContextError("primary and independent methods must be distinct")

    domain = value["qualified_domain"]
    for key in ("domain_id", "domain_status", "envelope_claim"):
        _nonempty(domain[key], f"qualified_domain.{key}")
    if domain["domain_status"] not in {
        "SINGLE_POINT_CASE_ONLY", "BOUNDED_ENVELOPE_QUALIFIED",
    }:
        raise AssuranceContextError("qualified_domain.domain_status is invalid")
    if not isinstance(domain["parameter_point"], Mapping) or not domain["parameter_point"]:
        raise AssuranceContextError("qualified_domain.parameter_point is required")
    if domain["domain_status"] == "SINGLE_POINT_CASE_ONLY" and (
        domain["envelope_claim"] != "NONE"
    ):
        raise AssuranceContextError("single-point qualification cannot claim an envelope")

    provenance = value["provenance"]
    if provenance["trust_level"] not in {
        "LOCAL_HASHED_REVISION", "EXTERNALLY_AUTHENTICATED",
    }:
        raise AssuranceContextError("provenance.trust_level is invalid")
    if provenance["authentication"] not in {"UNSIGNED", "SIGNED"}:
        raise AssuranceContextError("provenance.authentication is invalid")
    if provenance["trust_level"] == "EXTERNALLY_AUTHENTICATED" and provenance["authentication"] != "SIGNED":
        raise AssuranceContextError("external authentication requires SIGNED provenance")
    roots = provenance["root_artifacts"]
    if not isinstance(roots, list) or not roots:
        raise AssuranceContextError("provenance.root_artifacts must not be empty")
    for index, root in enumerate(roots):
        required = {"artifact_id", "role", "sha256", "authority"}
        if not isinstance(root, Mapping) or set(root) != required:
            raise AssuranceContextError(f"root_artifacts[{index}] has an invalid shape")
        for key in ("artifact_id", "role", "authority"):
            _nonempty(root[key], f"root_artifacts[{index}].{key}")
        _sha256(root["sha256"], f"root_artifacts[{index}].sha256")

    scope = value["scope"]
    for key in ("included_claims", "excluded_claims"):
        items = scope[key]
        if not isinstance(items, list) or not items:
            raise AssuranceContextError(f"scope.{key} must be a non-empty list")
        if any(not isinstance(item, str) or not item.strip() for item in items):
            raise AssuranceContextError(f"scope.{key} entries must be non-empty strings")
    if not isinstance(scope["unknown_risk_register"], str) or not scope["unknown_risk_register"].strip():
        raise AssuranceContextError("scope.unknown_risk_register must identify a register")
    if set(scope["included_claims"]) & set(scope["excluded_claims"]):
        raise AssuranceContextError("a claim cannot be both included and excluded")

    return value


def assurance_context_fingerprint(context: Mapping[str, Any]) -> str:
    """Return a canonical digest after strict validation."""
    return stable_digest(validate_assurance_context(context))


def make_truss_assurance_context(
    *, project_id: str, revision_id: str, snapshot: Mapping[str, Any],
    model: Mapping[str, Any], load_case: Mapping[str, Any], ruleset: Mapping[str, Any],
) -> dict[str, Any]:
    """Build the honest, point-case context for the current idealized truss fixture."""
    objects = snapshot.get("objects", {})
    structure = objects.get("TRUSS-STRUCTURE", {}).get("payload", {})
    support_conditions = {
        "supports": model.get("supports"),
        "load_node": model.get("load_node"),
    }
    return validate_assurance_context({
        "schema": SCHEMA,
        "identity": {
            "project_id": project_id, "revision_id": revision_id,
            "claim_id": "linear-static-solver-independent-reference-reconciliation",
        },
        "physical_basis": {
            "model_family": "THREE_MEMBER_2D_PIN_JOINT_TRUSS",
            "geometry_sha256": stable_digest({
                "nodes": model.get("nodes"), "members": model.get("members"),
            }),
            "load_case_sha256": stable_digest(load_case),
            "support_conditions_sha256": stable_digest(support_conditions),
            "material_law": "LINEAR_ELASTIC_UNIAXIAL",
            "units": {"length": "m", "force": "N", "stress": "Pa", "area": "m^2"},
        },
        "regulatory_basis": {
            "disposition": "NOT_APPLICABLE", "authority": None, "code": None,
            "edition": None,
            "rationale": "This fixture verifies numerical reconciliation only; no design-code check is claimed.",
        },
        "computational_basis": {
            "solver": "OpenSeesPy", "solver_version": "3.8.0.0",
            "analysis_type": "LINEAR_STATIC", "dimensionality": 2,
            "model_idealization": "Three-member pin-jointed truss; linear elastic; small displacement.",
        },
        "verification_basis": {
            "primary_method": "OpenSeesPy truss analysis",
            "independent_method": "Independent direct-stiffness reference",
            "ruleset_sha256": stable_digest(ruleset),
            "acceptance_claim": "Solver outputs reconcile with the independent reference within configured numerical tolerances.",
        },
        "qualified_domain": {
            "domain_id": "TRUSS-3MEMBER-2D-LINEAR-STATIC-0.1",
            "domain_status": "SINGLE_POINT_CASE_ONLY",
            "parameter_point": {
                "span_m": structure.get("span_m"),
                "rise_m": structure.get("rise_m"),
                "area_m2": structure.get("area_m2"),
                "elastic_modulus_pa": structure.get("elastic_modulus_pa"),
                "load_N": load_case.get("load_N"),
            },
            "envelope_claim": "NONE",
        },
        "provenance": {
            "trust_level": "LOCAL_HASHED_REVISION",
            "authentication": "UNSIGNED",
            "root_artifacts": [
                {
                    "artifact_id": f"{project_id}:{revision_id}",
                    "role": "project_revision_snapshot",
                    "sha256": stable_digest(snapshot),
                    "authority": "Tessera local immutable project-version store; not externally signed",
                },
                {
                    "artifact_id": f"{project_id}:{revision_id}:load-case",
                    "role": "load_case_input",
                    "sha256": stable_digest(load_case),
                    "authority": "Project revision snapshot",
                },
            ],
        },
        "scope": {
            "included_claims": [
                "Configured linear-static solver/reference numerical reconciliation for this exact revision and parameter point.",
            ],
            "excluded_claims": [
                "Structural code compliance",
                "Buckling and stability",
                "Geometric or material nonlinearity",
                "Connection, gusset, weld or bolt design",
                "Physical validation and field measurement",
                "Continuous parameter-envelope safety",
                "Professional engineering approval",
            ],
            "unknown_risk_register": "CAL-ASSURANCE-BOUNDARY-THREAT-MODEL-0.1",
        },
    })
