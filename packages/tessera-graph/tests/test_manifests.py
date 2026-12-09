import unittest

from tessera_graph import (
    ManifestRegistry,
    NodeManifest,
    PortSpec,
    canonical_manifest_json,
    manifest_digest,
    manifest_from_dict,
    manifest_to_dict,
    validate_manifest,
)


class ManifestContractTests(unittest.TestCase):
    def manifest(self):
        return NodeManifest(
            type_id="tessera.structural.linear-static",
            version="1.2.0",
            inputs=(PortSpec("loads", "load-vector", schema_version="2", unit="kN",
                             domain="structural.load-vector",
                             provenance_requirements=("source-bound",),
                             domain_requirements=("load-case-defined",)),),
            outputs=(PortSpec("displacements", "vector", schema_version="1", unit="mm",
                              domain="structural.displacement-vector",
                              provenance_guarantees=("execution-bound",),
                              domain_guarantees=("solver-identified",)),),
            config_schema={
                "type": "object",
                "required": ["solver"],
                "properties": {"solver": {"type": "string", "enum": ["direct", "iterative"]}},
                "additionalProperties": False,
            },
            execution_class="engineering-solver",
            determinism_policy="repeatable-within-tolerance",
            required_capabilities=("solver.linear-static", "cal.verify"),
            cal_policy="mandatory",
            implementation_ref="tessera://solver/linear-static@1.2.0",
        )

    def test_manifest_round_trip_preserves_all_fields(self):
        original = self.manifest()
        self.assertEqual(manifest_from_dict(manifest_to_dict(original)), original)

    def test_port_contract_fields_round_trip_and_affect_fingerprint(self):
        original = self.manifest()
        restored = manifest_from_dict(manifest_to_dict(original))
        self.assertEqual(restored, original)
        changed_port = PortSpec("loads", "load-vector", schema_version="2", unit="kN",
                                domain="structural.load-vector",
                                provenance_requirements=("different-source",),
                                domain_requirements=("load-case-defined",))
        changed = NodeManifest(type_id=original.type_id, version=original.version,
                               inputs=(changed_port,), outputs=original.outputs)
        self.assertNotEqual(manifest_digest(original), manifest_digest(changed))

    def test_digest_is_stable_under_mapping_key_order(self):
        original = self.manifest()
        reordered = NodeManifest(
            type_id=original.type_id, version=original.version,
            inputs=original.inputs, outputs=original.outputs,
            config_schema={
                "properties": {"solver": {"enum": ["direct", "iterative"], "type": "string"}},
                "additionalProperties": False,
                "required": ["solver"], "type": "object",
            },
            execution_class=original.execution_class,
            determinism_policy=original.determinism_policy,
            required_capabilities=original.required_capabilities,
            cal_policy=original.cal_policy,
            implementation_ref=original.implementation_ref,
        )
        self.assertEqual(canonical_manifest_json(original), canonical_manifest_json(reordered))
        self.assertEqual(manifest_digest(original), manifest_digest(reordered))

    def test_digest_changes_when_authority_relevant_field_changes(self):
        original = self.manifest()
        changed = NodeManifest(
            type_id=original.type_id, version=original.version,
            inputs=original.inputs, outputs=original.outputs,
            config_schema=original.config_schema,
            execution_class=original.execution_class,
            determinism_policy=original.determinism_policy,
            required_capabilities=original.required_capabilities,
            cal_policy="optional",
            implementation_ref=original.implementation_ref,
        )
        self.assertNotEqual(manifest_digest(original), manifest_digest(changed))

    def test_registry_rejects_invalid_manifest(self):
        registry = ManifestRegistry()
        invalid = NodeManifest(
            type_id=" ", version="1",
            inputs=(PortSpec("", ""),),
        )
        with self.assertRaisesRegex(ValueError, "invalid manifest"):
            registry.register(invalid)

    def test_registry_rejects_duplicate_registration(self):
        registry = ManifestRegistry()
        manifest = self.manifest()
        registry.register(manifest)
        with self.assertRaisesRegex(ValueError, "already registered"):
            registry.register(manifest)

    def test_registry_exposes_fingerprint(self):
        registry = ManifestRegistry()
        manifest = self.manifest()
        registry.register(manifest)
        self.assertEqual(registry.fingerprint(manifest.type_id, manifest.version), manifest_digest(manifest))
        self.assertIsNone(registry.fingerprint("missing", "1"))

    def test_invalid_schema_shape_is_rejected(self):
        invalid = NodeManifest(
            type_id="test.node", version="1",
            config_schema={"type": "string"},
        )
        self.assertTrue(any("type must be 'object'" in item for item in validate_manifest(invalid)))


if __name__ == "__main__":
    unittest.main()
