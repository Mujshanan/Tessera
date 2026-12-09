import json
import unittest
from pathlib import Path

from tessera_graph import ManifestRegistry, build_dify_node_catalog, manifest_from_dict


FIXTURE_DIR = Path(__file__).parents[3] / "examples" / "structural_workflow"


class DifyNodeCatalogTests(unittest.TestCase):
    def setUp(self):
        raw = json.loads((FIXTURE_DIR / "manifests.json").read_text(encoding="utf-8"))
        self.registry = ManifestRegistry()
        for manifest in raw["manifests"]:
            self.registry.register(manifest_from_dict(manifest))

    def test_catalog_is_derived_from_all_five_canonical_manifests(self):
        catalog = build_dify_node_catalog(self.registry)
        self.assertEqual(len(catalog["nodes"]), 5)
        self.assertEqual(catalog["editor_adapter"], "dify")
        self.assertIs(catalog["execution_enabled"], False)
        self.assertEqual(
            {node["type_id"] for node in catalog["nodes"]},
            {item.type_id for item in self.registry.list_manifests(lifecycle_status="active")},
        )

    def test_catalog_preserves_named_ports_config_and_assurance_metadata(self):
        catalog = build_dify_node_catalog(self.registry)
        analysis = next(node for node in catalog["nodes"]
                        if node["type_id"] == "tessera.structural.analysis.linear_static")
        self.assertEqual([port["name"] for port in analysis["inputs"]], ["model", "analysis_case"])
        self.assertEqual(analysis["config_schema"]["required"], ["solver_profile"])
        self.assertEqual(analysis["execution_class"], "solver")
        self.assertEqual(analysis["cal_policy"], "mandatory")
        self.assertEqual(len(analysis["manifest_sha256"]), 64)

    def test_catalog_is_stably_ordered(self):
        catalog = build_dify_node_catalog(self.registry)
        self.assertEqual(
            [node["type_id"] for node in catalog["nodes"]],
            sorted(node["type_id"] for node in catalog["nodes"]),
        )
        self.assertEqual(
            build_dify_node_catalog(self.registry),
            catalog,
        )

    def test_disabled_and_deprecated_manifests_are_not_palette_entries(self):
        from dataclasses import replace
        manifest = self.registry.resolve("tessera.structural.ifc.import", "0.1.0")
        self.registry._manifests[("tessera.structural.ifc.import", "0.1.0")] = replace(
            manifest, lifecycle_status="disabled",
        )
        catalog = build_dify_node_catalog(self.registry)
        self.assertNotIn(
            "tessera.structural.ifc.import",
            {node["type_id"] for node in catalog["nodes"]},
        )


if __name__ == "__main__":
    unittest.main()
