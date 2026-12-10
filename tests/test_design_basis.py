from dataclasses import replace

import pytest

from tessera_core.design_basis import (
    DesignLoadCase,
    DesignLoadCombination,
    ServiceabilityCriterion,
    StructuralDesignBasis,
)


def draft_basis() -> StructuralDesignBasis:
    return StructuralDesignBasis(
        basis_id="DB-001",
        project_id="PROJECT-001",
        jurisdiction="Test jurisdiction",
        governing_code="Test Building Code",
        governing_code_edition="2022",
        loading_standard="Test Loading Standard",
        loading_standard_edition="2022",
        material_standard="Test Steel Standard",
        material_standard_edition="2022",
        design_method="LRFD",
        occupancy_or_use="Office",
        risk_category="II",
        unit_system="SI",
        load_cases=(
            DesignLoadCase("D", "DEAD", "Project load schedule", "Dead actions"),
            DesignLoadCase("L", "LIVE", "Project load schedule", "Imposed actions"),
        ),
        load_combinations=(
            DesignLoadCombination("ULS-1", ("D", "L"), "Project-defined expression", "ULS", "Selected code"),
        ),
        serviceability_criteria=(
            ServiceabilityCriterion("SLS-1", "Vertical displacement", 0.01, "m", "Project brief"),
        ),
    )


def test_draft_basis_is_valid_but_not_ready_for_design():
    basis = replace(draft_basis(), status="DRAFT")
    basis.validate()
    assert basis.readiness_gaps() == ()
    with pytest.raises(ValueError, match="DESIGN_BASIS_NOT_APPROVED"):
        basis.assert_ready_for_design()


def test_missing_inputs_are_reported_without_defaulting():
    basis = StructuralDesignBasis(
        basis_id="DB-EMPTY",
        project_id="P-EMPTY",
        jurisdiction=None,
        governing_code=None,
        governing_code_edition=None,
        loading_standard=None,
        loading_standard_edition=None,
        material_standard=None,
        material_standard_edition=None,
        design_method=None,
        occupancy_or_use=None,
        risk_category=None,
        unit_system="SI",
    )
    basis.validate()
    assert "jurisdiction" in basis.readiness_gaps()
    assert "governing_code_edition" in basis.readiness_gaps()
    assert "loading_standard" in basis.readiness_gaps()
    assert "loading_standard_edition" in basis.readiness_gaps()
    assert "load_combinations" in basis.readiness_gaps()


def test_complete_approved_basis_passes_gate():
    basis = replace(
        draft_basis(),
        status="APPROVED",
        approved_by="Engineer reviewer",
        approved_at="2026-12-09T12:00:00+02:00",
    )
    basis.assert_ready_for_design()


def test_approved_basis_requires_timezone_aware_timestamp():
    basis = replace(
        draft_basis(),
        status="APPROVED",
        approved_by="Reviewer",
        approved_at="2026-12-09T12:00:00",
    )
    with pytest.raises(ValueError, match="APPROVAL_TIMESTAMP_MUST_INCLUDE_TIMEZONE"):
        basis.validate()


def test_approved_basis_cannot_hide_missing_inputs():
    basis = replace(
        draft_basis(),
        governing_code=None,
        status="APPROVED",
        approved_by="Reviewer",
        approved_at="2026-12-09T12:00:00Z",
    )
    with pytest.raises(ValueError, match="APPROVED_DESIGN_BASIS_INCOMPLETE"):
        basis.validate()


def test_load_combination_must_reference_known_cases():
    basis = replace(
        draft_basis(),
        load_combinations=(
            DesignLoadCombination("ULS-1", ("UNKNOWN",), "1.2D", "ULS", "Code"),
        ),
    )
    with pytest.raises(ValueError, match="LOAD_COMBINATION_CASE_UNKNOWN"):
        basis.validate()


def test_duplicate_load_case_ids_are_rejected():
    basis = replace(
        draft_basis(),
        load_cases=draft_basis().load_cases + (draft_basis().load_cases[0],),
    )
    with pytest.raises(ValueError, match="LOAD_CASE_ID_DUPLICATE"):
        basis.validate()


def test_non_si_basis_is_rejected_in_schema_0_1():
    with pytest.raises(ValueError, match="DESIGN_BASIS_V0_1_REQUIRES_SI"):
        replace(draft_basis(), unit_system="US_CUSTOMARY").validate()


def test_design_life_must_be_positive_and_finite():
    with pytest.raises(ValueError, match="DESIGN_LIFE_YEARS"):
        replace(draft_basis(), design_life_years=float("inf")).validate()


def test_fingerprint_changes_when_design_basis_changes():
    basis = draft_basis()
    changed = replace(basis, risk_category="Different category")
    assert basis.fingerprint() != changed.fingerprint()
    assert len(basis.fingerprint()) == 64


def test_placeholder_values_do_not_satisfy_design_readiness():
    basis = replace(draft_basis(), risk_category="To be confirmed")
    assert "risk_category" in basis.readiness_gaps()
    with pytest.raises(ValueError, match="APPROVED_DESIGN_BASIS_INCOMPLETE"):
        replace(
            basis,
            status="APPROVED",
            approved_by="Reviewer",
            approved_at="2026-12-09T12:00:00Z",
        ).validate()
