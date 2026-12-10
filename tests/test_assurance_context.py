from copy import deepcopy

import pytest

from tessera_core.assurance import stable_digest
from tessera_core.assurance_context import (
    AssuranceContextError,
    assurance_context_fingerprint,
    make_truss_assurance_context,
    validate_assurance_context,
)
from tessera_core.production import (
    CAL_RULESET,
    build_truss_model,
    make_truss_snapshot,
)


def make_context():
    snapshot = make_truss_snapshot()
    structure = snapshot["objects"]["TRUSS-STRUCTURE"]["payload"]
    load_case = snapshot["objects"]["LOAD-CASE-01"]["payload"]
    return make_truss_assurance_context(
        project_id="CTX-PROJECT",
        revision_id="CTX-REVISION-001",
        snapshot=snapshot,
        model=build_truss_model(structure),
        load_case=load_case,
        ruleset=CAL_RULESET,
    )


def test_truss_context_is_explicit_and_point_case_only():
    context = make_context()
    assert context["schema"] == "TESSERA-CAL-ASSURANCE-CONTEXT-0.1"
    assert context["regulatory_basis"]["disposition"] == "NOT_APPLICABLE"
    assert context["qualified_domain"]["domain_status"] == "SINGLE_POINT_CASE_ONLY"
    assert context["qualified_domain"]["envelope_claim"] == "NONE"
    assert context["provenance"]["authentication"] == "UNSIGNED"
    assert "Structural code compliance" in context["scope"]["excluded_claims"]
    assert len(assurance_context_fingerprint(context)) == 64


def test_context_rejects_missing_or_unrecognized_top_level_fields():
    context = make_context()
    del context["regulatory_basis"]
    with pytest.raises(AssuranceContextError, match="exactly"):
        validate_assurance_context(context)

    context = make_context()
    context["unreviewed_extension"] = {"claim": "safe"}
    with pytest.raises(AssuranceContextError, match="exactly"):
        validate_assurance_context(context)


def test_context_rejects_unassessed_regulatory_basis_and_implicit_na():
    context = make_context()
    context["regulatory_basis"]["disposition"] = "NOT_ASSESSED"
    with pytest.raises(AssuranceContextError, match="silently unassessed"):
        validate_assurance_context(context)

    context = make_context()
    context["regulatory_basis"]["rationale"] = ""
    with pytest.raises(AssuranceContextError, match="explicit rationale"):
        validate_assurance_context(context)


def test_context_rejects_false_continuous_envelope_claim():
    context = make_context()
    context["qualified_domain"]["envelope_claim"] = "ALL_POSITIVE_GEOMETRIES"
    with pytest.raises(AssuranceContextError, match="cannot claim an envelope"):
        validate_assurance_context(context)


def test_context_rejects_external_trust_without_signature():
    context = make_context()
    context["provenance"]["trust_level"] = "EXTERNALLY_AUTHENTICATED"
    with pytest.raises(AssuranceContextError, match="requires SIGNED"):
        validate_assurance_context(context)


def test_context_fingerprint_changes_when_decision_context_changes():
    original = make_context()
    changed = deepcopy(original)
    changed["physical_basis"]["load_case_sha256"] = stable_digest(
        {"load_N": 125_000.0, "load_node": 3}
    )
    assert assurance_context_fingerprint(original) != assurance_context_fingerprint(changed)


def test_context_rejects_same_method_as_primary_and_independent_reference():
    context = make_context()
    context["verification_basis"]["independent_method"] = (
        context["verification_basis"]["primary_method"]
    )
    with pytest.raises(AssuranceContextError, match="must be distinct"):
        validate_assurance_context(context)
