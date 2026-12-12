import pytest
import copy

from cal import AuthorizationGrant, AuthorizationService, EvidenceLedger

from tessera_adapters.cal_engine import CALStructuralGate
from tessera_core import production
from tessera_core.production import TrussProductionWorkflow, make_truss_snapshot
from tessera_core.versioning import ProjectVersionStore


def make_gate(path, *, authorized=True):
    principal = "tessera-structural-runtime"
    grants = {}
    if authorized:
        grants[principal] = AuthorizationGrant(
            principal_id=principal,
            operations=frozenset({"structural.reconcile"}),
            scopes=frozenset({"execute"}),
        )
    return CALStructuralGate(
        path, authorization_service=AuthorizationService(grants), principal_id=principal
    )


def read_cal_events(path):
    with EvidenceLedger(path) as ledger:
        events = ledger.replay()
        integrity = ledger.verify()
    return events, integrity




def rc_column_precheck_extra_inputs(design):
    from tessera_core.rc_column_precheck import evaluate_rc_column_precheck
    from tessera_core.rc_column_precheck_verifier import (
        independently_recompute_rc_column_precheck,
    )
    from tessera_core.rc_column_slenderness import (
        RCColumnEffectiveLengthEvidence, evaluate_rc_column_geometric_slenderness,
    )
    from tessera_core.rc_column_slenderness_verifier import (
        independently_verify_rc_column_geometric_slenderness,
    )

    evidence = {
        "code_basis_record_id": "SYNTHETIC-CODE-BASIS",
        "load_combination_record_id": "SYNTHETIC-LOAD-COMBINATION",
        "restraint_model_record_id": "SYNTHETIC-RESTRAINT-MODEL",
        "effective_height_record_id": "SYNTHETIC-EFFECTIVE-HEIGHT",
        "reinforcement_layout_record_id": "SYNTHETIC-REINFORCEMENT-LAYOUT",
        "cover_basis_record_id": "SYNTHETIC-COVER-BASIS",
        "concrete_material_record_id": "SYNTHETIC-CONCRETE-MATERIAL",
        "reinforcement_material_record_id": "SYNTHETIC-STEEL-MATERIAL",
    }
    result = evaluate_rc_column_precheck(design, evidence)
    reference = independently_recompute_rc_column_precheck(
        design.model_dump(mode="json"), result.model_dump(mode="json")
    )
    assert result.summary.verdict == "PASS"
    assert reference["verified"] is True
    lengths = RCColumnEffectiveLengthEvidence(
        effective_length_about_x_mm=2500.0,
        effective_length_about_y_mm=2500.0,
        structural_model_record_id="SYNTHETIC-STRUCTURAL-MODEL",
        x_effective_length_basis_record_id="SYNTHETIC-X-EFFECTIVE-LENGTH-BASIS",
        y_effective_length_basis_record_id="SYNTHETIC-Y-EFFECTIVE-LENGTH-BASIS",
    )
    slenderness = evaluate_rc_column_geometric_slenderness(design, lengths)
    slenderness_reference = independently_verify_rc_column_geometric_slenderness(
        design.model_dump(mode="json"), lengths.model_dump(mode="json"),
        slenderness.model_dump(mode="json"),
    )
    assert slenderness_reference["verified"] is True
    return {
        "precheck_result": result.model_dump(mode="json"),
        "precheck_reference": reference,
        "effective_length_evidence": lengths.model_dump(mode="json"),
        "geometric_slenderness": slenderness.model_dump(mode="json"),
        "geometric_slenderness_reference": slenderness_reference,
    }


def rc_column_effective_length_evidence():
    return {
        "effective_length_about_x_mm": 2500.0,
        "effective_length_about_y_mm": 2500.0,
        "structural_model_record_id": "SYNTHETIC-STRUCTURAL-MODEL",
        "x_effective_length_basis_record_id": "SYNTHETIC-X-EFFECTIVE-LENGTH-BASIS",
        "y_effective_length_basis_record_id": "SYNTHETIC-Y-EFFECTIVE-LENGTH-BASIS",
    }


def test_structural_workflow_admits_before_solver_and_closes_sidecar_runs(tmp_path):
    store = ProjectVersionStore(str(tmp_path / "tessera.sqlite"))
    revision = store.create_project("CAL-GOVERNED-TRUSS", make_truss_snapshot())
    ledger_path = tmp_path / "cal-evidence.sqlite"
    gate = make_gate(ledger_path)
    try:
        workflow = TrussProductionWorkflow(store, "CAL-GOVERNED-TRUSS", cal_gate=gate)
        first = workflow.run(revision, "CAL-GOVERNED-001")
        assert all(state == "SUCCEEDED" for state in first["task_states"].values()), first
        assert first["report"]["cal_verdict"] == "PASS"
        assert first["report"]["cal_ledger_valid"] is True
        assert first["report"]["cal_closure_valid"] is True
        assert first["report"]["approval_status"] == "AWAITING_ENGINEER"

        second = workflow.run(revision, "CAL-GOVERNED-002")
        assert second["report"]["cal_verdict"] == "PASS"
        assert workflow.call_counts["cal_admission"] == 2
        assert workflow.call_counts["cal"] == 2

        events, integrity = read_cal_events(ledger_path)
        assert integrity.valid
        admissions = [event for event in events if event.event_type == "cal.external.admitted"]
        verifications = [event for event in events if event.event_type == "cal.external.verified"]
        assert len(admissions) == 2
        assert len(verifications) == 2
        assert {event.aggregate_id for event in admissions} == {
            event.aggregate_id for event in verifications
        }
        assert all(event.payload["verdict"] == "PASS" for event in verifications)
        assert max(e.sequence for e in admissions) < max(e.sequence for e in verifications)
    finally:
        gate.close()
        store.close()


def test_cal_fail_verdict_is_retained_and_blocks_tessera_evidence_and_report(
    tmp_path, monkeypatch
):
    store = ProjectVersionStore()
    revision = store.create_project("CAL-FAIL-TRUSS", make_truss_snapshot())
    ledger_path = tmp_path / "cal-fail-ledger.sqlite"
    gate = make_gate(ledger_path)
    original = production.run_opensees

    def corrupted_solver(model, load_N):
        result = original(model, load_N)
        result = copy.deepcopy(result)
        result["axial_forces"][1] += 1000.0
        return result

    monkeypatch.setattr(production, "run_opensees", corrupted_solver)
    try:
        workflow = TrussProductionWorkflow(store, "CAL-FAIL-TRUSS", cal_gate=gate)
        result = workflow.run(revision, "CAL-FAIL-001")
        assert result["task_states"]["CAL_ADMISSION"] == "SUCCEEDED"
        assert result["task_states"]["SOLVER"] == "SUCCEEDED"
        assert result["task_states"]["CAL"] == "FAILED"
        assert result["task_states"]["EVIDENCE"] == "BLOCKED"
        assert result["task_states"]["REPORT"] == "BLOCKED"
        assert result["report"] is None

        events, integrity = read_cal_events(ledger_path)
        assert integrity.valid
        verification_events = [
            event for event in events if event.event_type == "cal.external.verified"
        ]
        assert len(verification_events) == 1
        assert verification_events[0].payload["verdict"] == "FAIL"
    finally:
        gate.close()
        store.close()


def test_cal_abstains_on_malformed_structural_result(tmp_path):
    ledger_path = tmp_path / "cal-abstain-ledger.sqlite"
    gate = make_gate(ledger_path)
    tolerances = {
        "displacement_m": 1e-10, "reaction_N": 1e-5, "axial_force_N": 1e-5,
    }
    try:
        admission = gate.admit(
            project_id="P-ABSTAIN", revision_id="R-1", run_id="RUN-ABSTAIN",
            model_fingerprint="a" * 64,
            model={"nodes": {}, "members": []},
            load_case={"load_N": 100.0}, tolerances=tolerances,
        )
        assert admission["status"] == "ADMITTED"
        result = gate.verify(
            admission=admission,
            solver_result={"displacements": {}, "reactions": {}, "axial_forces": {}},
            reference_result={
                "displacements": {"node-x": [0.0, 0.0]},
                "reactions": {"node-x": [0.0, 0.0]},
                "axial_forces": {"member-x": 0.0},
            },
            tolerances=tolerances,
        )
        assert result["status"] == "VERIFICATION_ABSTAINED"
        assert result["cal_verdict"] == "ABSTAIN"
        assert result["cal_ledger_valid"] is True
        assert result["cal_closure_valid"] is True
        events, integrity = read_cal_events(ledger_path)
        assert integrity.valid
        assert [event.payload["verdict"] for event in events
                if event.event_type == "cal.external.verified"] == ["ABSTAIN"]
    finally:
        gate.close()


def test_host_authorization_denial_blocks_solver_dispatch(tmp_path):
    store = ProjectVersionStore()
    revision = store.create_project("CAL-DENIED-TRUSS", make_truss_snapshot())
    ledger_path = tmp_path / "cal-denied-ledger.sqlite"
    gate = make_gate(ledger_path, authorized=False)
    try:
        workflow = TrussProductionWorkflow(store, "CAL-DENIED-TRUSS", cal_gate=gate)
        result = workflow.run(revision, "CAL-DENIED-001")
        assert result["task_states"]["CAL_ADMISSION"] == "FAILED"
        assert result["task_states"]["SOLVER"] == "BLOCKED"
        assert result["task_states"]["REFERENCE"] == "BLOCKED"
        assert result["task_states"]["CAL"] == "BLOCKED"
        assert result["task_states"]["EVIDENCE"] == "BLOCKED"
        assert result["task_states"]["REPORT"] == "BLOCKED"

        events, integrity = read_cal_events(ledger_path)
        assert integrity.valid
        denied = [event for event in events if event.event_type == "cal.authorization"]
        assert len(denied) == 1
        assert denied[0].payload["authorized"] is False
        assert not [event for event in events if event.event_type == "cal.external.admitted"]
    finally:
        gate.close()
        store.close()


def test_cal_rc_column_nominal_cloud_has_independent_parity_and_closed_ledger(tmp_path):
    from math import pi

    from test_aci318_section import _design, _parameters
    from tessera_adapters.cal_rc_column_engine import CALRCColumnNominalGate
    from tessera_core.aci318_interaction import (
        ACI318NominalInteractionGrid, generate_nominal_interaction_cloud,
    )

    principal = "tessera-rc-column-runtime"
    authorization = AuthorizationService({
        principal: AuthorizationGrant(
            principal_id=principal,
            operations=frozenset({"rc_column.nominal_cloud.reconcile"}),
            scopes=frozenset({"execute"}),
        )
    })
    ledger_path = tmp_path / "cal-rc-column.sqlite"
    gate = CALRCColumnNominalGate(
        ledger_path, authorization_service=authorization, principal_id=principal
    )
    design, parameters = _design(), _parameters()
    grid = ACI318NominalInteractionGrid(
        neutral_axis_depths_mm=(50.0, 200.0, 500.0),
        compression_angles_rad=(0.0, pi / 4, pi / 2),
    )
    try:
        admission = gate.admit(
            project_id="CC-001", revision_id="REV-A", run_id="CC-001-CAL-001",
            design=design.model_dump(mode="json"),
            parameters=parameters.model_dump(mode="json"),
            grid=grid.model_dump(mode="json"),
            extra_inputs=rc_column_precheck_extra_inputs(design),
        )
        assert admission["status"] == "ADMITTED", admission
        cloud = generate_nominal_interaction_cloud(
            design, parameters=parameters, grid=grid
        )
        result = gate.verify(
            admission=admission, nominal_cloud=cloud.model_dump(mode="json")
        )
        assert result["status"] == "VERIFICATION_PASSED", result
        assert result["cal_verdict"] == "PASS"
        assert result["cal_ledger_valid"] is True
        assert result["cal_closure_valid"] is True
        assert result["calculation_status"] == "NOMINAL_ONLY_NOT_CODE_APPROVED"
        assert result["aci_code_compliance"] == "NOT_ASSESSED"
        assert result["engineer_approval"] == "REQUIRED"
        events, integrity = read_cal_events(ledger_path)
        assert integrity.valid
        admissions = [e for e in events if e.event_type == "cal.external.admitted"]
        verifications = [e for e in events if e.event_type == "cal.external.verified"]
        assert len(admissions) == len(verifications) == 1
        assert verifications[0].payload["verdict"] == "PASS"
        assert verifications[0].payload["evidence"]["verification_scope"] == (
            "INDEPENDENT_NOMINAL_POINT_CLOUD_NUMERICAL_PARITY"
        )
    finally:
        gate.close()


def test_cal_rc_column_gate_fails_closed_when_nominal_cloud_is_corrupted(tmp_path):
    from math import pi

    from test_aci318_section import _design, _parameters
    from tessera_adapters.cal_rc_column_engine import CALRCColumnNominalGate
    from tessera_core.aci318_interaction import (
        ACI318NominalInteractionGrid, generate_nominal_interaction_cloud,
    )

    principal = "tessera-rc-column-runtime"
    authorization = AuthorizationService({
        principal: AuthorizationGrant(
            principal_id=principal,
            operations=frozenset({"rc_column.nominal_cloud.reconcile"}),
            scopes=frozenset({"execute"}),
        )
    })
    gate = CALRCColumnNominalGate(
        tmp_path / "cal-rc-column-corrupt.sqlite",
        authorization_service=authorization, principal_id=principal,
    )
    design, parameters = _design(), _parameters()
    grid = ACI318NominalInteractionGrid(
        neutral_axis_depths_mm=(100.0, 300.0),
        compression_angles_rad=(0.0, pi / 2),
    )
    try:
        admission = gate.admit(
            project_id="CC-001", revision_id="REV-A", run_id="CC-001-CAL-CORRUPT",
            design=design.model_dump(mode="json"),
            parameters=parameters.model_dump(mode="json"),
            grid=grid.model_dump(mode="json"),
            extra_inputs=rc_column_precheck_extra_inputs(design),
        )
        assert admission["status"] == "ADMITTED", admission
        cloud = generate_nominal_interaction_cloud(
            design, parameters=parameters, grid=grid
        ).model_dump(mode="json")
        cloud["points"][0]["result"]["pn_kN"] += 10.0
        result = gate.verify(admission=admission, nominal_cloud=cloud)
        assert result["cal_verdict"] == "FAIL", result
        assert result["cal_closure_valid"] is True
        events, integrity = read_cal_events(tmp_path / "cal-rc-column-corrupt.sqlite")
        assert integrity.valid
        assert [e.payload["verdict"] for e in events
                if e.event_type == "cal.external.verified"] == ["FAIL"]
    finally:
        gate.close()


def test_rc_column_cal_attests_full_local_execution_dependency_set(tmp_path):
    from tessera_adapters.cal_rc_column_engine import CALRCColumnNominalGate

    principal = "tessera-rc-column-runtime"
    authorization = AuthorizationService({
        principal: AuthorizationGrant(
            principal_id=principal,
            operations=frozenset({"rc_column.nominal_cloud.reconcile"}),
            scopes=frozenset({"execute"}),
        )
    })
    gate = CALRCColumnNominalGate(
        tmp_path / "cal-rc-artifact-set.sqlite",
        authorization_service=authorization,
        principal_id=principal,
    )
    try:
        assert set(gate.artifact_files) == {"solver", "verifier", "policy", "configuration"}
        required_dependencies = {
            "solver", "verifier", "policy", "configuration",
            "section_kernel", "design_input_contract", "precheck_engine",
            "precheck_reference", "geometric_slenderness_engine",
            "geometric_slenderness_reference", "independent_reference",
            "balanced_phi_inputs", "table_phi_candidate", "axial_phi_cap_candidate",
            "pointwise_phi_composition", "pointwise_phi_independent_evidence", "pointwise_phi_cal_verifier",
            "gate_adapter", "workflow_orchestrator", "shared_cal_adapter", "sidecar_host",
            "slenderness_unit_contract", "slenderness_unit_cal_verifier", "slenderness_unit_workflow",
            "slenderness_screen_engine", "slenderness_screen_reference",
            "slenderness_screen_workflow", "slenderness_screen_cal_verifier",
            "cal_package", "cal_attestation", "cal_contracts",
            "cal_external_assurance", "cal_governance", "cal_ledger",
            "dependency_manifest",
        }
        assert set(gate.dependency_files) == required_dependencies
        assert all(path.is_file() and not path.is_symlink()
                   for path in {**gate.artifact_files, **gate.dependency_files}.values())
        # The pinned CAL dependency is part of the version-manifest fingerprint.
        manifest = gate.dependency_files["dependency_manifest"].read_text()
        assert "cal-certified-automation-loop @ git+" in manifest
    finally:
        gate.close()


def test_rc_column_cal_abstains_if_dependency_changes_after_admission(tmp_path, monkeypatch):
    from math import pi
    from test_aci318_section import _design, _parameters
    import tessera_adapters.cal_rc_column_engine as cal_rc_engine
    from tessera_adapters.cal_rc_column_engine import CALRCColumnNominalGate
    from tessera_core.aci318_interaction import ACI318NominalInteractionGrid

    principal = "tessera-rc-column-runtime"
    authorization = AuthorizationService({
        principal: AuthorizationGrant(
            principal_id=principal,
            operations=frozenset({"rc_column.nominal_cloud.reconcile"}),
            scopes=frozenset({"execute"}),
        )
    })
    gate = CALRCColumnNominalGate(
        tmp_path / "cal-rc-dependency-change.sqlite",
        authorization_service=authorization,
        principal_id=principal,
    )
    design, parameters = _design(), _parameters()
    grid = ACI318NominalInteractionGrid(
        neutral_axis_depths_mm=(100.0, 300.0),
        compression_angles_rad=(0.0, pi / 2),
    )
    try:
        admission = gate.admit(
            project_id="CC-001", revision_id="REV-A", run_id="CC-001-DEPENDENCY-CHANGE",
            design=design.model_dump(mode="json"),
            parameters=parameters.model_dump(mode="json"),
            grid=grid.model_dump(mode="json"),
            extra_inputs=rc_column_precheck_extra_inputs(design),
        )
        assert admission["status"] == "ADMITTED", admission

        original_digest = cal_rc_engine._file_digest
        changed_path = gate.dependency_files["section_kernel"]

        def changed_digest(path):
            digest, size = original_digest(path)
            if path == changed_path:
                return "0" * 64, size
            return digest, size

        monkeypatch.setattr(cal_rc_engine, "_file_digest", changed_digest)
        result = gate.verify(admission=admission, nominal_cloud={})
        assert result["cal_verdict"] == "ABSTAIN"
        assert "dependency fingerprint changed" in result["cal_reason"]
        assert result["cal_closure_valid"] is False
    finally:
        gate.close()


def test_end_to_end_rc_column_nominal_workflow_produces_cal_evidence(tmp_path):
    from math import pi
    from test_aci318_section import _design, _parameters
    from tessera_adapters.cal_rc_column_engine import CALRCColumnNominalGate
    from tessera_adapters.rc_column_workflow import run_rc_column_nominal_workflow
    from tessera_core.aci318_interaction import ACI318NominalInteractionGrid

    principal = "tessera-rc-column-runtime"
    authorization = AuthorizationService({
        principal: AuthorizationGrant(
            principal_id=principal,
            operations=frozenset({"rc_column.nominal_cloud.reconcile"}),
            scopes=frozenset({"execute"}),
        )
    })
    ledger_path = tmp_path / "cc001-end-to-end.sqlite"
    gate = CALRCColumnNominalGate(
        ledger_path, authorization_service=authorization, principal_id=principal
    )
    try:
        result = run_rc_column_nominal_workflow(
            gate=gate,
            project_id="CC-001",
            revision_id="REV-A",
            run_id="CC-001-E2E-001",
            design=_design(),
            parameters=_parameters(),
            effective_length_evidence=rc_column_effective_length_evidence(),
            precheck_evidence={
                "code_basis_record_id": "SYNTHETIC-CODE-BASIS",
                "load_combination_record_id": "SYNTHETIC-LOAD-COMBINATION",
                "restraint_model_record_id": "SYNTHETIC-RESTRAINT-MODEL",
                "effective_height_record_id": "SYNTHETIC-EFFECTIVE-HEIGHT",
                "reinforcement_layout_record_id": "SYNTHETIC-REINFORCEMENT-LAYOUT",
                "cover_basis_record_id": "SYNTHETIC-COVER-BASIS",
                "concrete_material_record_id": "SYNTHETIC-CONCRETE-MATERIAL",
                "reinforcement_material_record_id": "SYNTHETIC-STEEL-MATERIAL",
            },
            grid=ACI318NominalInteractionGrid(
                neutral_axis_depths_mm=(50.0, 200.0, 500.0),
                compression_angles_rad=(0.0, pi / 4, pi / 2),
            ),
        )
        assert result["workflow_status"] == "VERIFIED_NOMINAL_PARITY", result
        assert result["cal"]["cal_verdict"] == "PASS"
        assert result["cal"]["cal_closure_valid"] is True
        assert result["nominal_evidence"]["verification_status"] == "PASS"
        assert result["calculation_status"] == "NOMINAL_ONLY_NOT_CODE_APPROVED"
        assert result["aci_code_compliance"] == "NOT_ASSESSED"
        assert result["design_release"] == "BLOCKED_NOT_CODE_APPROVED"
        events, integrity = read_cal_events(ledger_path)
        assert integrity.valid
        assert [e.payload["verdict"] for e in events
                if e.event_type == "cal.external.verified"] == ["PASS"]
    finally:
        gate.close()


def test_end_to_end_rc_column_workflow_closes_failed_calculation(tmp_path, monkeypatch):
    from test_aci318_section import _design, _parameters
    from tessera_adapters.cal_rc_column_engine import CALRCColumnNominalGate
    import tessera_adapters.rc_column_workflow as workflow_module
    from tessera_adapters.rc_column_workflow import run_rc_column_nominal_workflow
    from tessera_core.aci318_interaction import ACI318NominalInteractionGrid

    principal = "tessera-rc-column-runtime"
    authorization = AuthorizationService({
        principal: AuthorizationGrant(
            principal_id=principal,
            operations=frozenset({"rc_column.nominal_cloud.reconcile"}),
            scopes=frozenset({"execute"}),
        )
    })
    ledger_path = tmp_path / "cc001-failed-calculation.sqlite"
    gate = CALRCColumnNominalGate(
        ledger_path, authorization_service=authorization, principal_id=principal
    )

    def fail_calculation(*args, **kwargs):
        raise RuntimeError("synthetic calculation failure")

    monkeypatch.setattr(workflow_module, "verify_nominal_interaction_cloud", fail_calculation)
    try:
        result = run_rc_column_nominal_workflow(
            gate=gate,
            project_id="CC-001",
            revision_id="REV-A",
            run_id="CC-001-E2E-FAIL-001",
            design=_design(),
            parameters=_parameters(),
            effective_length_evidence=rc_column_effective_length_evidence(),
            precheck_evidence={
                "code_basis_record_id": "SYNTHETIC-CODE-BASIS",
                "load_combination_record_id": "SYNTHETIC-LOAD-COMBINATION",
                "restraint_model_record_id": "SYNTHETIC-RESTRAINT-MODEL",
                "effective_height_record_id": "SYNTHETIC-EFFECTIVE-HEIGHT",
                "reinforcement_layout_record_id": "SYNTHETIC-REINFORCEMENT-LAYOUT",
                "cover_basis_record_id": "SYNTHETIC-COVER-BASIS",
                "concrete_material_record_id": "SYNTHETIC-CONCRETE-MATERIAL",
                "reinforcement_material_record_id": "SYNTHETIC-STEEL-MATERIAL",
            },
            grid=ACI318NominalInteractionGrid(
                neutral_axis_depths_mm=(100.0,),
                compression_angles_rad=(0.0,),
            ),
        )
        assert result["workflow_status"] == "FAILED"
        assert result["cal"]["cal_verdict"] == "FAIL"
        assert result["cal"]["cal_closure_valid"] is True
        events, integrity = read_cal_events(ledger_path)
        assert integrity.valid
        assert [e.payload["verdict"] for e in events
                if e.event_type == "cal.external.verified"] == ["FAIL"]
    finally:
        gate.close()



def test_cal_rc_column_pointwise_phi_is_separate_admitted_operation(tmp_path):
    from math import pi
    from test_aci318_section import _design, _parameters
    from tessera_adapters.cal_rc_column_engine import CALRCColumnNominalGate
    from tessera_adapters.rc_column_workflow import run_rc_column_phi_cal_workflow
    from tessera_core.aci318_design_phi import (
        ACI318PointDesignPhiInput, evaluate_aci318_25_cloud_phi_candidate,
    )
    from tessera_core.aci318_interaction import (
        ACI318NominalInteractionGrid, generate_nominal_interaction_cloud,
    )

    principal = "tessera-rc-column-runtime"
    authorization = AuthorizationService({
        principal: AuthorizationGrant(
            principal_id=principal,
            operations=frozenset({
                "rc_column.nominal_cloud.reconcile",
                "rc_column.pointwise_phi.reconcile",
            }),
            scopes=frozenset({"execute"}),
        )
    })
    ledger_path = tmp_path / "cal-rc-column-phi.sqlite"
    gate = CALRCColumnNominalGate(
        ledger_path, authorization_service=authorization, principal_id=principal
    )
    design, parameters = _design(), _parameters()
    grid = ACI318NominalInteractionGrid(
        neutral_axis_depths_mm=(50.0, 200.0, 500.0),
        compression_angles_rad=(0.0, pi / 4, pi / 2),
    )
    cloud = generate_nominal_interaction_cloud(
        design, parameters=parameters, grid=grid
    )
    assumptions = ACI318PointDesignPhiInput(
        yield_strain_limit=0.0023,
        transverse_reinforcement="OTHER",
        use_compression_controlled_phi_in_transition=False,
        balanced_nominal_axial_strength_kN=1800.0,
        one_tenth_fc_ag_kN=480.0,
        nonprestressed_member=True,
    )
    production_phi = evaluate_aci318_25_cloud_phi_candidate(
        cloud, assumptions=assumptions
    )
    try:
        result = run_rc_column_phi_cal_workflow(
            gate=gate, project_id="CC-001", revision_id="REV-A",
            run_id="CC-001-PHI-CAL-001", design=design, parameters=parameters,
            nominal_cloud=cloud, phi_assumptions=assumptions,
            production_phi=production_phi,
        )
        assert result["workflow_status"] == "VERIFIED_POINTWISE_PHI_PARITY", result
        assert result["admission"]["operation"] == "rc_column.pointwise_phi.reconcile"
        assert result["admission"]["verifier_id"] == "tessera.rc-column.pointwise-phi-independent-parity"
        assert result["cal"]["cal_verdict"] == "PASS"
        assert result["cal"]["cal_closure_valid"] is True
        assert result["phi_evidence"]["verification_status"] == "PASS"
        assert result["calculation_status"] == "CANDIDATE_NOT_CODE_APPROVED"
        assert result["aci_code_compliance"] == "NOT_ASSESSED"
        assert result["engineer_approval"] == "REQUIRED"
        events, integrity = read_cal_events(ledger_path)
        assert integrity.valid
        assert [e.payload["verdict"] for e in events
                if e.event_type == "cal.external.verified"] == ["PASS"]
    finally:
        gate.close()


def test_slenderness_unit_boundary_is_verified_through_existing_cal_operation(tmp_path):
    from tessera_adapters.cal_rc_column_engine import CALRCColumnNominalGate
    from tessera_adapters.rc_column_slenderness_unit_workflow import (
        run_slenderness_unit_boundary_workflow,
    )
    principal = "tessera-rc-column-runtime"
    authorization = AuthorizationService({
        principal: AuthorizationGrant(
            principal_id=principal,
            operations=frozenset({"rc_column.nominal_cloud.reconcile"}),
            scopes=frozenset({"execute"}),
        )
    })
    ledger_path = tmp_path / "cal-slenderness-units.sqlite"
    gate = CALRCColumnNominalGate(
        ledger_path, authorization_service=authorization, principal_id=principal
    )
    try:
        result = run_slenderness_unit_boundary_workflow(
            gate=gate, project_id="CC-001", revision_id="REV-A",
            run_id="CC-001-UNIT-001",
            axis_input={
                "axis":"X", "frame_classification":"BRACED",
                "unsupported_length":{"value":3.0,"unit":"m"},
                "effective_length_factor":1.0,
                "radius_of_gyration":{"value":120.0,"unit":"mm"},
                "end_moment_1_kNm":-10.0,"end_moment_2_kNm":20.0,
                "transverse_load_between_supports":False,
                "source_record_id":"MODEL-X","review_record_id":"REVIEW-X",
            },
        )
        assert result["workflow_status"] == "VERIFIED_UNIT_NORMALIZATION", result
        assert result["normalized_axis_input"]["unsupported_length_mm"] == 3000.0
        assert result["cal"]["cal_verdict"] == "PASS"
        assert result["cal"]["cal_closure_valid"] is True
        assert result["cal"]["evidence"]["verification_scope"] == "UNIT_NORMALIZATION_PARITY_ONLY"
        assert result["aci_code_compliance"] == "NOT_ASSESSED"
        assert result["design_release"] == "BLOCKED"
        events, integrity = read_cal_events(ledger_path)
        assert integrity.valid
        assert [e.payload["verdict"] for e in events
                if e.event_type == "cal.external.verified"] == ["PASS"]
    finally:
        gate.close()


def test_axis_slenderness_screen_is_separately_admitted_and_independently_verified(tmp_path):
    from tessera_adapters.cal_rc_column_engine import CALRCColumnNominalGate
    from tessera_adapters.rc_column_slenderness_screen_workflow import (
        run_rc_column_slenderness_screen_workflow,
    )
    principal = "tessera-rc-column-runtime"
    authorization = AuthorizationService({
        principal: AuthorizationGrant(
            principal_id=principal,
            operations=frozenset({
                "rc_column.nominal_cloud.reconcile",
                "rc_column.slenderness.screen.reconcile",
            }),
            scopes=frozenset({"execute"}),
        )
    })
    ledger_path = tmp_path / "cal-slenderness-screen.sqlite"
    gate = CALRCColumnNominalGate(
        ledger_path, authorization_service=authorization, principal_id=principal,
    )
    try:
        result = run_rc_column_slenderness_screen_workflow(
            gate=gate, project_id="CC-001", revision_id="REV-A",
            run_id="CC-001-SLENDERNESS-SCREEN-001",
            axis_input={
                "axis":"X", "frame_classification":"BRACED",
                "unsupported_length_mm":3000.0, "effective_length_factor":1.0,
                "radius_method":"RECTANGULAR_030H",
                "dimension_in_axis_direction_mm":400.0,
                "end_moment_1_kNm":-10.0, "end_moment_2_kNm":20.0,
                "transverse_load_between_supports":False,
                "source_record_id":"MODEL-X", "review_record_id":"REVIEW-X",
            },
        )
        assert result["workflow_status"] == "VERIFIED_SCREEN_PARITY", result
        assert result["admission"]["operation"] == "rc_column.slenderness.screen.reconcile"
        assert result["admission"]["verifier_id"] == "tessera.rc-column.slenderness-screen-independent-parity"
        assert result["screen_result"]["slenderness_ratio"] == pytest.approx(25.0)
        assert result["screen_result"]["governing_limit"] == pytest.approx(28.0)
        assert result["engineering_screen_status"] == "SCREENED_NEGLECT"
        assert result["cal"]["cal_verdict"] == "PASS"
        assert result["cal"]["cal_closure_valid"] is True
        assert result["cal"]["evidence"]["verification_scope"] == (
            "INDEPENDENT_SLENDERNESS_SCREEN_ARITHMETIC_PARITY"
        )
        assert result["aci_code_compliance"] == "NOT_ASSESSED"
        assert result["aci_rule_source_review"] == "NOT_CONFIRMED"
        assert result["design_release"] == "BLOCKED"
        events, integrity = read_cal_events(ledger_path)
        assert integrity.valid
        assert [e.payload["verdict"] for e in events
                if e.event_type == "cal.external.verified"] == ["PASS"]
    finally:
        gate.close()


def test_slenderness_screen_abstention_is_preserved_even_when_parity_verifies(tmp_path):
    from tessera_adapters.cal_rc_column_engine import CALRCColumnNominalGate
    from tessera_adapters.rc_column_slenderness_screen_workflow import (
        run_rc_column_slenderness_screen_workflow,
    )
    principal = "tessera-rc-column-runtime"
    authorization = AuthorizationService({
        principal: AuthorizationGrant(
            principal_id=principal,
            operations=frozenset({"rc_column.slenderness.screen.reconcile"}),
            scopes=frozenset({"execute"}),
        )
    })
    gate = CALRCColumnNominalGate(
        tmp_path / "cal-slenderness-screen-abstain.sqlite",
        authorization_service=authorization, principal_id=principal,
    )
    try:
        result = run_rc_column_slenderness_screen_workflow(
            gate=gate, project_id="CC-001", revision_id="REV-A",
            run_id="CC-001-SLENDERNESS-ABSTAIN-001",
            axis_input={
                "axis":"X", "frame_classification":"BRACED",
                "unsupported_length_mm":3000.0, "effective_length_factor":1.0,
                "radius_method":"RECTANGULAR_030H",
                "dimension_in_axis_direction_mm":400.0,
                "end_moment_1_kNm":-20.0, "end_moment_2_kNm":20.0,
                "transverse_load_between_supports":False,
                "source_record_id":"MODEL-X", "review_record_id":"REVIEW-X",
            },
        )
        assert result["cal"]["cal_verdict"] == "PASS"
        assert result["engineering_screen_status"] == "ABSTAIN"
        assert result["screen_result"]["reason_codes"] == (
            "SLENDERNESS_MOMENT_RATIO_LOWER_BOUND_REQUIRES_REVIEW",
        )
        assert result["design_release"] == "BLOCKED"
    finally:
        gate.close()
