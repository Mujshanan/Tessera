import json
import unittest
from pathlib import Path

from tessera_graph import DifyImportError, ManifestRegistry, import_dify_workflow, manifest_from_dict, validate_graph

ROOT = Path(__file__).parents[3]
FIXTURE_DIR = ROOT / "examples" / "structural_workflow"


def _fixture_registry():
    catalog = json.loads((FIXTURE_DIR / "manifests.json").read_text(encoding="utf-8"))
    registry = ManifestRegistry()
    for raw in catalog["manifests"]:
        registry.register(manifest_from_dict(raw))
    return registry


def _dify_export():
    specs = [
        ("ifc-import", "tessera.structural.ifc.import", {"mapping_profile": "default-structural"}, {"ifc_in": "ifc_source"}, {"model_out": "structural_model"}),
        ("model-validation", "tessera.structural.model.validate", {"validation_profile": "connectivity-and-sections"}, {"model_in": "structural_model"}, {"model_out": "validated_model", "report_out": "validation_report"}),
        ("linear-static", "tessera.structural.analysis.linear_static", {"solver_profile": "reference-linear-static"}, {"model_in": "model", "case_in": "analysis_case"}, {"result_out": "analysis_result"}),
        ("result-extraction", "tessera.structural.results.extract", {"requested_metrics": "displacement-and-reaction-summary"}, {"result_in": "analysis_result"}, {"metrics_out": "response_metrics"}),
        ("cal-verification", "tessera.cal.structural.verify", {"policy_id": "structural-linear-static-demo-policy"}, {"result_in": "analysis_result", "metrics_in": "response_metrics", "validation_in": "model_validation_report"}, {"assurance_out": "assurance_record"}),
    ]
    nodes = [
        {"id": node_id, "type": "custom", "position": {"x": index * 220, "y": 80},
         "data": {"type": "custom", "tessera_binding": {
             "type_id": type_id, "version": "0.1.0", "config": config,
             "inputs": inputs, "outputs": outputs,
         }}}
        for index, (node_id, type_id, config, inputs, outputs) in enumerate(specs)
    ]
    edges = [
        {"source": "ifc-import", "target": "model-validation", "sourceHandle": "model_out", "targetHandle": "model_in"},
        {"source": "model-validation", "target": "linear-static", "sourceHandle": "model_out", "targetHandle": "model_in"},
        {"source": "linear-static", "target": "result-extraction", "sourceHandle": "result_out", "targetHandle": "result_in"},
        {"source": "linear-static", "target": "cal-verification", "sourceHandle": "result_out", "targetHandle": "result_in"},
        {"source": "result-extraction", "target": "cal-verification", "sourceHandle": "metrics_out", "targetHandle": "metrics_in"},
        {"source": "model-validation", "target": "cal-verification", "sourceHandle": "report_out", "targetHandle": "validation_in"},
    ]
    return {"workflow": {"graph": {"nodes": nodes, "edges": edges, "viewport": {"x": 0, "y": 0, "zoom": 1}}}}


def _import(**overrides):
    args = {
        "project_id": "project-1", "graph_id": "structural-linear-static", "graph_revision": "rev-1",
        "workflow_id": "dify-workflow-1", "workflow_revision": "dify-rev-1",
        "imported_at": "2026-12-09T00:00:00Z",
        "external_inputs": [
            {"node_id": "ifc-import", "port": "ifc_source", "source_ref": "artifact://ifc/model.ifc",
             "domain": "ifc.document", "provenance_guarantees": ["source-bound"]},
            {"node_id": "linear-static", "port": "analysis_case", "source_ref": "artifact://analysis/case.json",
             "domain": "structural.analysis-case", "provenance_guarantees": ["source-bound"]},
        ],
        "declared_outputs": [{"node_id": "cal-verification", "port": "assurance_record"}],
    }
    args.update(overrides)
    return import_dify_workflow(_dify_export(), **args)


class DifyImportTests(unittest.TestCase):
    def test_imports_explicitly_bound_structural_workflow(self):
        graph = _import()
        self.assertEqual((len(graph.nodes), len(graph.edges)), (5, 6))
        self.assertEqual(graph.nodes[0].node_id, "dify:ifc-import")
        self.assertEqual(graph.source["editor"], "dify")
        self.assertEqual(len(graph.source["source_sha256"]), 64)
        self.assertIs(graph.metadata["execution_enabled"], False)
        self.assertEqual(validate_graph(graph, _fixture_registry()), ())

    def test_preserves_layout_as_non_authoritative_metadata(self):
        graph = _import()
        self.assertEqual(graph.metadata["source_graph_layout"]["nodes"][0]["id"], "ifc-import")
        self.assertIn("position", graph.metadata["source_graph_layout"]["nodes"][0])

    def test_rejects_node_without_explicit_binding(self):
        export = _dify_export()
        export["workflow"]["graph"]["nodes"][0]["data"].pop("tessera_binding")
        with self.assertRaisesRegex(DifyImportError, "tessera_binding"):
            import_dify_workflow(export, project_id="p", graph_id="g", graph_revision="r",
                workflow_id="w", workflow_revision="wr", imported_at="2026-12-09T00:00:00Z")

    def test_rejects_unmapped_edge_handle(self):
        export = _dify_export()
        export["workflow"]["graph"]["edges"][0]["sourceHandle"] = "unknown"
        with self.assertRaisesRegex(DifyImportError, "no explicit Tessera output mapping"):
            import_dify_workflow(export, project_id="p", graph_id="g", graph_revision="r",
                workflow_id="w", workflow_revision="wr", imported_at="2026-12-09T00:00:00Z")

    def test_rejects_unknown_edge_node(self):
        export = _dify_export()
        export["workflow"]["graph"]["edges"][0]["target"] = "not-present"
        with self.assertRaisesRegex(DifyImportError, "unknown node"):
            import_dify_workflow(export, project_id="p", graph_id="g", graph_revision="r",
                workflow_id="w", workflow_revision="wr", imported_at="2026-12-09T00:00:00Z")

    def test_rejects_duplicate_dify_node_ids(self):
        export = _dify_export()
        export["workflow"]["graph"]["nodes"].append(export["workflow"]["graph"]["nodes"][0])
        with self.assertRaisesRegex(DifyImportError, "duplicate Dify node id"):
            import_dify_workflow(export, project_id="p", graph_id="g", graph_revision="r",
                workflow_id="w", workflow_revision="wr", imported_at="2026-12-09T00:00:00Z")

    def test_rejects_non_json_values(self):
        export = _dify_export()
        export["non_json"] = object()
        with self.assertRaisesRegex(DifyImportError, "finite JSON-compatible"):
            import_dify_workflow(export, project_id="p", graph_id="g", graph_revision="r",
                workflow_id="w", workflow_revision="wr", imported_at="2026-12-09T00:00:00Z")


if __name__ == "__main__":
    unittest.main()
