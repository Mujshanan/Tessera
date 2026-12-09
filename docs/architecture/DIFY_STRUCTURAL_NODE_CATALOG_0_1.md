# Tessera structural node palette contract for Dify — 0.1

**Status:** Canonical catalog implemented; Dify UI registration not yet implemented.

## Purpose

The visual editor needs an editor-facing palette of engineering nodes. The source of truth is the Tessera manifest registry, not duplicated Dify labels or hard-coded solver assumptions. `build_dify_node_catalog(registry)` produces a stable JSON-compatible catalog from active manifests.

## Initial structural node set

| Node | Category | Inputs | Outputs | CAL |
|---|---|---|---|---|
| IFC model import | Import | IFC source | Structural model | Pre-execution model validation |
| Structural model validation | Verification | Structural model | Validated model, validation report | Required |
| Linear static analysis | Analysis | Validated model, analysis case | Analysis result | Mandatory |
| Structural response extraction | Transform | Analysis result | Response metrics | Required |
| CAL structural verification | Verification | Analysis result, response metrics, validation report | Assurance record | Mandatory |

All node identities and port contracts come from `examples/structural_workflow/manifests.json`. That fixture still has non-executable implementation references. The palette is for authoring and graph validation, not execution.

## Dify integration contract

Each palette item carries:
- exact `type_id@version`;
- title, description and category;
- named input/output ports with data type, schema version, unit, cardinality, domain and provenance constraints;
- config schema;
- execution class and determinism policy;
- required capabilities and CAL policy;
- canonical manifest SHA-256.

The Dify adapter maps a Dify node's source/target handle IDs to these named Tessera ports using explicit `data.tessera_binding` metadata. A graph is rejected if a handle is unmapped. The editor must not infer ports from display labels.

## Not yet implemented

This package currently generates a catalog payload; it does not add node components to Dify's `WORKFLOW_COMMON_NODES`, `BlockEnum`, node component map, or node-configuration panels. Those are inside the pinned Dify submodule. A real palette requires a maintained Dify fork/patch at the pinned upstream revision and a Docker-backed frontend/backend acceptance run. The current Tessera GitHub integration tools can update Tessera repository files but cannot create or administer a fork of the upstream Dify repository. The next code step is to establish that fork and apply the UI patch, not to pretend this metadata alone makes the nodes visible in Dify.

## Authority boundary

`execution_enabled=false` is intentional. A Dify palette selection only authors a proposed graph. Tessera must resolve exact active manifests, validate the graph, authorize the project/revision, compile the plan and obtain CAL admission before any implementation can run. The current structural manifests are illustrative and non-executable.
