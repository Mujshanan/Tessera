"""Composable, project-bound structural nodes for the Tessera M3 truss slice.

Each node is an independently registered operation in the canonical graph.
The existing production workflow remains intact as a reference implementation;
this module makes its stages individually addressable without changing solver
or CAL semantics.
"""
from __future__ import annotations

from typing import Any

from tessera_core.assurance import (
    create_evidence_record,
    stable_digest,
    verify_evidence_record,
    verify_structural_results,
)
from tessera_core.graph_contract import (
    ExternalInputContract, GraphEdge, NodeInstance, NodeType, PortSpec, WorkflowGraph,
)
from tessera_core.graph_runtime import GraphRuntime, NodeImplementation, NodeRegistry
from tessera_core.structural_contracts import (
    CONTRACT_SCHEMA, classify_evidence_contract, contract_registry_fingerprint,
    load_and_classify_execution_evidence, validate_truss_inputs,
)
from tessera_core.production import (
    CAL_RULESET, PROJECT_SCHEMA, SOLVER_IDENTITY,
    _validate_load_case, _validate_structure,
    build_truss_model, calculate_steel_quantities,
)

REVISION_NODE = "project.revision.resolve"
MODEL_NODE = "structural.model.generate"
ADMISSION_NODE = "cal.execution.admit"
SOLVER_NODE = "structural.solver.openseespy"
REFERENCE_NODE = "structural.reference.direct-stiffness"
QUANTITY_NODE = "structural.quantity.gross-steel"
VERIFY_NODE = "cal.structural.verify"
EVIDENCE_NODE = "evidence.execution.create"
REPORT_NODE = "engineering.review.report"


def _port(name: str, data_type: str, domain: str) -> PortSpec:
    return PortSpec(name, data_type, domain=domain)


def build_truss_node_runtime(
    version_store: Any,
    project_id: str,
    revision_id: str,
    *,
    branch: str = "main",
    cal_gate: Any = None,
) -> GraphRuntime:
    """Build a nine-node graph pinned to one immutable project revision."""
    if not all(isinstance(v, str) and v.strip()
               for v in (project_id, revision_id, branch)):
        raise ValueError("project_id, revision_id and branch must be non-empty")

    pinned = version_store.get_revision(revision_id)
    if pinned["project_id"] != project_id:
        raise ValueError("Revision belongs to another project")
    snapshot_fp = pinned["snapshot_fingerprint"]
    node_contract_fp = contract_registry_fingerprint()

    graph = WorkflowGraph(
        f"structural-truss-nodes:{project_id}:{revision_id}",
        project_id=project_id,
        graph_revision=revision_id,
        source={
            "kind": "immutable-project-revision",
            "revision_id": revision_id,
            "snapshot_fingerprint": snapshot_fp,
            "revision_schema_version": pinned["schema_version"],
            "node_contract_schema": CONTRACT_SCHEMA,
            "node_contract_fingerprint": node_contract_fp,
        },
        metadata={"display_name": "Composable structural truss workflow"},
    )

    manifests = (
        NodeType(REVISION_NODE, "1", "tessera.project.revision-resolver/1",
            inputs=(_port("revision_id","string","project-revision"),
                    _port("run_id","string","execution")),
            outputs=(_port("context","object","project-execution-context"),),
            execution_class="io", required_capabilities=("project.version.read",),
            cal_policy="exempt", display_name="Resolve immutable revision"),
        NodeType(MODEL_NODE, "1", "tessera.structural.truss-model/1",
            inputs=(_port("context","object","project-execution-context"),),
            outputs=(_port("model_bundle","object","structural-model-bundle"),),
            execution_class="pure", cal_policy="exempt",
            display_name="Generate analytical model"),
        NodeType(ADMISSION_NODE, "1", "tessera.cal.execution-admission/1",
            inputs=(_port("context","object","project-execution-context"),
                    _port("model_bundle","object","structural-model-bundle")),
            outputs=(_port("admission","object","cal-admission"),),
            execution_class="external", required_capabilities=("cal.sidecar.admit",),
            cal_policy="exempt", display_name="Authorize solver dispatch"),
        NodeType(SOLVER_NODE, "1", "tessera.solver.openseespy-truss/1",
            inputs=(_port("model_bundle","object","structural-model-bundle"),
                    _port("admission","object","cal-admission")),
            outputs=(_port("solver_result","object","solver-result"),),
            execution_class="solver", required_capabilities=("solver.openseespy",),
            cal_policy="exempt", display_name="OpenSeesPy analysis"),
        NodeType(REFERENCE_NODE, "1", "tessera.reference.direct-stiffness/1",
            inputs=(_port("model_bundle","object","structural-model-bundle"),
                    _port("admission","object","cal-admission")),
            outputs=(_port("reference_result","object","independent-reference"),),
            execution_class="solver", required_capabilities=("solver.direct-stiffness",),
            cal_policy="exempt", display_name="Independent direct-stiffness solve"),
        NodeType(QUANTITY_NODE, "1", "tessera.quantity.gross-steel/1",
            inputs=(_port("model_bundle","object","structural-model-bundle"),),
            outputs=(_port("quantities","object","quantity-takeoff"),),
            execution_class="pure", cal_policy="exempt",
            display_name="Calculate gross steel quantities"),
        NodeType(VERIFY_NODE, "1", "tessera.cal.structural-reconciliation/1",
            inputs=(_port("context","object","project-execution-context"),
                    _port("model_bundle","object","structural-model-bundle"),
                    _port("admission","object","cal-admission"),
                    _port("solver_result","object","solver-result"),
                    _port("reference_result","object","independent-reference")),
            outputs=(_port("verification","object","cal-verification"),),
            execution_class="external", required_capabilities=("cal.sidecar.verify",),
            cal_policy="exempt", display_name="Reconcile solver and reference"),
        NodeType(EVIDENCE_NODE, "1", "tessera.evidence.execution-record/1",
            inputs=(_port("context","object","project-execution-context"),
                    _port("model_bundle","object","structural-model-bundle"),
                    _port("solver_result","object","solver-result"),
                    _port("reference_result","object","independent-reference"),
                    _port("quantities","object","quantity-takeoff"),
                    _port("verification","object","cal-verification")),
            outputs=(_port("evidence","object","revision-bound-evidence"),),
            execution_class="io", required_capabilities=("project.evidence.write",),
            cal_policy="exempt", display_name="Create immutable execution evidence"),
        NodeType(REPORT_NODE, "1", "tessera.engineering.review-report/1",
            inputs=(_port("context","object","project-execution-context"),
                    _port("quantities","object","quantity-takeoff"),
                    _port("verification","object","cal-verification"),
                    _port("evidence","object","revision-bound-evidence")),
            outputs=(_port("report","object","engineering-review-report"),),
            execution_class="pure", cal_policy="exempt",
            display_name="Prepare engineer review report"),
    )
    for manifest in manifests:
        graph.register_type(manifest)

    node_ids = {
        REVISION_NODE: "revision",
        MODEL_NODE: "model",
        ADMISSION_NODE: "admission",
        SOLVER_NODE: "solver",
        REFERENCE_NODE: "reference",
        QUANTITY_NODE: "quantities",
        VERIFY_NODE: "verification",
        EVIDENCE_NODE: "evidence",
        REPORT_NODE: "report",
    }
    for type_id, node_id in node_ids.items():
        graph.add_node(NodeInstance(node_id, type_id, "1"))
    graph.declare_external_input(ExternalInputContract(
        "revision", "revision_id",
        source_ref="project-version-store:immutable-revision-id",
        domain="project-revision",
        provenance_guarantees=("immutable-revision",),
    ))
    graph.declare_external_input(ExternalInputContract(
        "revision", "run_id",
        source_ref="tessera-execution-context:run-id",
        domain="execution",
        provenance_guarantees=("unique-execution-identity",),
    ))

    def edge(source: str, output: str, target: str, input_name: str) -> None:
        graph.connect(GraphEdge(node_ids[source], output, node_ids[target], input_name))

    edge(REVISION_NODE,"context",MODEL_NODE,"context")
    edge(REVISION_NODE,"context",ADMISSION_NODE,"context")
    edge(MODEL_NODE,"model_bundle",ADMISSION_NODE,"model_bundle")
    for target in (SOLVER_NODE, REFERENCE_NODE):
        edge(MODEL_NODE,"model_bundle",target,"model_bundle")
        edge(ADMISSION_NODE,"admission",target,"admission")
    edge(MODEL_NODE,"model_bundle",QUANTITY_NODE,"model_bundle")
    for source, output, target, inp in (
        (REVISION_NODE,"context",VERIFY_NODE,"context"),
        (MODEL_NODE,"model_bundle",VERIFY_NODE,"model_bundle"),
        (ADMISSION_NODE,"admission",VERIFY_NODE,"admission"),
        (SOLVER_NODE,"solver_result",VERIFY_NODE,"solver_result"),
        (REFERENCE_NODE,"reference_result",VERIFY_NODE,"reference_result"),
        (REVISION_NODE,"context",EVIDENCE_NODE,"context"),
        (MODEL_NODE,"model_bundle",EVIDENCE_NODE,"model_bundle"),
        (SOLVER_NODE,"solver_result",EVIDENCE_NODE,"solver_result"),
        (REFERENCE_NODE,"reference_result",EVIDENCE_NODE,"reference_result"),
        (QUANTITY_NODE,"quantities",EVIDENCE_NODE,"quantities"),
        (VERIFY_NODE,"verification",EVIDENCE_NODE,"verification"),
        (REVISION_NODE,"context",REPORT_NODE,"context"),
        (QUANTITY_NODE,"quantities",REPORT_NODE,"quantities"),
        (VERIFY_NODE,"verification",REPORT_NODE,"verification"),
        (EVIDENCE_NODE,"evidence",REPORT_NODE,"evidence"),
    ):
        edge(source, output, target, inp)
    graph.declare_output("report", "report")

    graph_fingerprint = graph.fingerprint

    tolerances = {
        "displacement_m": CAL_RULESET["displacement_tolerance_m"],
        "reaction_N": CAL_RULESET["reaction_tolerance_N"],
        "axial_force_N": CAL_RULESET["axial_force_tolerance_N"],
    }

    def resolve(inputs, config):
        rid, run = inputs["revision_id"], inputs["run_id"]
        if rid != revision_id:
            raise ValueError("Execution revision differs from compiled graph revision")
        revision = version_store.get_revision(rid)
        if revision["project_id"] != project_id or revision["snapshot_fingerprint"] != snapshot_fp:
            raise RuntimeError("Pinned immutable revision identity changed")
        head = version_store.branch_head(project_id, branch)
        if head["revision_id"] != rid:
            raise RuntimeError("Cannot execute a revision that is not the selected branch head")
        return {"context": {
            "project_id": project_id, "revision_id": rid, "run_id": run,
            "branch": branch, "snapshot_fingerprint": snapshot_fp,
            "snapshot": revision["snapshot"],
        }}

    def generate(inputs, config):
        objects = inputs["context"]["snapshot"].get("objects")
        if not isinstance(objects, dict):
            raise ValueError("Project snapshot objects must be a mapping")
        try:
            structure = objects["TRUSS-STRUCTURE"]["payload"]
            load_case = objects["LOAD-CASE-01"]["payload"]
        except (KeyError, TypeError) as exc:
            raise ValueError("Project snapshot is missing structural inputs") from exc
        validate_truss_inputs(structure, load_case)
        model = build_truss_model(structure)
        return {"model_bundle": {
            "structure": structure, "load_case": load_case, "model": model,
            "model_fingerprint": stable_digest(model),
        }}

    def admit(inputs, config):
        ctx, bundle = inputs["context"], inputs["model_bundle"]
        if cal_gate is None:
            return {"admission": {
                "status": "ADMITTED", "mode": "local-prototype",
                "project_id": ctx["project_id"], "revision_id": ctx["revision_id"],
                "run_id": ctx["run_id"], "model_fingerprint": bundle["model_fingerprint"],
            }}
        result = cal_gate.admit(
            project_id=ctx["project_id"], revision_id=ctx["revision_id"],
            run_id=ctx["run_id"], model_fingerprint=bundle["model_fingerprint"],
            model=bundle["model"], load_case=bundle["load_case"],
            tolerances=tolerances,
        )
        if result.get("status") != "ADMITTED":
            raise RuntimeError("CAL_ADMISSION_REJECTED: "+str(result.get("cal_reason","unknown")))
        return {"admission": result}

    def solve(inputs, config):
        admission = inputs["admission"]
        if admission.get("status") != "ADMITTED":
            raise RuntimeError("Solver dispatch requires CAL admission")
        bundle = inputs["model_bundle"]
        from tessera_adapters.opensees_truss import run_opensees
        return {"solver_result": run_opensees(bundle["model"], bundle["load_case"]["load_N"])}

    def reference(inputs, config):
        admission = inputs["admission"]
        if admission.get("status") != "ADMITTED":
            raise RuntimeError("Reference execution requires CAL admission")
        bundle = inputs["model_bundle"]
        from tessera_adapters.opensees_truss import direct_stiffness
        return {"reference_result": direct_stiffness(bundle["model"], bundle["load_case"]["load_N"])}

    def quantities(inputs, config):
        bundle = inputs["model_bundle"]
        density = bundle["structure"]["steel_density_kg_m3"]
        return {"quantities": calculate_steel_quantities(bundle["model"], density)}

    def verify(inputs, config):
        ctx = inputs["context"]
        if cal_gate is None:
            result = verify_structural_results(
                inputs["solver_result"], inputs["reference_result"],
                displacement_tolerance_m=tolerances["displacement_m"],
                reaction_tolerance_N=tolerances["reaction_N"],
                axial_force_tolerance_N=tolerances["axial_force_N"],
            )
        else:
            result = cal_gate.verify(
                admission=inputs["admission"],
                solver_result=inputs["solver_result"],
                reference_result=inputs["reference_result"],
                tolerances=tolerances,
            )
        if result.get("status") != "VERIFICATION_PASSED":
            raise RuntimeError("CAL_VERIFICATION_REJECTED: "+str(result.get("cal_reason","unknown")))
        return {"verification": result}

    def evidence(inputs, config):
        ctx, bundle = inputs["context"], inputs["model_bundle"]
        quantities_result = inputs["quantities"]
        verification = inputs["verification"]
        model_fp = bundle["model_fingerprint"]
        solver_fp = stable_digest(SOLVER_IDENTITY)
        rules_fp = stable_digest({
            "rules": CAL_RULESET,
            "graph_fingerprint": graph_fingerprint,
            "node_contract_fingerprint": node_contract_fp,
        })
        result_fp = stable_digest({
            "solver": inputs["solver_result"],
            "reference": inputs["reference_result"],
            "quantities": quantities_result,
            "verification": verification,
        })
        record = create_evidence_record(
            project_id=project_id, revision_id=revision_id,
            model_fingerprint=model_fp, solver_identity=SOLVER_IDENTITY,
            verification=verification, run_id=ctx["run_id"],
            context_fingerprints={
                "load_case": stable_digest(bundle["load_case"]),
                "quantities": stable_digest(quantities_result),
                "rules": rules_fp,
                "graph": graph_fingerprint,
                "node_contracts": node_contract_fp,
                "node_contract_schema": CONTRACT_SCHEMA,
            },
        )
        execution_id = version_store.record_execution(
            project_id=project_id, revision_id=revision_id, run_id=ctx["run_id"],
            model_fingerprint=model_fp, solver_fingerprint=solver_fp,
            rules_fingerprint=rules_fp, result_fingerprint=result_fp,
        )
        version_store.attach_evidence(
            execution_id, f"EVIDENCE-{ctx['run_id']}", record["integrity_sha256"],
            evidence_record=record,
        )
        stored = load_and_classify_execution_evidence(
            version_store, execution_id, expected_graph_fingerprint=graph_fingerprint,
        )
        evidence_classification = classify_evidence_contract(
            stored[0]["record"],
            expected_graph_fingerprint=graph_fingerprint,
            evidence_link_fingerprint=stored[0]["evidence_fingerprint"],
        )
        status = version_store.execution_status(execution_id, branch=branch)["status"]
        return {"evidence": {
            "record": record, "execution_id": execution_id,
            "integrity_valid": verify_evidence_record(record),
            "execution_status": status,
            "contract_classification": evidence_classification,
        }}

    def report(inputs, config):
        ev, ver, qty, ctx = (
            inputs["evidence"], inputs["verification"], inputs["quantities"], inputs["context"]
        )
        if (
            not ev["integrity_valid"]
            or ev["execution_status"] != "CURRENT"
            or ev["contract_classification"]["status"] != "VALID_CURRENT_CONTRACT"
        ):
            raise RuntimeError(
                "REPORT_GATE_REJECTED: evidence integrity, contract provenance, or execution status invalid"
            )
        return {"report": {
            "project_id": project_id, "revision_id": revision_id,
            "execution_id": ev["execution_id"],
            "graph_fingerprint": graph_fingerprint,
            "node_contract_schema": CONTRACT_SCHEMA,
            "node_contract_fingerprint": node_contract_fp,
            "computation_status": "COMPUTATION_PASSED",
            "verification_status": ver["status"],
            "cal_verdict": ver.get("cal_verdict", "LOCAL_PROTOTYPE"),
            "cal_run_id": ver.get("cal_run_id"),
            "cal_ledger_head": ver.get("cal_ledger_head"),
            "cal_ledger_valid": ver.get("cal_ledger_valid"),
            "cal_closure_valid": ver.get("cal_closure_valid"),
            "evidence_status": "EVIDENCE_VALID",
            "contract_provenance_status": ev["contract_classification"]["status"],
            "approval_status": "AWAITING_ENGINEER",
            "release_status": "READY_FOR_ENGINEER_REVIEW",
            "quantity_summary": {
                "total_gross_volume_m3": qty["total_gross_volume_m3"],
                "total_steel_mass_kg": qty["total_steel_mass_kg"],
            },
            "evidence_sha256": ev["record"]["integrity_sha256"],
            "quantity_method": qty["method"],
            "quantity_exclusions": qty["exclusions"],
            "graph_node_sequence": [
                "revision","model","admission","solver","reference",
                "quantities","verification","evidence","report",
            ],
        }}

    handlers = {
        REVISION_NODE: resolve, MODEL_NODE: generate, ADMISSION_NODE: admit,
        SOLVER_NODE: solve, REFERENCE_NODE: reference, QUANTITY_NODE: quantities,
        VERIFY_NODE: verify, EVIDENCE_NODE: evidence, REPORT_NODE: report,
    }
    registry = NodeRegistry(
        capabilities={
            "project.version.read", "cal.sidecar.admit", "cal.sidecar.verify",
            "solver.openseespy", "solver.direct-stiffness", "project.evidence.write",
        },
        allowed_execution_classes={"pure","io","solver","external"},
        allowed_determinism_policies={"deterministic"},
    )
    for manifest in manifests:
        registry.register(NodeImplementation(
            manifest.type_id, manifest.version, manifest.implementation_ref,
            f"tessera-node:{manifest.type_id}", handlers[manifest.type_id],
            cache_scope="run",
        ))
    return GraphRuntime(graph, registry)


def run_truss_node_graph(
    version_store: Any, project_id: str, revision_id: str, run_id: str,
    *, branch: str = "main", cal_gate: Any = None,
) -> dict[str, Any]:
    runtime = build_truss_node_runtime(
        version_store, project_id, revision_id, branch=branch, cal_gate=cal_gate
    )
    return runtime.run(
        run_id, revision_id=revision_id,
        external_inputs={"revision": {"revision_id": revision_id, "run_id": run_id}},
    )
