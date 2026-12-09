import unittest

from tessera_graph import (
    AuthorizationGrant, CALDisposition, Edge, ExternalInputContract, GraphEnvelope,
    InputSnapshotRef, ManifestRegistry, NodeExecutionRecord, NodeInstance,
    NodeManifest, OutputArtifact, PortRef, PortSpec, authorize_graph,
    build_execution_result, compile_execution_plan, create_execution_request,
)

SOURCE = {
    "editor": "test-editor", "workflow_id": "wf-1",
    "workflow_revision": "rev-1", "imported_at": "2026-12-09T00:00:00Z",
}


def setup_case():
    registry = ManifestRegistry()
    registry.register(NodeManifest(
        "test.source", "1.0.0",
        outputs=(PortSpec("model", "model", provenance_guarantees=("source-bound",)),),
    ))
    registry.register(NodeManifest(
        "test.solve", "2.0.0",
        inputs=(PortSpec("model", "model", provenance_requirements=("source-bound",)),),
        outputs=(PortSpec("result", "result"),),
        required_capabilities=("solver.linear-static",),
        execution_class="solver", cal_policy="mandatory",
        implementation_ref="tessera://solver/linear-static@2.0.0",
    ))
    graph = GraphEnvelope(
        "0.1", "graph-1", "revision-7", "project-1",
        (NodeInstance("source", "test.source", "1.0.0"),
         NodeInstance("solve", "test.solve", "2.0.0")),
        (Edge(PortRef("source", "model"), PortRef("solve", "model")),),
        declared_outputs=(PortRef("solve", "result"),),
        source=SOURCE,
    )
    grant = AuthorizationGrant(
        "grant-1", "tessera-authz", "engineer-1", "project-1",
        "graph-1", "revision-7", ("workflow.execute",),
        ("solver.linear-static",), "approved", "authz-policy-3",
    )
    return registry, graph, grant


class ExecutionBoundaryTests(unittest.TestCase):
    def test_grant_must_be_project_graph_revision_and_capability_scoped(self):
        registry, graph, grant = setup_case()
        self.assertEqual(authorize_graph(graph, registry, grant), ())
        wrong = AuthorizationGrant(
            grant.grant_id, grant.issuer, grant.subject_id, "other-project",
            grant.graph_id, grant.graph_revision, grant.permissions,
            grant.capabilities, grant.approval_status, grant.policy_version,
        )
        self.assertIn("AUTH_PROJECT_MISMATCH",
                      {item.code for item in authorize_graph(graph, registry, wrong)})
        no_capability = AuthorizationGrant(
            grant.grant_id, grant.issuer, grant.subject_id, grant.project_id,
            grant.graph_id, grant.graph_revision, grant.permissions, (),
            grant.approval_status, grant.policy_version,
        )
        self.assertIn("AUTH_CAPABILITY_MISSING",
                      {item.code for item in authorize_graph(graph, registry, no_capability)})

    def test_pending_approval_blocks_compilation(self):
        registry, graph, grant = setup_case()
        pending = AuthorizationGrant(
            grant.grant_id, grant.issuer, grant.subject_id, grant.project_id,
            grant.graph_id, grant.graph_revision, grant.permissions,
            grant.capabilities, "pending", grant.policy_version,
        )
        with self.assertRaises(PermissionError):
            compile_execution_plan(graph, registry, pending, compiler_version="0.1.0")

    def test_compilation_is_deterministic_and_pins_exact_manifests(self):
        registry, graph, grant = setup_case()
        first = compile_execution_plan(graph, registry, grant, compiler_version="0.1.0")
        second = compile_execution_plan(graph, registry, grant, compiler_version="0.1.0")
        self.assertEqual(first, second)
        layout_only_change = GraphEnvelope(
            graph.contract_version, graph.graph_id, graph.graph_revision,
            graph.project_id, graph.nodes, graph.edges,
            declared_outputs=graph.declared_outputs, source=graph.source,
            metadata={"nodes": {"source": {"x": 900, "y": 400}}},
        )
        self.assertEqual(
            first.graph_sha256,
            compile_execution_plan(
                layout_only_change, registry, grant, compiler_version="0.1.0"
            ).graph_sha256,
        )
        self.assertEqual(first.execution_order, ("source", "solve"))
        self.assertEqual(len(first.nodes), 2)
        self.assertEqual(first.required_capabilities, ("solver.linear-static",))
        self.assertEqual(len(first.plan_sha256), 64)

    def test_compilation_rejects_invalid_graph(self):
        registry, graph, grant = setup_case()
        invalid = GraphEnvelope(
            graph.contract_version, graph.graph_id, graph.graph_revision,
            graph.project_id, graph.nodes, (), declared_outputs=graph.declared_outputs,
            source=graph.source,
        )
        with self.assertRaisesRegex(ValueError, "graph validation failed"):
            compile_execution_plan(invalid, registry, grant, compiler_version="0.1.0")

    def test_request_requires_content_addressed_snapshot_for_each_external_input(self):
        registry, graph, grant = setup_case()
        plan = compile_execution_plan(graph, registry, grant, compiler_version="0.1.0")
        external_graph = GraphEnvelope(
            graph.contract_version, graph.graph_id, graph.graph_revision,
            graph.project_id, graph.nodes, graph.edges,
            declared_inputs=(PortRef("source", "external_model"),),
            declared_outputs=graph.declared_outputs, source=graph.source,
            external_input_contracts=(ExternalInputContract(
                "source", "external_model", "project://models/model-7",
            ),),
        )
        # The fixture graph's manifest intentionally lacks this input port; use
        # a matching registry definition for the external-input request test.
        external_registry = ManifestRegistry()
        external_registry.register(NodeManifest(
            "test.import", "1", inputs=(PortSpec("external_model", "model"),),
            outputs=(PortSpec("model", "model", provenance_guarantees=("source-bound",)),),
        ))
        external_registry.register(registry.resolve("test.solve", "2.0.0"))
        external_graph = GraphEnvelope(
            "0.1", "external-graph", "r1", "project-1",
            (NodeInstance("source", "test.import", "1"),
             NodeInstance("solve", "test.solve", "2.0.0")),
            (Edge(PortRef("source", "model"), PortRef("solve", "model")),),
            declared_inputs=(PortRef("source", "external_model"),),
            declared_outputs=(PortRef("solve", "result"),), source=SOURCE,
            external_input_contracts=(ExternalInputContract(
                "source", "external_model", "project://models/model-7",
            ),),
        )
        external_grant = AuthorizationGrant(
            "grant-2", "authz", "engineer-1", "project-1", "external-graph", "r1",
            ("workflow.execute",), ("solver.linear-static",), "approved", "p1",
        )
        external_plan = compile_execution_plan(
            external_graph, external_registry, external_grant, compiler_version="0.1.0"
        )
        with self.assertRaisesRegex(ValueError, "missing input snapshots"):
            create_execution_request(
                external_plan, external_graph, external_grant,
                request_id="request-1", model_revision="model-r7",
                input_snapshots=(), cal_policy_version="cal-policy-1",
            )
        snapshot = InputSnapshotRef(
            "source", "external_model", "project://models/model-7", "a" * 64,
        )
        request = create_execution_request(
            external_plan, external_graph, external_grant,
            request_id="request-1", model_revision="model-r7",
            input_snapshots=(snapshot,), cal_policy_version="cal-policy-1",
        )
        self.assertEqual(request.input_snapshots, (snapshot,))
        self.assertEqual(request.model_revision, "model-r7")
        self.assertEqual(len(request.request_sha256), 64)
        substituted_subject = AuthorizationGrant(
            external_grant.grant_id, external_grant.issuer, "different-user",
            external_grant.project_id, external_grant.graph_id,
            external_grant.graph_revision, external_grant.permissions,
            external_grant.capabilities, external_grant.approval_status,
            external_grant.policy_version,
        )
        with self.assertRaisesRegex(PermissionError, "subject differs"):
            create_execution_request(
                external_plan, external_graph, substituted_subject,
                request_id="request-2", model_revision="model-r7",
                input_snapshots=(snapshot,), cal_policy_version="cal-policy-1",
            )


    def test_success_result_binds_outputs_runtime_and_cal_evidence(self):
        registry, graph, grant = setup_case()
        plan = compile_execution_plan(graph, registry, grant, compiler_version="0.1.0")
        request = create_execution_request(
            plan, graph, grant, request_id="request-result",
            model_revision="model-r7", input_snapshots=(),
            cal_policy_version="cal-policy-1",
        )
        records = (
            NodeExecutionRecord("source", "succeeded"),
            NodeExecutionRecord(
                "solve", "succeeded",
                outputs=(OutputArtifact(
                    "solve", "result", "artifact://results/displacement",
                    "b" * 64, "application/json",
                ),),
            ),
        )
        cal = CALDisposition(
            "admitted", "cal-policy-1", "cal://decision/1",
            ("cal://evidence/1",),
        )
        result = build_execution_result(
            plan, request, execution_id="execution-1", state="succeeded",
            runtime_version="tessera-runtime-0.1",
            solver_versions=(("linear-static", "2.0.0"),),
            node_records=records, cal=cal,
        )
        self.assertEqual(result.state, "succeeded")
        self.assertEqual(result.model_revision, "model-r7")
        solve_record = next(item for item in result.node_records if item.node_id == "solve")
        self.assertEqual(solve_record.outputs[0].content_sha256, "b" * 64)
        self.assertEqual(len(result.result_sha256), 64)

    def test_success_result_requires_cal_admission_and_requested_outputs(self):
        registry, graph, grant = setup_case()
        plan = compile_execution_plan(graph, registry, grant, compiler_version="0.1.0")
        request = create_execution_request(
            plan, graph, grant, request_id="request-result",
            model_revision="model-r7", input_snapshots=(),
            cal_policy_version="cal-policy-1",
        )
        records = (
            NodeExecutionRecord("source", "succeeded"),
            NodeExecutionRecord("solve", "succeeded"),
        )
        with self.assertRaisesRegex(ValueError, "missing one or more requested outputs"):
            build_execution_result(
                plan, request, execution_id="execution-1", state="succeeded",
                runtime_version="runtime-1", solver_versions=(),
                node_records=records,
                cal=CALDisposition("admitted", "cal-policy-1", "cal://decision/1", ("cal://e/1",)),
            )
        output_records = (
            records[0],
            NodeExecutionRecord("solve", "succeeded", outputs=(OutputArtifact(
                "solve", "result", "artifact://result", "c" * 64,
            ),)),
        )
        with self.assertRaisesRegex(ValueError, "requires CAL admission"):
            build_execution_result(
                plan, request, execution_id="execution-1", state="succeeded",
                runtime_version="runtime-1", solver_versions=(),
                node_records=output_records,
                cal=CALDisposition("pending", "cal-policy-1"),
            )

    def test_failed_result_records_node_failure_and_rejected_cal(self):
        registry, graph, grant = setup_case()
        plan = compile_execution_plan(graph, registry, grant, compiler_version="0.1.0")
        request = create_execution_request(
            plan, graph, grant, request_id="request-failed",
            model_revision="model-r7", input_snapshots=(),
            cal_policy_version="cal-policy-1",
        )
        result = build_execution_result(
            plan, request, execution_id="execution-failed", state="failed",
            runtime_version="runtime-1", solver_versions=(),
            node_records=(
                NodeExecutionRecord("source", "succeeded"),
                NodeExecutionRecord("solve", "failed", diagnostics=()),
            ),
            cal=CALDisposition("rejected", "cal-policy-1", "cal://decision/reject", ("cal://evidence/fail",)),
        )
        self.assertEqual(result.state, "failed")

    def test_result_rejects_missing_node_records_and_bad_output_hash(self):
        registry, graph, grant = setup_case()
        plan = compile_execution_plan(graph, registry, grant, compiler_version="0.1.0")
        request = create_execution_request(
            plan, graph, grant, request_id="request-invalid",
            model_revision="model-r7", input_snapshots=(),
            cal_policy_version="cal-policy-1",
        )
        with self.assertRaisesRegex(ValueError, "missing node execution records"):
            build_execution_result(
                plan, request, execution_id="execution-1", state="failed",
                runtime_version="runtime-1", solver_versions=(),
                node_records=(NodeExecutionRecord("source", "succeeded"),),
                cal=CALDisposition("pending", "cal-policy-1"),
            )
        with self.assertRaisesRegex(ValueError, "invalid output SHA-256"):
            build_execution_result(
                plan, request, execution_id="execution-1", state="failed",
                runtime_version="runtime-1", solver_versions=(),
                node_records=(
                    NodeExecutionRecord("source", "succeeded"),
                    NodeExecutionRecord("solve", "failed", outputs=(OutputArtifact(
                        "solve", "result", "artifact://bad", "not-a-hash",
                    ),)),
                ),
                cal=CALDisposition("pending", "cal-policy-1"),
            )

    def test_request_rejects_changed_graph_or_wrong_source_reference(self):
        registry, graph, grant = setup_case()
        plan = compile_execution_plan(graph, registry, grant, compiler_version="0.1.0")
        changed = GraphEnvelope(
            graph.contract_version, graph.graph_id, graph.graph_revision,
            graph.project_id, graph.nodes, (), source=graph.source,
        )
        with self.assertRaisesRegex(ValueError, "graph content differs"):
            create_execution_request(
                plan, changed, grant, request_id="req", model_revision="m1",
                input_snapshots=(), cal_policy_version="cal-1",
            )


if __name__ == "__main__":
    unittest.main()
