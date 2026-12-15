"""Versioned, headless structural production workflow for Tessera M3.

The demonstration is a parametric three-member 2D truss. It connects immutable
project revisions, OpenSeesPy, an independent direct-stiffness reference,
CAL reconciliation, quantities and revision-bound evidence.
It is an integration fixture, not a design-code checker.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import json
import math
import platform
import sys

from tessera_adapters.opensees_truss import direct_stiffness, run_opensees
from tessera_core.assurance import (
    create_evidence_record,
    stable_digest,
    verify_evidence_record,
    verify_structural_results,
)
from tessera_core.candidate_manifest import (
    CandidateManifestError,
    validate_candidate_manifest,
)
from tessera_core.candidate_manifest_lifecycle import CandidateManifestLifecycle
from tessera_core.execution_envelope import create_execution_envelope
from tessera_core.workflow import ExecutionLedger, SQLiteWorkflowCache, TaskDef, WorkflowEngine


PROJECT_SCHEMA = "TESSERA-STRUCTURAL-PROJECT-0.1"
SOLVER_IDENTITY = {"name": "OpenSeesPy", "version": "3.8.0.0"}
CAL_RULESET = {
    "name": "truss-independent-reconciliation",
    "version": "0.1",
    "displacement_tolerance_m": 1e-10,
    "reaction_tolerance_N": 1e-5,
    "axial_force_tolerance_N": 1e-5,
}


def make_truss_snapshot(
    *, span_m=4.0, rise_m=3.0, area_m2=0.001,
    elastic_modulus_pa=200e9, load_N=100_000.0,
    steel_density_kg_m3=7850.0,
):
    """Create a JSON-compatible project snapshot with separated structure/load."""
    structure = {
        "span_m": span_m,
        "rise_m": rise_m,
        "area_m2": area_m2,
        "elastic_modulus_pa": elastic_modulus_pa,
        "steel_density_kg_m3": steel_density_kg_m3,
    }
    load_case = {"load_N": load_N, "load_node": 3, "direction": "GLOBAL_Y_NEGATIVE"}
    _validate_structure(structure)
    _validate_load_case(load_case)
    return {
        "schema": PROJECT_SCHEMA,
        "objects": {
            "TRUSS-STRUCTURE": {
                "object_type": "STRUCTURAL_SYSTEM",
                "payload": structure,
            },
            "LOAD-CASE-01": {
                "object_type": "LOAD_CASE",
                "payload": load_case,
            },
        },
    }


def _finite_positive(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be numeric")
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be positive and finite")
    return float(value)


def _validate_structure(structure):
    required = (
        "span_m", "rise_m", "area_m2", "elastic_modulus_pa",
        "steel_density_kg_m3",
    )
    if not isinstance(structure, dict) or set(structure) != set(required):
        raise ValueError(f"Structure must contain exactly {sorted(required)}")
    for name in required:
        _finite_positive(structure[name], name)


def _validate_load_case(load_case):
    if not isinstance(load_case, dict):
        raise TypeError("Load case must be a mapping")
    if load_case.get("load_node") != 3:
        raise ValueError("The demonstration load must act at apex node 3")
    if load_case.get("direction") != "GLOBAL_Y_NEGATIVE":
        raise ValueError("Unsupported load direction")
    _finite_positive(load_case.get("load_N"), "load_N")


def build_truss_model(structure):
    """Generate the analytical model from the versioned structural parameters."""
    _validate_structure(structure)
    span = float(structure["span_m"])
    rise = float(structure["rise_m"])
    area = float(structure["area_m2"])
    return {
        "nodes": {1: (0.0, 0.0), 2: (span, 0.0), 3: (span / 2.0, rise)},
        "members": [
            {"id": 1, "i": 1, "j": 2, "area": area, "role": "BOTTOM_CHORD"},
            {"id": 2, "i": 1, "j": 3, "area": area, "role": "LEFT_DIAGONAL"},
            {"id": 3, "i": 2, "j": 3, "area": area, "role": "RIGHT_DIAGONAL"},
        ],
        "E": float(structure["elastic_modulus_pa"]),
        "supports": {1: (1, 1), 2: (0, 1)},
        "load_node": 3,
    }


def calculate_steel_quantities(model, density_kg_m3):
    """Calculate gross member volume and mass from generated geometry."""
    density = _finite_positive(density_kg_m3, "steel_density_kg_m3")
    member_rows = []
    total_volume = 0.0
    for member in model["members"]:
        xi, yi = model["nodes"][member["i"]]
        xj, yj = model["nodes"][member["j"]]
        length = math.hypot(xj - xi, yj - yi)
        volume = float(member["area"]) * length
        if not math.isfinite(volume) or volume <= 0:
            raise ValueError(f"Invalid gross volume for member {member['id']}")
        member_rows.append({
            "member_id": member["id"],
            "role": member["role"],
            "length_m": length,
            "area_m2": float(member["area"]),
            "gross_volume_m3": volume,
            "mass_kg": volume * density,
        })
        total_volume += volume
    return {
        "method": "gross_prismatic_member_volume",
        "member_quantities": member_rows,
        "total_gross_volume_m3": total_volume,
        "total_steel_mass_kg": total_volume * density,
        "density_kg_m3": density,
        "exclusions": [
            "connections and gusset plates",
            "welds and bolts",
            "cutting waste and fabrication allowances",
            "coatings and secondary steel",
        ],
    }


class TrussProductionWorkflow:
    """Reusable M3 workflow; each run binds to one immutable project revision."""

    def __init__(self, version_store, project_id, branch="main", cal_gate=None):
        self.store = version_store
        self.project_id = project_id
        self.branch = branch
        self.cal_gate = cal_gate
        self.manifest_lifecycle = CandidateManifestLifecycle(version_store.db)
        self.engine = WorkflowEngine(
            ledger=ExecutionLedger(connection=version_store.db),
            cache_backend=SQLiteWorkflowCache(version_store.db),
        )
        self.call_counts = {}
        self._build_tasks()

    @staticmethod
    def _validated_structure_input(value):
        _validate_structure(value)
        return deepcopy(value)

    @staticmethod
    def _validated_load_input(value):
        _validate_load_case(value)
        return deepcopy(value)

    def _counted(self, name, handler):
        self.call_counts[name] = 0

        def wrapped(context):
            self.call_counts[name] += 1
            return handler(context)

        return wrapped

    def _build_tasks(self):
        add = self.engine.add_task
        add(TaskDef(
            "STRUCTURE_INPUT", "project_structure_input", "1",
            "tessera-m3-0.1", {}, lambda ctx: deepcopy(ctx["inputs"]),
        ))
        add(TaskDef(
            "LOAD_INPUT", "project_load_input", "1",
            "tessera-m3-0.1", {}, lambda ctx: self._validated_load_input(ctx["inputs"]),
        ))
        add(TaskDef(
            "MODEL", "parametric_truss_generation", "1",
            "tessera-m3-0.1", {},
            self._counted("model", lambda ctx: build_truss_model(
                ctx["upstream"]["STRUCTURE_INPUT"]
            )),
        ))
        add(TaskDef(
            "CAL_ADMISSION", "cal_external_execution_admission", "1",
            "cal-sidecar-0.1", {},
            self._counted("cal_admission", self._admit_and_gate),
        ))
        add(TaskDef(
            "SOLVER", "openseespy_truss_analysis", "1",
            "openseespy-3.8.0.0", {},
            self._counted("solver", lambda ctx: run_opensees(
                ctx["upstream"]["MODEL"],
                ctx["upstream"]["LOAD_INPUT"]["load_N"],
            )),
        ))
        add(TaskDef(
            "REFERENCE", "independent_direct_stiffness", "1",
            "numpy-direct-stiffness", {},
            self._counted("reference", lambda ctx: direct_stiffness(
                ctx["upstream"]["MODEL"],
                ctx["upstream"]["LOAD_INPUT"]["load_N"],
            )),
        ))
        add(TaskDef(
            "QUANTITIES", "gross_steel_quantity_takeoff", "1",
            "tessera-quantity-0.1", {},
            self._counted("quantities", lambda ctx: calculate_steel_quantities(
                ctx["upstream"]["MODEL"],
                ctx["upstream"]["STRUCTURE_INPUT"]["steel_density_kg_m3"],
            )),
        ))
        add(TaskDef(
            "CAL", "independent_solver_reconciliation", "1",
            "cal-rules-0.1", {},
            self._counted("cal", self._verify_and_gate),
        ))
        add(TaskDef(
            "EVIDENCE", "revision_bound_cal_evidence", "1",
            "cal-evidence-0.1", {},
            self._counted("evidence", self._create_and_record_evidence),
        ))
        add(TaskDef(
            "REPORT", "engineering_review_report", "1",
            "tessera-report-0.1", {},
            self._counted("report", self._make_report),
        ))

        for upstream, downstream in (
            ("STRUCTURE_INPUT", "MODEL"),
            ("MODEL", "CAL_ADMISSION"), ("LOAD_INPUT", "CAL_ADMISSION"),
            ("CAL_ADMISSION", "SOLVER"), ("CAL_ADMISSION", "REFERENCE"),
            ("MODEL", "SOLVER"), ("LOAD_INPUT", "SOLVER"),
            ("MODEL", "REFERENCE"), ("LOAD_INPUT", "REFERENCE"),
            ("MODEL", "QUANTITIES"), ("STRUCTURE_INPUT", "QUANTITIES"),
            ("CAL_ADMISSION", "CAL"), ("MODEL", "CAL"),
            ("SOLVER", "CAL"), ("REFERENCE", "CAL"),
            ("CAL", "EVIDENCE"), ("MODEL", "EVIDENCE"),
            ("SOLVER", "EVIDENCE"), ("REFERENCE", "EVIDENCE"),
            ("LOAD_INPUT", "EVIDENCE"), ("QUANTITIES", "EVIDENCE"),
            ("EVIDENCE", "REPORT"), ("QUANTITIES", "REPORT"),
            ("CAL", "REPORT"),
        ):
            self.engine.depends_on(upstream, downstream)

    def _admit_and_gate(self, context):
        if self.cal_gate is None:
            return {"status": "ADMITTED", "mode": "local"}
        model = context["upstream"]["MODEL"]
        load_case = context["upstream"]["LOAD_INPUT"]
        tolerances = {
            "displacement_m": CAL_RULESET["displacement_tolerance_m"],
            "reaction_N": CAL_RULESET["reaction_tolerance_N"],
            "axial_force_N": CAL_RULESET["axial_force_tolerance_N"],
        }
        admission = self.cal_gate.admit(
            project_id=self.project_id,
            revision_id=self._active_revision_id,
            run_id=self._active_run_id,
            model_fingerprint=stable_digest(model),
            model=model,
            load_case=load_case,
            tolerances=tolerances,
        )
        if admission["status"] != "ADMITTED":
            raise RuntimeError(
                "CAL_ADMISSION_REJECTED: "
                + admission.get("cal_reason", "CAL did not admit external execution")
            )
        return admission

    def _verify_and_gate(self, context):
        solver = context["upstream"]["SOLVER"]
        reference = context["upstream"]["REFERENCE"]
        tolerances = {
            "displacement_m": CAL_RULESET["displacement_tolerance_m"],
            "reaction_N": CAL_RULESET["reaction_tolerance_N"],
            "axial_force_N": CAL_RULESET["axial_force_tolerance_N"],
        }
        if self.cal_gate is None:
            verification = verify_structural_results(
                solver, reference,
                displacement_tolerance_m=tolerances["displacement_m"],
                reaction_tolerance_N=tolerances["reaction_N"],
                axial_force_tolerance_N=tolerances["axial_force_N"],
            )
        else:
            verification = self.cal_gate.verify(
                admission=context["upstream"]["CAL_ADMISSION"],
                solver_result=solver,
                reference_result=reference,
                tolerances=tolerances,
            )
        if verification["status"] != "VERIFICATION_PASSED":
            raise RuntimeError(
                "CAL_GATE_REJECTED: " + verification.get("cal_reason", "structural reconciliation failed")
            )
        return verification

    def _create_and_record_evidence(self, context):
        model = context["upstream"]["MODEL"]
        load_case = context["upstream"]["LOAD_INPUT"]
        quantities = context["upstream"]["QUANTITIES"]
        verification = context["upstream"]["CAL"]
        revision_id = self._active_revision_id
        run_id = self._active_run_id
        model_fp = stable_digest(model)
        solver_fp = stable_digest(SOLVER_IDENTITY)
        rules_fp = stable_digest(CAL_RULESET)
        result_fp = stable_digest({
            "solver": context["upstream"]["SOLVER"],
            "reference": context["upstream"]["REFERENCE"],
            "quantities": quantities,
            "verification": verification,
        })
        record = create_evidence_record(
            project_id=self.project_id,
            revision_id=revision_id,
            model_fingerprint=model_fp,
            solver_identity=SOLVER_IDENTITY,
            verification=verification,
            run_id=run_id,
            context_fingerprints={
                "load_case": stable_digest(load_case),
                "quantities": stable_digest(quantities),
                "rules": rules_fp,
            },
        )
        execution_id = self.store.record_execution(
            project_id=self.project_id,
            revision_id=revision_id,
            run_id=run_id,
            model_fingerprint=model_fp,
            solver_fingerprint=solver_fp,
            rules_fingerprint=rules_fp,
            result_fingerprint=result_fp,
        )
        if self._active_candidate_manifest is not None:
            self.manifest_lifecycle.bind_execution(
                execution_id, self._active_candidate_manifest
            )
        provenance = self.manifest_lifecycle.recorded_manifest(execution_id)

        node_implementations = [
            {"node_id": "model", "type_id": "structural.truss-model", "type_version": "1",
             "implementation_ref": "tessera.production:build_truss_model@1"},
            {"node_id": "cal-admission", "type_id": "assurance.admission", "type_version": "1",
             "implementation_ref": "tessera.production:_admit_and_gate@1"},
            {"node_id": "solver", "type_id": "structural.solve", "type_version": "1",
             "implementation_ref": "tessera_adapters.opensees_truss:run_opensees@3.8.0.0"},
            {"node_id": "reference", "type_id": "structural.reference", "type_version": "1",
             "implementation_ref": "tessera_adapters.opensees_truss:direct_stiffness@1"},
            {"node_id": "quantities", "type_id": "structural.quantities", "type_version": "1",
             "implementation_ref": "tessera.production:calculate_steel_quantities@1"},
            {"node_id": "verification", "type_id": "assurance.reconciliation", "type_version": "1",
             "implementation_ref": "tessera.production:_verify_and_gate@1"},
            {"node_id": "evidence", "type_id": "assurance.evidence", "type_version": "1",
             "implementation_ref": "tessera.production:_create_and_record_evidence@1"},
        ]
        graph_fingerprint = stable_digest({
            "graph_id": "M3-TRUSS-PRODUCTION",
            "node_implementations": node_implementations,
        })
        cal_verdict = verification.get("cal_verdict", "ABSTAIN")
        if cal_verdict not in {"NOT_REQUIRED", "PASS", "FAIL", "ABSTAIN"}:
            cal_verdict = "ABSTAIN"
        cal_refs = verification.get("cal_evidence_refs", [])
        if not isinstance(cal_refs, list):
            cal_refs = []
        envelope = create_execution_envelope(
            schema="TESSERA-EXECUTION-ENVELOPE-0.1",
            execution_id=execution_id,
            project_id=self.project_id,
            revision_id=revision_id,
            revision_fingerprint=self.store.get_revision(revision_id)["snapshot_fingerprint"],
            graph_id="M3-TRUSS-PRODUCTION",
            graph_fingerprint=graph_fingerprint,
            node_implementations=node_implementations,
            input_hash=stable_digest({
                "structure": self.store.get_revision(revision_id)["snapshot"]["objects"]["TRUSS-STRUCTURE"]["payload"],
                "load_case": load_case,
            }),
            output_hash=result_fp,
            environment={
                "runtime": f"CPython {platform.python_version()}",
                "platform": f"{sys.platform}-{platform.machine()}",
            },
            started_at=self._active_started_at,
            completed_at=datetime.now(timezone.utc).isoformat(),
            execution_status="SUCCEEDED",
            cal_verdict=cal_verdict,
            cal_evidence_refs=cal_refs,
        )
        self.store.attach_execution_envelope(execution_id, envelope)
        binding_receipt = None
        binding_status = {"status": "UNKNOWN", "reason": "MANIFEST_BINDING_MISSING"}
        if provenance["status"] == "BOUND":
            binding_receipt = self.manifest_lifecycle.bind_execution_candidate(
                execution_id, envelope
            )
            binding_status = self.manifest_lifecycle.recorded_execution_candidate_binding(
                execution_id, self.store.get_execution_envelope(execution_id)
            )
        self.store.attach_evidence(
            execution_id, f"EVIDENCE-{run_id}", record["integrity_sha256"]
        )
        return {
            "record": record,
            "execution_id": execution_id,
            "integrity_valid": verify_evidence_record(record),
            "execution_status": self.store.execution_status(
                execution_id, branch=self.branch
            )["status"],
            "candidate_provenance_status": provenance["status"],
            "candidate_manifest_sha256": provenance.get("manifest_sha256"),
            "execution_envelope_sha256": envelope["integrity_sha256"],
            "candidate_binding_status": binding_status["status"],
            "candidate_binding_sha256": (
                binding_receipt["binding_sha256"] if binding_receipt else None
            ),
        }

    def _make_report(self, context):
        evidence = context["upstream"]["EVIDENCE"]
        cal = context["upstream"]["CAL"]
        quantities = context["upstream"]["QUANTITIES"]
        if not evidence["integrity_valid"] or evidence["execution_status"] != "CURRENT":
            raise RuntimeError("REPORT_GATE_REJECTED: evidence invalid or execution stale")
        return {
            "project_id": self.project_id,
            "revision_id": self._active_revision_id,
            "execution_id": evidence["execution_id"],
            "computation_status": "COMPUTATION_PASSED",
            "verification_status": cal["status"],
            "cal_verdict": cal.get("cal_verdict", "LOCAL_PROTOTYPE"),
            "cal_run_id": cal.get("cal_run_id"),
            "cal_ledger_head": cal.get("cal_ledger_head"),
            "cal_ledger_valid": cal.get("cal_ledger_valid"),
            "cal_closure_valid": cal.get("cal_closure_valid"),
            "evidence_status": "EVIDENCE_VALID",
            "candidate_provenance_status": evidence["candidate_provenance_status"],
            "candidate_binding_status": evidence["candidate_binding_status"],
            "candidate_binding_sha256": evidence["candidate_binding_sha256"],
            "execution_envelope_sha256": evidence["execution_envelope_sha256"],
            "approval_status": "AWAITING_ENGINEER",
            "release_status": "READY_FOR_ENGINEER_REVIEW",
            "quantity_summary": {
                "total_gross_volume_m3": quantities["total_gross_volume_m3"],
                "total_steel_mass_kg": quantities["total_steel_mass_kg"],
            },
            "evidence_sha256": evidence["record"]["integrity_sha256"],
            "quantity_method": quantities["method"],
            "quantity_exclusions": quantities["exclusions"],
        }

    def run(self, revision_id, run_id, *, candidate_manifest=None):
        revision = self.store.get_revision(revision_id)
        if revision["project_id"] != self.project_id:
            raise ValueError("Revision belongs to another project")
        head = self.store.branch_head(self.project_id, self.branch)
        if head["revision_id"] != revision_id:
            raise ValueError("Cannot execute a revision that is not the selected branch head")
        snapshot = revision["snapshot"]
        if snapshot.get("schema") != PROJECT_SCHEMA:
            raise ValueError("Unsupported structural project schema")
        objects = snapshot.get("objects")
        if not isinstance(objects, dict):
            raise ValueError("Project snapshot objects must be a mapping")
        try:
            structure = objects["TRUSS-STRUCTURE"]["payload"]
            load_case = objects["LOAD-CASE-01"]["payload"]
        except (KeyError, TypeError) as exc:
            raise ValueError("Project snapshot is missing required structural inputs") from exc
        self._active_candidate_manifest = None
        if candidate_manifest is not None:
            try:
                candidate_manifest = validate_candidate_manifest(candidate_manifest)
            except (CandidateManifestError, TypeError) as exc:
                raise ValueError("Candidate manifest is invalid") from exc
            expected_input_fingerprint = stable_digest({
                "structure": structure,
                "load_case": load_case,
            })
            expected_bindings = {
                "project_id": self.project_id,
                "revision_id": revision_id,
                "revision_fingerprint": revision["snapshot_fingerprint"],
                "input_fingerprint": expected_input_fingerprint,
            }
            mismatches = [
                key for key, value in expected_bindings.items()
                if candidate_manifest[key] != value
            ]
            if mismatches:
                raise ValueError(
                    "Candidate manifest does not match selected M3 candidate: "
                    + ", ".join(mismatches)
                )
            self._active_candidate_manifest = candidate_manifest

        self._active_revision_id = revision_id
        self._active_run_id = run_id
        self.engine.tasks["STRUCTURE_INPUT"].static_inputs = deepcopy(structure)
        self.engine.tasks["LOAD_INPUT"].static_inputs = deepcopy(load_case)
        self.engine.tasks["EVIDENCE"].static_inputs = {
            "revision_id": revision_id, "run_id": run_id,
        }
        # A governed CAL invocation is run-specific: do not reuse a prior
        # authorization/ledger closure merely because numerical inputs match.
        self.engine.tasks["CAL_ADMISSION"].static_inputs = (
            {"revision_id": revision_id, "run_id": run_id}
            if self.cal_gate is not None else {}
        )
        self.engine.tasks["CAL"].static_inputs = (
            {"revision_id": revision_id, "run_id": run_id}
            if self.cal_gate is not None else {}
        )
        # The manifest hash participates in every task cache key. A changed
        # solver/ruleset/dependency closure therefore invalidates all outputs,
        # not merely the final evidence/report nodes.
        manifest_hash = (
            self._active_candidate_manifest["manifest_sha256"]
            if self._active_candidate_manifest is not None else None
        )
        for task_id, task in self.engine.tasks.items():
            # These two nodes are the literal project inputs. Do not inject
            # provenance metadata into their payloads because their validators
            # intentionally require exact engineering input fields.
            if task_id in {"STRUCTURE_INPUT", "LOAD_INPUT"}:
                continue
            task.static_inputs = {
                **task.static_inputs,
                "_candidate_manifest_sha256": manifest_hash,
            }
        self._active_started_at = datetime.now(timezone.utc).isoformat()
        states = self.engine.run(run_id, revision_id=revision_id)
        report = self.engine.tasks["REPORT"].output if states.get("REPORT") == "SUCCEEDED" else None
        failures = self.engine.ledger.db.execute(
            "SELECT task_id,event_json FROM task_events WHERE run_id=? AND state='FAILED' ORDER BY event_id",
            (run_id,),
        ).fetchall()
        failure_details = {
            task_id: json.loads(event_json).get("details", {}).get("error")
            for task_id, event_json in failures
        }

        # A failed/blocked workflow still receives an immutable execution
        # identity and envelope. It never receives successful evidence.
        failed_execution = None
        if report is None and any(state in {"FAILED", "BLOCKED"} for state in states.values()):
            execution_status = (
                "FAILED" if any(state == "FAILED" for state in states.values())
                else "ABSTAINED"
            )
            model_output = self.engine.tasks["MODEL"].output
            model_fp = stable_digest(
                model_output if model_output is not None
                else {"task": "MODEL", "state": states.get("MODEL")}
            )
            solver_fp = stable_digest(SOLVER_IDENTITY)
            rules_fp = stable_digest(CAL_RULESET)
            failure_fp = stable_digest({
                "execution_status": execution_status,
                "task_states": states,
                "failure_details": failure_details,
            })
            existing_execution = self.store.db.execute(
                "SELECT execution_id FROM executions WHERE project_id=? AND run_id=?",
                (self.project_id, run_id),
            ).fetchone()
            if existing_execution is None:
                execution_id = self.store.record_execution(
                    project_id=self.project_id,
                    revision_id=revision_id,
                    run_id=run_id,
                    model_fingerprint=model_fp,
                    solver_fingerprint=solver_fp,
                    rules_fingerprint=rules_fp,
                    result_fingerprint=failure_fp,
                )
            else:
                # Evidence-finalization may fail after the successful path has
                # already created its immutable execution row.
                execution_id = existing_execution["execution_id"]
            if self._active_candidate_manifest is not None:
                self.manifest_lifecycle.bind_execution(
                    execution_id, self._active_candidate_manifest
                )
            provenance = self.manifest_lifecycle.recorded_manifest(execution_id)
            node_implementations = [
                {"node_id": "model", "type_id": "structural.truss-model", "type_version": "1",
                 "implementation_ref": "tessera.production:build_truss_model@1"},
                {"node_id": "cal-admission", "type_id": "assurance.admission", "type_version": "1",
                 "implementation_ref": "tessera.production:_admit_and_gate@1"},
                {"node_id": "solver", "type_id": "structural.solve", "type_version": "1",
                 "implementation_ref": "tessera_adapters.opensees_truss:run_opensees@3.8.0.0"},
                {"node_id": "reference", "type_id": "structural.reference", "type_version": "1",
                 "implementation_ref": "tessera_adapters.opensees_truss:direct_stiffness@1"},
                {"node_id": "quantities", "type_id": "structural.quantities", "type_version": "1",
                 "implementation_ref": "tessera.production:calculate_steel_quantities@1"},
                {"node_id": "verification", "type_id": "assurance.reconciliation", "type_version": "1",
                 "implementation_ref": "tessera.production:_verify_and_gate@1"},
                {"node_id": "evidence", "type_id": "assurance.evidence", "type_version": "1",
                 "implementation_ref": "tessera.production:_create_and_record_evidence@1"},
            ]
            graph_fingerprint = stable_digest({
                "graph_id": "M3-TRUSS-PRODUCTION",
                "node_implementations": node_implementations,
            })
            envelope = create_execution_envelope(
                schema="TESSERA-EXECUTION-ENVELOPE-0.1",
                execution_id=execution_id,
                project_id=self.project_id,
                revision_id=revision_id,
                revision_fingerprint=revision["snapshot_fingerprint"],
                graph_id="M3-TRUSS-PRODUCTION",
                graph_fingerprint=graph_fingerprint,
                node_implementations=node_implementations,
                input_hash=stable_digest({
                    "structure": structure,
                    "load_case": load_case,
                }),
                output_hash=None,
                environment={
                    "runtime": f"CPython {platform.python_version()}",
                    "platform": f"{sys.platform}-{platform.machine()}",
                },
                started_at=self._active_started_at,
                completed_at=datetime.now(timezone.utc).isoformat(),
                execution_status=execution_status,
                # A task failure is not proof of a CAL FAIL. Only an
                # authoritative CAL result may establish FAIL/PASS.
                cal_verdict="ABSTAIN",
                cal_evidence_refs=[],
            )
            try:
                # Never replace an envelope that was already immutably attached
                # before a later evidence/report task failed.
                envelope = self.store.get_execution_envelope(execution_id)
            except KeyError:
                self.store.attach_execution_envelope(execution_id, envelope)
            binding_receipt = None
            binding_status = "UNKNOWN"
            if provenance["status"] == "BOUND":
                binding_receipt = self.manifest_lifecycle.bind_execution_candidate(
                    execution_id, envelope
                )
                binding_status = self.manifest_lifecycle.recorded_execution_candidate_binding(
                    execution_id, self.store.get_execution_envelope(execution_id)
                )["status"]
            failed_execution = {
                "execution_id": execution_id,
                "execution_status": envelope["execution_status"],
                "execution_envelope_sha256": envelope["integrity_sha256"],
                "candidate_provenance_status": provenance["status"],
                "candidate_binding_status": binding_status,
                "candidate_binding_sha256": (
                    binding_receipt["binding_sha256"] if binding_receipt else None
                ),
                "evidence_created": False,
            }

        return {
            "run_id": run_id,
            "revision_id": revision_id,
            "task_states": states,
            "report": report,
            "failure_details": failure_details,
            "failed_execution": failed_execution,
            "call_counts": dict(self.call_counts),
        }
