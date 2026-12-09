"""Authorization-gated compilation and immutable execution-request contracts.

This module defines contracts only. It does not authenticate principals, issue
authorization grants, execute implementations, resolve artifact references,
or provide CAL certification. Those responsibilities belong to trusted
Tessera services and must be enforced again at runtime.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from typing import Any

from .manifests import manifest_digest
from .models import GraphEnvelope
from .registry import ManifestRegistry
from .validation import validate_graph


_SHA256 = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True, slots=True)
class AuthorizationGrant:
    """A decision record issued by a trusted authorization service.

    A caller-supplied instance is not proof of identity or permission. Runtime
    admission must verify its issuer, signature, revocation and validity.
    """
    grant_id: str
    issuer: str
    subject_id: str
    project_id: str
    graph_id: str
    graph_revision: str
    permissions: tuple[str, ...]
    capabilities: tuple[str, ...]
    approval_status: str
    policy_version: str


@dataclass(frozen=True, slots=True)
class AuthorizationDiagnostic:
    code: str
    message: str


@dataclass(frozen=True, slots=True)
class NodePlanEntry:
    node_id: str
    type_id: str
    version: str
    manifest_sha256: str
    implementation_ref: str
    execution_class: str
    determinism_policy: str
    cal_policy: str


@dataclass(frozen=True, slots=True)
class CompiledExecutionPlan:
    plan_version: str
    compiler_version: str
    project_id: str
    graph_id: str
    graph_revision: str
    graph_sha256: str
    execution_order: tuple[str, ...]
    nodes: tuple[NodePlanEntry, ...]
    required_capabilities: tuple[str, ...]
    authorization_grant_id: str
    authorization_subject_id: str
    authorization_policy_version: str
    plan_sha256: str


@dataclass(frozen=True, slots=True)
class InputSnapshotRef:
    node_id: str
    port: str
    source_ref: str
    content_sha256: str


@dataclass(frozen=True, slots=True)
class ExecutionRequest:
    request_id: str
    plan_sha256: str
    project_id: str
    graph_id: str
    graph_revision: str
    graph_sha256: str
    model_revision: str
    input_snapshots: tuple[InputSnapshotRef, ...]
    requested_outputs: tuple[str, ...]
    subject_id: str
    authorization_grant_id: str
    cal_policy_version: str
    request_sha256: str


def _canonical_digest(value: Any) -> str:
    payload = json.dumps(
        value, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False, allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _graph_payload(graph: GraphEnvelope) -> dict[str, Any]:
    """Canonical graph meaning, excluding non-authoritative editor metadata."""
    payload = asdict(graph)
    payload.pop("metadata", None)
    return payload


def _topological_order(graph: GraphEnvelope) -> tuple[str, ...]:
    adjacency = {node.node_id: set() for node in graph.nodes}
    indegree = {node.node_id: 0 for node in graph.nodes}
    for edge in graph.edges:
        source, target = edge.source.node_id, edge.target.node_id
        if source in adjacency and target in adjacency and target not in adjacency[source]:
            adjacency[source].add(target)
            indegree[target] += 1
    ready = sorted(node_id for node_id, degree in indegree.items() if degree == 0)
    order: list[str] = []
    while ready:
        node_id = ready.pop(0)
        order.append(node_id)
        for target in sorted(adjacency[node_id]):
            indegree[target] -= 1
            if indegree[target] == 0:
                ready.append(target)
                ready.sort()
    return tuple(order)


def authorize_graph(
    graph: GraphEnvelope,
    registry: ManifestRegistry,
    grant: AuthorizationGrant,
) -> tuple[AuthorizationDiagnostic, ...]:
    """Check a trusted grant's declared scope against this graph.

    The issuer's cryptographic and live policy checks are intentionally outside
    this pure contract function.
    """
    errors: list[AuthorizationDiagnostic] = []

    def reject(code: str, message: str) -> None:
        errors.append(AuthorizationDiagnostic(code, message))

    for field_name in ("grant_id", "issuer", "subject_id", "policy_version"):
        value = getattr(grant, field_name)
        if not isinstance(value, str) or not value.strip():
            reject("AUTH_GRANT_FIELD_REQUIRED", f"{field_name} must be non-empty")
    if not isinstance(grant.permissions, tuple) or any(
        not isinstance(item, str) or not item.strip() for item in grant.permissions
    ):
        reject("AUTH_PERMISSIONS_INVALID", "permissions must be a tuple of non-empty strings")
    if not isinstance(grant.capabilities, tuple) or any(
        not isinstance(item, str) or not item.strip() for item in grant.capabilities
    ):
        reject("AUTH_CAPABILITIES_INVALID", "capabilities must be a tuple of non-empty strings")
    if grant.project_id != graph.project_id:
        reject("AUTH_PROJECT_MISMATCH", "grant is not scoped to this project")
    if grant.graph_id != graph.graph_id or grant.graph_revision != graph.graph_revision:
        reject("AUTH_GRAPH_REVISION_MISMATCH", "grant is not scoped to this exact graph revision")
    if isinstance(grant.permissions, tuple) and "workflow.execute" not in grant.permissions:
        reject("AUTH_PERMISSION_MISSING", "grant lacks workflow.execute permission")
    if grant.approval_status not in {"approved", "not-required"}:
        reject("AUTH_APPROVAL_REQUIRED", "graph approval is pending, rejected or unspecified")

    required: set[str] = set()
    for node in graph.nodes:
        manifest = registry.resolve_for_execution(node.type_id, node.version)
        if manifest is None:
            reject(
                "AUTH_NODE_NOT_EXECUTABLE",
                f"{node.type_id}@{node.version} is not an active exact-version manifest",
            )
            continue
        required.update(manifest.required_capabilities)
    if isinstance(grant.capabilities, tuple) and all(
        isinstance(item, str) and item.strip() for item in grant.capabilities
    ):
        missing = sorted(required - set(grant.capabilities))
        if missing:
            reject("AUTH_CAPABILITY_MISSING", "grant lacks capabilities: " + ", ".join(missing))
    return tuple(errors)


def compile_execution_plan(
    graph: GraphEnvelope,
    registry: ManifestRegistry,
    grant: AuthorizationGrant,
    *,
    compiler_version: str,
) -> CompiledExecutionPlan:
    """Compile a valid, authorized graph into a deterministic immutable plan.

    This is a contract compiler, not an executor or CAL admission service.
    """
    graph_errors = tuple(item for item in validate_graph(graph, registry) if item.severity == "error")
    if graph_errors:
        details = "; ".join(f"{item.code}: {item.message}" for item in graph_errors)
        raise ValueError("graph validation failed: " + details)
    auth_errors = authorize_graph(graph, registry, grant)
    if auth_errors:
        details = "; ".join(f"{item.code}: {item.message}" for item in auth_errors)
        raise PermissionError("graph authorization failed: " + details)
    if not isinstance(compiler_version, str) or not compiler_version.strip():
        raise ValueError("compiler_version must be non-empty")

    entries: list[NodePlanEntry] = []
    required: set[str] = set()
    for node in sorted(graph.nodes, key=lambda item: item.node_id):
        manifest = registry.resolve_for_execution(node.type_id, node.version)
        if manifest is None:  # defensive re-check at compilation boundary
            raise PermissionError(f"manifest is not executable: {node.type_id}@{node.version}")
        required.update(manifest.required_capabilities)
        entries.append(NodePlanEntry(
            node_id=node.node_id,
            type_id=node.type_id,
            version=node.version,
            manifest_sha256=manifest_digest(manifest),
            implementation_ref=manifest.implementation_ref,
            execution_class=manifest.execution_class,
            determinism_policy=manifest.determinism_policy,
            cal_policy=manifest.cal_policy,
        ))

    base = {
        "plan_version": "0.1",
        "compiler_version": compiler_version,
        "project_id": graph.project_id,
        "graph_id": graph.graph_id,
        "graph_revision": graph.graph_revision,
        "graph_sha256": _canonical_digest(_graph_payload(graph)),
        "execution_order": list(_topological_order(graph)),
        "nodes": [asdict(item) for item in entries],
        "required_capabilities": sorted(required),
        "authorization_grant_id": grant.grant_id,
        "authorization_subject_id": grant.subject_id,
        "authorization_policy_version": grant.policy_version,
    }
    return CompiledExecutionPlan(
        plan_version=base["plan_version"],
        compiler_version=base["compiler_version"],
        project_id=base["project_id"],
        graph_id=base["graph_id"],
        graph_revision=base["graph_revision"],
        graph_sha256=base["graph_sha256"],
        execution_order=tuple(base["execution_order"]),
        nodes=tuple(entries),
        required_capabilities=tuple(base["required_capabilities"]),
        authorization_grant_id=base["authorization_grant_id"],
        authorization_subject_id=base["authorization_subject_id"],
        authorization_policy_version=base["authorization_policy_version"],
        plan_sha256=_canonical_digest(base),
    )


def create_execution_request(
    plan: CompiledExecutionPlan,
    graph: GraphEnvelope,
    grant: AuthorizationGrant,
    *,
    request_id: str,
    model_revision: str,
    input_snapshots: tuple[InputSnapshotRef, ...],
    cal_policy_version: str,
) -> ExecutionRequest:
    """Bind a compiled plan to exact model and content-addressed input snapshots."""
    if (plan.project_id, plan.graph_id, plan.graph_revision) != (
        graph.project_id, graph.graph_id, graph.graph_revision
    ):
        raise ValueError("plan and graph identity/revision do not match")
    if plan.graph_sha256 != _canonical_digest(_graph_payload(graph)):
        raise ValueError("graph content differs from the compiled plan")
    if plan.authorization_grant_id != grant.grant_id:
        raise PermissionError("execution request grant differs from compiled plan")
    if plan.authorization_subject_id != grant.subject_id:
        raise PermissionError("execution request subject differs from compiled plan")
    if plan.authorization_policy_version != grant.policy_version:
        raise PermissionError("execution request authorization policy differs from compiled plan")
    if "workflow.execute" not in grant.permissions:
        raise PermissionError("execution request grant lacks workflow.execute permission")
    if grant.approval_status not in {"approved", "not-required"}:
        raise PermissionError("execution request grant is not approved")
    if not set(plan.required_capabilities).issubset(set(grant.capabilities)):
        raise PermissionError("execution request grant lacks required capabilities")
    if (grant.project_id, grant.graph_id, grant.graph_revision) != (
        graph.project_id, graph.graph_id, graph.graph_revision
    ):
        raise PermissionError("authorization grant scope does not match graph")
    for name, value in (
        ("request_id", request_id),
        ("model_revision", model_revision),
        ("cal_policy_version", cal_policy_version),
    ):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} must be non-empty")

    declared = {(item.node_id, item.port): item for item in graph.external_input_contracts}
    snapshots: dict[tuple[str, str], InputSnapshotRef] = {}
    for snapshot in input_snapshots:
        key = (snapshot.node_id, snapshot.port)
        if key in snapshots:
            raise ValueError(f"duplicate input snapshot for {snapshot.node_id}.{snapshot.port}")
        if key not in declared:
            raise ValueError(f"input snapshot is not a declared external input: {key}")
        if snapshot.source_ref != declared[key].source_ref:
            raise ValueError(f"input source reference mismatch for {snapshot.node_id}.{snapshot.port}")
        if not isinstance(snapshot.content_sha256, str) or not _SHA256.fullmatch(snapshot.content_sha256):
            raise ValueError(f"invalid SHA-256 for {snapshot.node_id}.{snapshot.port}")
        snapshots[key] = snapshot
    missing = sorted(set(declared) - set(snapshots))
    if missing:
        raise ValueError("missing input snapshots: " + ", ".join(f"{n}.{p}" for n, p in missing))

    ordered_snapshots = tuple(snapshots[key] for key in sorted(snapshots))
    requested_outputs = tuple(sorted(f"{ref.node_id}.{ref.port}" for ref in graph.declared_outputs))
    base = {
        "request_id": request_id,
        "plan_sha256": plan.plan_sha256,
        "project_id": graph.project_id,
        "graph_id": graph.graph_id,
        "graph_revision": graph.graph_revision,
        "graph_sha256": plan.graph_sha256,
        "model_revision": model_revision,
        "input_snapshots": [asdict(item) for item in ordered_snapshots],
        "requested_outputs": list(requested_outputs),
        "subject_id": grant.subject_id,
        "authorization_grant_id": grant.grant_id,
        "cal_policy_version": cal_policy_version,
    }
    return ExecutionRequest(
        request_id=request_id,
        plan_sha256=plan.plan_sha256,
        project_id=graph.project_id,
        graph_id=graph.graph_id,
        graph_revision=graph.graph_revision,
        graph_sha256=plan.graph_sha256,
        model_revision=model_revision,
        input_snapshots=ordered_snapshots,
        requested_outputs=requested_outputs,
        subject_id=grant.subject_id,
        authorization_grant_id=grant.grant_id,
        cal_policy_version=cal_policy_version,
        request_sha256=_canonical_digest(base),
    )


@dataclass(frozen=True, slots=True)
class ExecutionDiagnostic:
    code: str
    message: str
    severity: str = "error"


@dataclass(frozen=True, slots=True)
class OutputArtifact:
    node_id: str
    port: str
    artifact_ref: str
    content_sha256: str
    media_type: str | None = None


@dataclass(frozen=True, slots=True)
class NodeExecutionRecord:
    node_id: str
    status: str
    started_at: str | None = None
    completed_at: str | None = None
    outputs: tuple[OutputArtifact, ...] = ()
    diagnostics: tuple[ExecutionDiagnostic, ...] = ()


@dataclass(frozen=True, slots=True)
class CALDisposition:
    status: str
    policy_version: str
    decision_ref: str | None = None
    evidence_refs: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ExecutionResult:
    result_version: str
    execution_id: str
    request_sha256: str
    plan_sha256: str
    project_id: str
    graph_id: str
    graph_revision: str
    model_revision: str
    state: str
    runtime_version: str
    solver_versions: tuple[tuple[str, str], ...]
    node_records: tuple[NodeExecutionRecord, ...]
    cal: CALDisposition
    result_sha256: str


def build_execution_result(
    plan: CompiledExecutionPlan,
    request: ExecutionRequest,
    *,
    execution_id: str,
    state: str,
    runtime_version: str,
    solver_versions: tuple[tuple[str, str], ...],
    node_records: tuple[NodeExecutionRecord, ...],
    cal: CALDisposition,
) -> ExecutionResult:
    """Validate and fingerprint a final execution-result record.

    The caller is expected to be a trusted runtime/evidence service. This
    function does not verify signatures, timestamps, output bytes, or CAL
    evidence; it validates record consistency and content-addressed references.
    """
    if request.plan_sha256 != plan.plan_sha256:
        raise ValueError("execution request does not reference this plan")
    if (request.project_id, request.graph_id, request.graph_revision) != (
        plan.project_id, plan.graph_id, plan.graph_revision
    ):
        raise ValueError("execution request identity differs from plan")
    for name, value in (("execution_id", execution_id), ("runtime_version", runtime_version)):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} must be non-empty")
    if state not in {"succeeded", "failed", "abstained", "cancelled"}:
        raise ValueError("unsupported final execution state")
    if cal.policy_version != request.cal_policy_version:
        raise ValueError("CAL disposition policy version differs from execution request")
    if cal.status not in {"pending", "admitted", "rejected", "abstained", "not-required"}:
        raise ValueError("unsupported CAL disposition")
    cal_required = any(
        node.cal_policy not in {"none", "not-required", "optional"} for node in plan.nodes
    )
    if cal_required and cal.status == "not-required":
        raise ValueError("plan requires CAL; disposition cannot be not-required")
    if cal.status in {"admitted", "rejected", "abstained"}:
        if not isinstance(cal.decision_ref, str) or not cal.decision_ref.strip():
            raise ValueError("final CAL disposition requires a decision reference")
        if not cal.evidence_refs or any(
            not isinstance(item, str) or not item.strip() for item in cal.evidence_refs
        ):
            raise ValueError("final CAL disposition requires non-empty evidence references")
    elif cal.decision_ref is not None or cal.evidence_refs:
        raise ValueError("pending/not-required CAL disposition cannot carry final evidence")

    expected_nodes = set(plan.execution_order)
    by_node: dict[str, NodeExecutionRecord] = {}
    for record in node_records:
        if record.node_id not in expected_nodes:
            raise ValueError(f"execution result contains unknown node: {record.node_id}")
        if record.node_id in by_node:
            raise ValueError(f"duplicate node execution record: {record.node_id}")
        if record.status not in {"succeeded", "failed", "skipped", "abstained", "cancelled"}:
            raise ValueError(f"unsupported node status for {record.node_id}: {record.status}")
        by_node[record.node_id] = record
        for output in record.outputs:
            if output.node_id != record.node_id:
                raise ValueError(f"output artifact is attributed to the wrong node: {record.node_id}")
            if not isinstance(output.port, str) or not output.port.strip():
                raise ValueError("output port must be non-empty")
            if not isinstance(output.artifact_ref, str) or not output.artifact_ref.strip():
                raise ValueError("output artifact_ref must be non-empty")
            if not isinstance(output.content_sha256, str) or not _SHA256.fullmatch(output.content_sha256):
                raise ValueError(f"invalid output SHA-256 for {record.node_id}.{output.port}")
    missing_nodes = sorted(expected_nodes - set(by_node))
    if missing_nodes:
        raise ValueError("missing node execution records: " + ", ".join(missing_nodes))

    flattened_outputs = [
        output for record in node_records for output in record.outputs
    ]
    output_keys = [(item.node_id, item.port) for item in flattened_outputs]
    if len(output_keys) != len(set(output_keys)):
        raise ValueError("duplicate output artifact record")
    requested = set(request.requested_outputs)
    actual = {f"{item.node_id}.{item.port}" for item in flattened_outputs}
    if state == "succeeded":
        if any(record.status != "succeeded" for record in node_records):
            raise ValueError("successful execution requires every node to succeed")
        if not requested.issubset(actual):
            raise ValueError("successful execution is missing one or more requested outputs")
        if cal_required and cal.status != "admitted":
            raise ValueError("successful execution requires CAL admission")
        if not cal_required and cal.status not in {"admitted", "not-required"}:
            raise ValueError("successful execution has a non-accepting CAL disposition")
    elif state == "failed":
        if not any(record.status == "failed" for record in node_records) and cal.status != "rejected":
            raise ValueError("failed execution requires a failed node or rejected CAL disposition")
    elif state == "abstained":
        if not any(record.status == "abstained" for record in node_records) and cal.status != "abstained":
            raise ValueError("abstained execution requires a node or CAL abstention")
    elif state == "cancelled":
        if not any(record.status == "cancelled" for record in node_records):
            raise ValueError("cancelled execution requires a cancelled node")

    if not isinstance(solver_versions, tuple) or any(
        not isinstance(pair, tuple) or len(pair) != 2
        or any(not isinstance(value, str) or not value.strip() for value in pair)
        for pair in solver_versions
    ):
        raise ValueError("solver_versions must be pairs of non-empty strings")
    if len(solver_versions) != len(set(solver_versions)):
        raise ValueError("solver_versions must not contain duplicates")

    ordered_records = tuple(sorted(node_records, key=lambda item: item.node_id))
    base = {
        "result_version": "0.1",
        "execution_id": execution_id,
        "request_sha256": request.request_sha256,
        "plan_sha256": plan.plan_sha256,
        "project_id": request.project_id,
        "graph_id": request.graph_id,
        "graph_revision": request.graph_revision,
        "model_revision": request.model_revision,
        "state": state,
        "runtime_version": runtime_version,
        "solver_versions": [list(pair) for pair in sorted(solver_versions)],
        "node_records": [asdict(item) for item in ordered_records],
        "cal": asdict(cal),
    }
    return ExecutionResult(
        result_version="0.1",
        execution_id=execution_id,
        request_sha256=request.request_sha256,
        plan_sha256=plan.plan_sha256,
        project_id=request.project_id,
        graph_id=request.graph_id,
        graph_revision=request.graph_revision,
        model_revision=request.model_revision,
        state=state,
        runtime_version=runtime_version,
        solver_versions=tuple(sorted(solver_versions)),
        node_records=ordered_records,
        cal=cal,
        result_sha256=_canonical_digest(base),
    )
