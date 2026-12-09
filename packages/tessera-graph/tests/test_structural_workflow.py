import json
import unittest
from pathlib import Path

from tessera_graph import ManifestRegistry, graph_from_dict, manifest_from_dict, validate_graph


FIXTURE_DIR = Path(__file__).parents[3] / "examples" / "structural_workflow"


class StructuralWorkflowFixtureTests(unittest.TestCase):
    def setUp(self):
        catalog = json.loads((FIXTURE_DIR / "manifests.json").read_text(encoding="utf-8"))
        self.assertEqual(catalog["fixture_status"], "illustrative-non-executable")
        self.registry = ManifestRegistry()
        for raw in catalog["manifests"]:
            self.registry.register(manifest_from_dict(raw))
        self.graph = graph_from_dict(
            json.loads((FIXTURE_DIR / "graph.json").read_text(encoding="utf-8"))
        )

    def test_five_structural_manifests_register(self):
        self.assertEqual(len(self.registry._manifests), 5)

    def test_representative_structural_workflow_is_well_typed(self):
        self.assertEqual(validate_graph(self.graph, self.registry), ())

    def test_fixture_never_claims_executable_implementations(self):
        for manifest in self.registry._manifests.values():
            self.assertTrue(manifest.implementation_ref.startswith("fixture://non-executable/"))
        self.assertIs(self.graph.metadata["execution_enabled"], False)

    def test_missing_analysis_case_input_is_rejected(self):
        from dataclasses import replace
        graph = replace(
            self.graph,
            declared_inputs=tuple(
                ref for ref in self.graph.declared_inputs
                if not (ref.node_id == "linear-static" and ref.port == "analysis_case")
            ),
        )
        codes = {item.code for item in validate_graph(graph, self.registry)}
        self.assertIn("INPUT_REQUIRED_UNSATISFIED", codes)

    def test_wrong_model_schema_is_rejected(self):
        from dataclasses import replace
        from tessera_graph import Edge, PortRef
        edges = tuple(
            Edge(PortRef("ifc-import", "structural_model"), PortRef("linear-static", "model"))
            if edge.source.node_id == "ifc-import" and edge.target.node_id == "model-validation"
            else edge
            for edge in self.graph.edges
        )
        graph = replace(self.graph, edges=edges)
        codes = {item.code for item in validate_graph(graph, self.registry)}
        self.assertIn("EDGE_TYPE_MISMATCH", codes)


if __name__ == "__main__":
    unittest.main()
