"""Graph-native three-member truss vertical slice for Tessera.

This module exercises the canonical graph contract and GraphRuntime against the
existing OpenSeesPy adapter, independent direct-stiffness reference, external
CAL gate, immutable project revisions and evidence records. It is a workflow
integration fixture, not a structural design-code checker.
"""
from __future__ import annotations

import json
from typing import Any

from tessera_core import production
from tessera_core.assurance import (
    create_evidence_record,
    stable_digest,
    verify_evidence_record,
    verify_structural_results,
)
from tessera_core.graph_contract import GraphEdge, NodeInstance, NodeType, PortSpec, WorkflowGraph
from tessera_core.graph_runtime import GraphRuntime, NodeImplementation, NodeRegistry
from tessera_core.workflow import ExecutionLedger, SQLiteWorkflowCache, WorkflowEngine


def _object_port(name: str) -> PortSpec:
    return PortSpec(name, "object")


def build_truss_graph(snapshot: dict[str, Any], *, revision_id: str, run_id: str):
    """Build a fully connected, typed graph for one immutable project revision."""
    graph = WorkflowGraph(f"TRUSS-PRODUCTION:{revision_id}:{run_id}")

    definitions = (
        NodeType("project.snapshot", "1", "tessera.builtin.snapshot",
                 outputs=(_object_port("snapshot"),)),
        NodeType("project.structure", "1", "tessera.builtin.structure",
                 inputs=(_object_port("snapshot"),), outputs=(_object_port("structure"),)),
        NodeType("project.load_case", "1", "tessera.builtin.load_case",
                 inputs=(_object_port("snapshot"),), outputs=(_object_port("load_case"),)),
        NodeType("truss.model", "1", "tessera.production.truss_model",
                 inputs=(_object_port("structure"),), outputs=(_object_port("model"),)),
        NodeType("cal.admission", "1", "tessera.cal.structural_admission",
                 inputs=(_object_port("model"), _object_port("load_case")),
                 outputs=(_object_port("admission"),)),
        NodeType("solver.openseespy", "1", "tessera.adapter.openseespy_truss",
                 inputs=(_object_port("model"), _object_port("load_case"),
                         _object_port("admission")),
                 outputs=(_object_port("solver_result"),)),
        NodeType("reference.direct_stiffness", "1", "tessera.reference.direct_stiffness",
                 inputs=(_object_port("model"), _object_port("load_case"),
                         _object_port("admission")),
                 outputs=(_object_port("reference_result"),)),
        NodeType("quantity.steel", "1", "tessera.quantity.gross_steel",
                 inputs=(_object_port("model"), _object_port("structure")),
                 outputs=(_object_port("quantities"),)),
        NodeType("cal.reconciliation", "1", "tessera.cal.structural_reconciliation",
                 inputs=(_object_port("admission"), _object_port("solver_result"),
                         _object_port("reference_result")),
                 outputs=(_object_port("verification"),)),
        NodeType("cal.evidence", "1", "tessera.cal.revision_bound_evidence",
                 inputs=(_object_port("model"), _object_port("load_case"),
                         _object_port("solver_result"), _object_port("reference_result"),
                         _object_port("quantities"), _object_port("verification")),
                 outputs=(_object_port("evidence"),)),
        NodeType("report.engineer_review", "1", "tessera.report.engineer_review",
                 inputs=(_object_port("evidence"), _object_port("verification"),
                         _object_port("quantities")),
                 outputs=(_object_port("report"),)),
    )
    for definition in definitions:
        graph.register_type(definition)

    nodes = (
        NodeInstance("snapshot", "project.snapshot", "1",
                     config={"snapshot": snapshot}),
        NodeInstance("structure", "project.structure", "1"),
        NodeInstance("load_case", "project.load_case", "1"),
        NodeInstance("model", "truss.model", "1"),
        NodeInstance("admission", "cal.admission", "1",
                     config={"revision_id": revision_id, "run_id": run_id}),
        NodeInstance("solver", "solver.openseespy", "1"),
        NodeInstance("reference", "reference.direct_stiffness", "1"),
        NodeInstance("quantities", "quantity.steel", "1"),
        NodeInstance("verification", "cal.reconciliation", "1",
                     config={"revision_id": revision_id, "run_id": run_id}),
        NodeInstance("evidence", "cal.evidence", "1",
                     config={"revision_id": revision_id, "run_id": run_id}),
        NodeInstance("report", "report.engineer_review", "1"),
    )
    for node in nodes:
        graph.add_node(node)

    edges = (
        ("snapshot", "snapshot", "structure", "snapshot"),
        ("snapshot", "snapshot", "load_case", "snapshot"),
        ("structure", "structure", "model", "structure"),
        ("model", "model", "admission", "model"),
        ("load_case", "load_case", "admission", "load_case"),
        ("model", "model", "solver", "model"),
        ("load_case", "load_case", "solver", "load_case"),
        ("admission", "admission", "solver", "admission"),
        ("model", "model", "reference", "model"),
        ("load_case", "load_case", "reference", "load_case"),
        ("admission", "admission", "reference", "admission"),
        ("model", "model", "quantities", "model"),
        ("structure", "structure", "quantities", "structure"),
        ("admission", "admission", "verification", "admission"),
        ("solver", "solver_result", "verification", "solver_result"),
        ("reference", "reference_result", "verification", "reference_result"),
        ("model", "model", "evidence", "model"),
        ("load_case", "load_case", "evidence", "load_case"),
        ("solver", "solver_result", "evidence", "solver_result"),
        ("reference", "reference_result", "evidence", "reference_result"),
        ("quantities", "quantities", "evidence", "quantities"),
        ("verification", "verification", "evidence", "verification"),
        ("evidence", "evidence", "report", "evidence"),
        ("verification", "verification", "report", "verification"),
        ("quantities", "quantities", "report", "quantities"),
    )
    for source, source_port, target, target_port in edges:
        graph.connect(GraphEdge(source, source_port, target, target_port))
    graph.validate()
    return graph


def make_truss_registry(*, store, project_id: str, branch: str,
                        cal_gate=None, graph_fingerprint_ref: dict[str, str]):
    """Register only trusted, repository-owned node handlers."""
    registry = NodeRegistry()

    def register(type_id, version, implementation_ref, environment, handler):
        registry.register(NodeImplementation(
            type_id, version, implementation_ref, environment, handler
        ))

    def snapshot_node(inputs, config):
        return {"snapshot": config["snapshot"]}

    def structure_node(inputs, config):
        snapshot = inputs["snapshot"]
        if snapshot.get("schema") != production.PROJECT_SCHEMA:
            raise ValueError("Unsupported structural project schema")
        try:
            structure = snapshot["objects"]["TRUSS-STRUCTURE"]["payload"]
        except (KeyError, TypeError) as exc:
            raise ValueError("Project snapshot is missing TRUSS-STRUCTURE") from exc
        return {"structure": production.TrussProductionWorkflow._validated_structure_input(structure)}

    def load_node(inputs, config):
        try:
            load_case = inputs["snapshot"]["objects"]["LOAD-CASE-01"]["payload"]
        except (KeyError, TypeError) as exc:
            raise ValueError("Project snapshot is missing LOAD-CASE-01") from exc
        return {"load_case": production.TrussProductionWorkflow._validated_load_input(load_case)}

    def model_node(inputs, config):
        return {"model": production.build_truss_model(inputs["structure"])}

    def admission_node(inputs, config):
        tolerances = {
            "displacement_m": production.CAL_RULESET["displacement_tolerance_m"],
            "reaction_N": production.CAL_RULESET["reaction_tolerance_N"],
            "axial_force_N": production.CAL_RULESET["axial_force_tolerance_N"],
        }
        if cal_gate is None:
            admission = {
                "status": "ADMITTED", "cal_verdict": "LOCAL_PROTOTYPE",
                "run_id": config["run_id"],
            }
        else:
            admission = cal_gate.admit(
                project_id=project_id,
                revision_id=config["revision_id"],
                run_id=config["run_id"],
                model_fingerprint=stable_digest(inputs["model"]),
                model=inputs["model"],
                load_case=inputs["load_case"],
                tolerances=tolerances,
            )
        if admission.get("status") != "ADMITTED":
            raise RuntimeError(
                "CAL_ADMISSION_REJECTED: "
                + str(admission.get("cal_reason", admission.get("status")))
            )
        return {"admission": admission}

    def solver_node(inputs, config):
        if inputs["admission"].get("status") != "ADMITTED":
            raise RuntimeError("Solver dispatch requires CAL admission")
        return {"solver_result": production.run_opensees(
            inputs["model"], inputs["load_case"]["load_N"]
        )}

    def reference_node(inputs, config):
        if inputs["admission"].get("status") != "ADMITTED":
            raise RuntimeError("Reference execution requires CAL admission")
        return {"reference_result": production.direct_stiffness(
            inputs["model"], inputs["load_case"]["load_N"]
        )}

    def quantity_node(inputs, config):
        return {"quantities": production.calculate_steel_quantities(
            inputs["model"], inputs["structure"]["steel_density_kg_m3"]
        )}

    def reconciliation_node(inputs, config):
        tolerances = {
            "displacement_m": production.CAL_RULESET["displacement_tolerance_m"],
            "reaction_N": production.CAL_RULESET["reaction_tolerance_N"],
            "axial_force_N": production.CAL_RULESET["axial_force_tolerance_N"],
        }
        if cal_gate is None:
            verification = verify_structural_results(
                inputs["solver_result"], inputs["reference_result"],
                displacement_tolerance_m=tolerances["displacement_m"],
                reaction_tolerance_N=tolerances["reaction_N"],
                axial_force_tolerance_N=tolerances["axial_force_N"],
            )
        else:
            verification = cal_gate.verify(
                admission=inputs["admission"],
                solver_result=inputs["solver_result"],
                reference_result=inputs["reference_result"],
                tolerances=tolerances,
            )
        if verification.get("status") != "VERIFICATION_PASSED":
            raise RuntimeError(
                "CAL_RECONCILIATION_REJECTED: "
                + str(verification.get("cal_reason", verification.get("status")))
            )
        return {"verification": verification}

    def evidence_node(inputs, config):
        revision_id = config["revision_id"]
        run_id = config["run_id"]
        graph_fp = graph_fingerprint_ref["value"]
        model_fp = stable_digest(inputs["model"])
        solver_fp = stable_digest(production.SOLVER_IDENTITY)
        rules_fp = stable_digest(production.CAL_RULESET)
        result_fp = stable_digest({
            "solver": inputs["solver_result"],
            "reference": inputs["reference_result"],
            "quantities": inputs["quantities"],
            "verification": inputs["verification"],
            "graph_fingerprint": graph_fp,
        })
        record = create_evidence_record(
            project_id=project_id,
            revision_id=revision_id,
            model_fingerprint=model_fp,
            solver_identity=production.SOLVER_IDENTITY,
            verification=inputs["verification"],
            run_id=run_id,
            context_fingerprints={
                "load_case": stable_digest(inputs["load_case"]),
                "quantities": stable_digest(inputs["quantities"]),
                "rules": rules_fp,
                "solver_result": stable_digest(inputs["solver_result"]),
                "reference_result": stable_digest(inputs["reference_result"]),
                "result_bundle": result_fp,
                "graph_fingerprint": graph_fp,
            },
        )
        execution_id = store.record_execution(
            project_id=project_id,
            revision_id=revision_id,
            run_id=run_id,
            model_fingerprint=model_fp,
            solver_fingerprint=solver_fp,
            rules_fingerprint=rules_fp,
            result_fingerprint=result_fp,
        )
        store.attach_evidence(
            execution_id, f"EVIDENCE-{run_id}", record["integrity_sha256"]
        )
        status = store.execution_status(execution_id, branch=branch)["status"]
        if not verify_evidence_record(record) or status != "CURRENT":
            raise RuntimeError("EVIDENCE_GATE_REJECTED: invalid or stale evidence")
        return {"evidence": {
            "record": record,
            "execution_id": execution_id,
            "integrity_valid": True,
            "execution_status": status,
        }}

    def report_node(inputs, config):
        evidence = inputs["evidence"]
        if not evidence["integrity_valid"] or evidence["execution_status"] != "CURRENT":
            raise RuntimeError("REPORT_GATE_REJECTED: evidence invalid or stale")
        verification = inputs["verification"]
        return {"report": {
            "project_id": project_id,
            "revision_id": evidence["record"]["revision_id"],
            "execution_id": evidence["execution_id"],
            "graph_fingerprint": evidence["record"]["context_fingerprints"]["graph_fingerprint"],
            "computation_status": "COMPUTATION_PASSED",
            "verification_status": verification["status"],
            "cal_verdict": verification.get("cal_verdict", "LOCAL_PROTOTYPE"),
            "evidence_status": "EVIDENCE_VALID",
            "approval_status": "AWAITING_ENGINEER",
            "release_status": "READY_FOR_ENGINEER_REVIEW",
            "quantity_summary": {
                "total_gross_volume_m3": inputs["quantities"]["total_gross_volume_m3"],
                "total_steel_mass_kg": inputs["quantities"]["total_steel_mass_kg"],
            },
            "evidence_sha256": evidence["record"]["integrity_sha256"],
            "quantity_exclusions": inputs["quantities"]["exclusions"],
        }}

    implementations = (
        ("project.snapshot", "tessera.builtin.snapshot", "tessera-core-0.1", snapshot_node),
        ("project.structure", "tessera.builtin.structure", "tessera-core-0.1", structure_node),
        ("project.load_case", "tessera.builtin.load_case", "tessera-core-0.1", load_node),
        ("truss.model", "tessera.production.truss_model", "tessera-core-0.1", model_node),
        ("cal.admission", "tessera.cal.structural_admission", "cal-client-0.1", admission_node),
        ("solver.openseespy", "tessera.adapter.openseespy_truss", "openseespy-3.8.0.0", solver_node),
        ("reference.direct_stiffness", "tessera.reference.direct_stiffness", "numpy-direct-stiffness", reference_node),
        ("quantity.steel", "tessera.quantity.gross_steel", "tessera-quantity-0.1", quantity_node),
        ("cal.reconciliation", "tessera.cal.structural_reconciliation", "cal-client-0.1", reconciliation_node),
        ("cal.evidence", "tessera.cal.revision_bound_evidence", "cal-evidence-0.1", evidence_node),
        ("report.engineer_review", "tessera.report.engineer_review", "tessera-report-0.1", report_node),
    )
    for type_id, implementation_ref, environment, handler in implementations:
        register(type_id, "1", implementation_ref, environment, handler)
    return registry


class GraphTrussProductionWorkflow:
    """Execute one revision through GraphRuntime and the independent CAL gate."""

    def __init__(self, store, project_id: str, branch: str = "main", cal_gate=None):
        self.store = store
        self.project_id = project_id
        self.branch = branch
        self.cal_gate = cal_gate

    def run(self, revision_id: str, run_id: str):
        revision = self.store.get_revision(revision_id)
        if revision["project_id"] != self.project_id:
            raise ValueError("Revision belongs to another project")
        head = self.store.branch_head(self.project_id, self.branch)
        if head["revision_id"] != revision_id:
            raise ValueError("Cannot execute a revision that is not the selected branch head")
        snapshot = revision["snapshot"]
        graph = build_truss_graph(snapshot, revision_id=revision_id, run_id=run_id)
        graph_fp_ref = {"value": graph.fingerprint}
        registry = make_truss_registry(
            store=self.store, project_id=self.project_id, branch=self.branch,
            cal_gate=self.cal_gate, graph_fingerprint_ref=graph_fp_ref,
        )
        engine = WorkflowEngine(
            ledger=ExecutionLedger(connection=self.store.db),
            cache_backend=SQLiteWorkflowCache(self.store.db),
        )
        runtime = GraphRuntime(graph, registry, engine=engine)
        result = runtime.run(run_id, revision_id=revision_id)
        outputs = result["outputs"]
        report_output = outputs.get("report", {})
        failures = self.store.db.execute(
            "SELECT task_id,event_json FROM task_events WHERE run_id=? AND state='FAILED' ORDER BY event_id",
            (run_id,),
        ).fetchall()
        failure_details = {
            row["task_id"]: json.loads(row["event_json"]).get("details", {}).get("error")
            for row in failures
        }
        return {
            "run_id": run_id,
            "revision_id": revision_id,
            "graph_fingerprint": graph.fingerprint,
            "task_states": result["task_states"],
            "outputs": outputs,
            "report": report_output.get("report"),
            "failure_details": failure_details,
        }
