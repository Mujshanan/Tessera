import unittest

from tessera_graph import (
    Edge, ExternalInputContract, GraphEnvelope, ManifestRegistry, NodeInstance, NodeManifest,
    PortRef, PortSpec, graph_from_dict, validate_graph,
)


SOURCE = {
    "editor": "test-editor",
    "workflow_id": "wf-1",
    "workflow_revision": "rev-1",
    "imported_at": "2026-12-09T00:00:00Z",
}


def registry():
    result = ManifestRegistry()
    result.register(NodeManifest(
        type_id="tessera.test.source", version="1.0.0",
        outputs=(PortSpec("force", "scalar", unit="kN", domain="structural.force",
                           provenance_guarantees=("source-bound",),
                           domain_guarantees=("load-case-defined",)),),
    ))
    result.register(NodeManifest(
        type_id="tessera.test.solver", version="1.0.0",
        inputs=(PortSpec("load", "scalar", unit="kN", domain="structural.force",
                          provenance_requirements=("source-bound",),
                          domain_requirements=("load-case-defined",)),),
        outputs=(PortSpec("displacement", "scalar", unit="mm"),),
        config_schema={
            "type": "object",
            "required": ["method"],
            "properties": {"method": {"type": "string", "enum": ["linear"]}},
            "additionalProperties": False,
        },
    ))
    return result


def valid_graph():
    return GraphEnvelope(
        contract_version="0.1", graph_id="g-1", graph_revision="r-1",
        project_id="p-1",
        nodes=(
            NodeInstance("n-source", "tessera.test.source", "1.0.0"),
            NodeInstance("n-solver", "tessera.test.solver", "1.0.0", {"method": "linear"}),
        ),
        edges=(Edge(PortRef("n-source", "force"), PortRef("n-solver", "load")),),
        declared_outputs=(PortRef("n-solver", "displacement"),), source=SOURCE,
    )


class GraphValidationTests(unittest.TestCase):
    def test_valid_graph_passes(self):
        self.assertEqual(validate_graph(valid_graph(), registry()), ())

    def test_unresolved_manifest_is_rejected(self):
        graph = GraphEnvelope("0.1", "g", "r", "p",
            (NodeInstance("n", "unknown.node", "9"),), (), source=SOURCE)
        codes = {item.code for item in validate_graph(graph, registry())}
        self.assertIn("NODE_MANIFEST_UNRESOLVED", codes)

    def test_required_input_must_be_connected_or_declared(self):
        graph = GraphEnvelope("0.1", "g", "r", "p",
            (NodeInstance("n", "tessera.test.solver", "1.0.0", {"method": "linear"}),), (), source=SOURCE)
        codes = {item.code for item in validate_graph(graph, registry())}
        self.assertIn("INPUT_REQUIRED_UNSATISFIED", codes)

    def test_external_input_satisfies_required_port(self):
        graph = GraphEnvelope("0.1", "g", "r", "p",
            (NodeInstance("n", "tessera.test.solver", "1.0.0", {"method": "linear"}),), (),
            declared_inputs=(PortRef("n", "load"),), source=SOURCE,
            external_input_contracts=(ExternalInputContract(
                "n", "load", "project://load-case/LC1",
                domain="structural.force",
                provenance_guarantees=("source-bound",),
                domain_guarantees=("load-case-defined",),
            ),))
        self.assertEqual(validate_graph(graph, registry()), ())


    def test_external_input_requires_source_contract(self):
        graph = GraphEnvelope("0.1", "g", "r", "p",
            (NodeInstance("n", "tessera.test.solver", "1.0.0", {"method": "linear"}),), (),
            declared_inputs=(PortRef("n", "load"),), source=SOURCE)
        codes = {item.code for item in validate_graph(graph, registry())}
        self.assertIn("EXTERNAL_INPUT_CONTRACT_REQUIRED", codes)

    def test_external_input_contract_must_satisfy_provenance_and_domain(self):
        graph = GraphEnvelope("0.1", "g", "r", "p",
            (NodeInstance("n", "tessera.test.solver", "1.0.0", {"method": "linear"}),), (),
            declared_inputs=(PortRef("n", "load"),), source=SOURCE,
            external_input_contracts=(ExternalInputContract(
                "n", "load", "project://unverified/input",
                domain="structural.displacement",
                provenance_guarantees=("generated",),
                domain_guarantees=("mesh-checked",),
            ),))
        codes = {item.code for item in validate_graph(graph, registry())}
        self.assertIn("EXTERNAL_INPUT_DOMAIN_MISMATCH", codes)
        self.assertIn("EXTERNAL_INPUT_PROVENANCE_UNSATISFIED", codes)
        self.assertIn("EXTERNAL_INPUT_DOMAIN_REQUIREMENT_UNSATISFIED", codes)

    def test_external_input_contract_rejects_malformed_guarantee_tokens(self):
        graph = GraphEnvelope("0.1", "g", "r", "p",
            (NodeInstance("n", "tessera.test.solver", "1.0.0", {"method": "linear"}),), (),
            declared_inputs=(PortRef("n", "load"),), source=SOURCE,
            external_input_contracts=(ExternalInputContract(
                "n", "load", "project://load-case/LC1",
                domain="structural.force",
                provenance_guarantees=(42,),
                domain_guarantees=("load-case-defined",),
            ),))
        codes = {item.code for item in validate_graph(graph, registry())}
        self.assertIn("EXTERNAL_INPUT_TOKENS_INVALID", codes)

    def test_duplicate_external_input_contract_is_rejected(self):
        contract = ExternalInputContract(
            "n", "load", "project://load-case/LC1",
            domain="structural.force",
            provenance_guarantees=("source-bound",),
            domain_guarantees=("load-case-defined",),
        )
        graph = GraphEnvelope("0.1", "g", "r", "p",
            (NodeInstance("n", "tessera.test.solver", "1.0.0", {"method": "linear"}),), (),
            declared_inputs=(PortRef("n", "load"),), source=SOURCE,
            external_input_contracts=(contract, contract))
        codes = {item.code for item in validate_graph(graph, registry())}
        self.assertIn("EXTERNAL_INPUT_CONTRACT_DUPLICATE", codes)

    def test_external_input_contract_cannot_float_without_declaration(self):
        graph = GraphEnvelope("0.1", "g", "r", "p",
            (NodeInstance("n", "tessera.test.solver", "1.0.0", {"method": "linear"}),), (),
            declared_inputs=(PortRef("n", "load"),), source=SOURCE,
            external_input_contracts=(ExternalInputContract(
                "n", "load", "project://load-case/LC1",
                domain="structural.force",
                provenance_guarantees=("source-bound",),
                domain_guarantees=("load-case-defined",),
            ), ExternalInputContract(
                "n", "not-a-port", "project://orphan",
            )))
        codes = {item.code for item in validate_graph(graph, registry())}
        self.assertIn("EXTERNAL_INPUT_CONTRACT_UNDECLARED", codes)

    def test_edge_rejects_missing_provenance_guarantee(self):
        manifests = ManifestRegistry()
        manifests.register(NodeManifest("test.source", "1", outputs=(
            PortSpec("out", "payload", provenance_guarantees=("generated",)),)))
        manifests.register(NodeManifest("test.target", "1", inputs=(
            PortSpec("in", "payload", provenance_requirements=("source-bound",)),)))
        graph = GraphEnvelope("0.1", "g", "r", "p",
            (NodeInstance("a", "test.source", "1"), NodeInstance("b", "test.target", "1")),
            (Edge(PortRef("a", "out"), PortRef("b", "in")),), source=SOURCE)
        codes = {item.code for item in validate_graph(graph, manifests)}
        self.assertIn("EDGE_PROVENANCE_UNSATISFIED", codes)

    def test_edge_rejects_domain_mismatch(self):
        manifests = ManifestRegistry()
        manifests.register(NodeManifest("test.source", "1", outputs=(
            PortSpec("out", "payload", domain="structural.model"),)))
        manifests.register(NodeManifest("test.target", "1", inputs=(
            PortSpec("in", "payload", domain="structural.mesh"),)))
        graph = GraphEnvelope("0.1", "g", "r", "p",
            (NodeInstance("a", "test.source", "1"), NodeInstance("b", "test.target", "1")),
            (Edge(PortRef("a", "out"), PortRef("b", "in")),), source=SOURCE)
        codes = {item.code for item in validate_graph(graph, manifests)}
        self.assertIn("EDGE_DOMAIN_MISMATCH", codes)

    def test_edge_rejects_missing_domain_qualifier(self):
        manifests = ManifestRegistry()
        manifests.register(NodeManifest("test.source", "1", outputs=(
            PortSpec("out", "payload", domain_guarantees=("validated",)),)))
        manifests.register(NodeManifest("test.target", "1", inputs=(
            PortSpec("in", "payload", domain_requirements=("validated", "units-known")),)))
        graph = GraphEnvelope("0.1", "g", "r", "p",
            (NodeInstance("a", "test.source", "1"), NodeInstance("b", "test.target", "1")),
            (Edge(PortRef("a", "out"), PortRef("b", "in")),), source=SOURCE)
        codes = {item.code for item in validate_graph(graph, manifests)}
        self.assertIn("EDGE_DOMAIN_REQUIREMENT_UNSATISFIED", codes)

    def test_unit_mismatch_requires_explicit_conversion(self):
        source = NodeManifest("tessera.test.mm", "1", outputs=(PortSpec("x", "scalar", unit="mm"),))
        target = NodeManifest("tessera.test.m", "1", inputs=(PortSpec("x", "scalar", unit="m"),))
        manifests = registry()
        manifests.register(source)
        manifests.register(target)
        graph = GraphEnvelope("0.1", "g", "r", "p",
            (NodeInstance("a", source.type_id, "1"), NodeInstance("b", target.type_id, "1")),
            (Edge(PortRef("a", "x"), PortRef("b", "x")),),
            source=SOURCE)
        codes = {item.code for item in validate_graph(graph, manifests)}
        self.assertIn("EDGE_UNIT_MISMATCH", codes)

    def test_cycles_are_rejected(self):
        a = NodeManifest("test.a", "1", inputs=(PortSpec("in", "x", required=False),),
                         outputs=(PortSpec("out", "x"),))
        b = NodeManifest("test.b", "1", inputs=(PortSpec("in", "x", required=False),),
                         outputs=(PortSpec("out", "x"),))
        manifests = registry()
        manifests.register(a)
        manifests.register(b)
        graph = GraphEnvelope("0.1", "g", "r", "p",
            (NodeInstance("a", "test.a", "1"), NodeInstance("b", "test.b", "1")),
            (Edge(PortRef("a", "out"), PortRef("b", "in")),
             Edge(PortRef("b", "out"), PortRef("a", "in"))), source=SOURCE)
        codes = {item.code for item in validate_graph(graph, manifests)}
        self.assertIn("GRAPH_CYCLE", codes)


    def test_disabled_manifest_blocks_graph_validation(self):
        manifests = ManifestRegistry()
        manifests.register(NodeManifest(
            "test.disabled", "1", lifecycle_status="disabled"))
        graph = GraphEnvelope("0.1", "g", "r", "p",
            (NodeInstance("n", "test.disabled", "1"),), (), source=SOURCE)
        diagnostics = validate_graph(graph, manifests)
        self.assertIn("NODE_MANIFEST_DISABLED", {item.code for item in diagnostics})
        self.assertTrue(all(item.severity == "error" for item in diagnostics))

    def test_deprecated_manifest_is_a_non_blocking_warning_with_replacement(self):
        manifests = ManifestRegistry()
        manifests.register(NodeManifest(
            "test.old", "1",
            lifecycle_status="deprecated",
            replacement_type_id="test.new",
            replacement_version="2.0.0",
            sunset_at="2027-06-30",
        ))
        graph = GraphEnvelope("0.1", "g", "r", "p",
            (NodeInstance("n", "test.old", "1"),), (), source=SOURCE)
        diagnostics = validate_graph(graph, manifests)
        self.assertEqual(len(diagnostics), 1)
        self.assertEqual(diagnostics[0].code, "NODE_MANIFEST_DEPRECATED")
        self.assertEqual(diagnostics[0].severity, "warning")
        self.assertIn("test.new@2.0.0", diagnostics[0].message)

    def test_config_schema_is_enforced(self):
        graph = GraphEnvelope("0.1", "g", "r", "p",
            (NodeInstance("n", "tessera.test.solver", "1.0.0", {"method": "nonlinear", "extra": 1}),),
            (), declared_inputs=(PortRef("n", "load"),), source=SOURCE)
        codes = {item.code for item in validate_graph(graph, registry())}
        self.assertIn("CONFIG_ENUM", codes)
        self.assertIn("CONFIG_UNKNOWN", codes)

    def test_source_provenance_is_required(self):
        graph = GraphEnvelope("0.1", "g", "r", "p", (), ())
        codes = {item.code for item in validate_graph(graph, registry())}
        self.assertIn("SOURCE_PROVENANCE_REQUIRED", codes)

    def test_json_envelope_parses(self):
        graph = graph_from_dict({
            "contract_version": "0.1", "graph_id": "g", "graph_revision": "r",
            "project_id": "p", "nodes": [], "edges": [], "source": SOURCE,
        })
        self.assertEqual(graph.graph_id, "g")
        self.assertEqual(validate_graph(graph, registry()), ())


if __name__ == "__main__":
    unittest.main()
