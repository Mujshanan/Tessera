"""Project-bound canonical graph adapter for the M3 OpenSeesPy truss workflow.

The graph is an orchestration boundary around the existing production workflow;
it does not replace its immutable-revision checks, solver/reference comparison,
CAL sidecar gate, execution ledger, or evidence creation.
"""
from __future__ import annotations

from typing import Any

from tessera_core.graph_contract import (
    ExternalInputContract,
    NodeInstance,
    NodeType,
    PortSpec,
    WorkflowGraph,
)
from tessera_core.graph_runtime import (
    GraphRuntime,
    NodeImplementation,
    NodeRegistry,
)
from tessera_core.production import TrussProductionWorkflow


TRUSS_PRODUCTION_TYPE = "structural.truss.production"
TRUSS_PRODUCTION_VERSION = "1"
TRUSS_PRODUCTION_IMPLEMENTATION = "tessera.production.truss-revision/1"


def build_truss_revision_runtime(
    version_store: Any,
    project_id: str,
    revision_id: str,
    *,
    branch: str = "main",
    cal_gate: Any = None,
) -> GraphRuntime:
    """Compile a graph that can execute only the supplied project revision.

    The revision ID is part of the graph identity and runtime admission check.
    The handler re-reads the immutable revision immediately before dispatch;
    TrussProductionWorkflow independently checks project ownership and branch
    head before it loads the snapshot and starts solver work.
    """
    if not isinstance(project_id, str) or not project_id.strip():
        raise ValueError("project_id must be non-empty")
    if not isinstance(revision_id, str) or not revision_id.strip():
        raise ValueError("revision_id must be non-empty")
    if not isinstance(branch, str) or not branch.strip():
        raise ValueError("branch must be non-empty")

    revision = version_store.get_revision(revision_id)
    if revision["project_id"] != project_id:
        raise ValueError("Revision belongs to another project")
    snapshot_fingerprint = revision["snapshot_fingerprint"]

    graph = WorkflowGraph(
        f"truss-production:{project_id}:{revision_id}",
        project_id=project_id,
        graph_revision=revision_id,
        source={
            "kind": "immutable-project-revision",
            "revision_id": revision_id,
            "snapshot_fingerprint": snapshot_fingerprint,
            "revision_schema_version": revision["schema_version"],
        },
        metadata={"display_name": "OpenSeesPy truss production"},
    )
    graph.register_type(NodeType(
        TRUSS_PRODUCTION_TYPE,
        TRUSS_PRODUCTION_VERSION,
        TRUSS_PRODUCTION_IMPLEMENTATION,
        inputs=(
            PortSpec("revision_id", "string", domain="project-revision"),
            PortSpec("run_id", "string", domain="execution"),
        ),
        outputs=(PortSpec("result", "object", domain="engineering-execution"),),
        execution_class="solver",
        determinism_policy="deterministic",
        required_capabilities=("structural.truss.production",),
        # The production workflow performs its own durable CAL admission before
        # OpenSeesPy dispatch and CAL verification after the independent solve.
        cal_policy="exempt",
        display_name="Run governed truss production",
        description="Loads one immutable revision and runs OpenSeesPy plus an independent reference.",
        category="structural-analysis",
    ))
    graph.add_node(NodeInstance(
        "production",
        TRUSS_PRODUCTION_TYPE,
        TRUSS_PRODUCTION_VERSION,
    ))
    graph.declare_external_input(ExternalInputContract(
        "production", "revision_id",
        source_ref="project-version-store:immutable-revision-id",
        domain="project-revision",
        provenance_guarantees=("immutable-revision",),
    ))
    graph.declare_external_input(ExternalInputContract(
        "production", "run_id",
        source_ref="tessera-execution-context:run-id",
        domain="execution",
        provenance_guarantees=("unique-execution-identity",),
    ))
    graph.declare_output("production", "result")

    def execute(inputs: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
        supplied_revision = inputs["revision_id"]
        run_id = inputs["run_id"]
        if supplied_revision != revision_id:
            raise ValueError("Execution revision does not match the compiled graph revision")
        current = version_store.get_revision(supplied_revision)
        if current["project_id"] != project_id:
            raise ValueError("Revision belongs to another project")
        if current["snapshot_fingerprint"] != snapshot_fingerprint:
            raise RuntimeError("Immutable revision fingerprint changed")
        workflow = TrussProductionWorkflow(
            version_store, project_id, branch=branch, cal_gate=cal_gate
        )
        result = workflow.run(supplied_revision, run_id)
        return {"result": {
            **result,
            "project_id": project_id,
            "revision_snapshot_fingerprint": snapshot_fingerprint,
        }}

    registry = NodeRegistry(
        capabilities={"structural.truss.production"},
        allowed_execution_classes={"solver"},
        allowed_determinism_policies={"deterministic"},
    )
    registry.register(NodeImplementation(
        TRUSS_PRODUCTION_TYPE,
        TRUSS_PRODUCTION_VERSION,
        TRUSS_PRODUCTION_IMPLEMENTATION,
        "tessera-production-m3",
        execute,
        cache_scope="run",
    ))
    return GraphRuntime(graph, registry)


def run_truss_revision(
    version_store: Any,
    project_id: str,
    revision_id: str,
    run_id: str,
    *,
    branch: str = "main",
    cal_gate: Any = None,
) -> dict[str, Any]:
    """Convenience entry point returning graph execution and production result."""
    runtime = build_truss_revision_runtime(
        version_store, project_id, revision_id, branch=branch, cal_gate=cal_gate
    )
    return runtime.run(
        run_id,
        revision_id=revision_id,
        external_inputs={
            "production": {"revision_id": revision_id, "run_id": run_id}
        },
    )
