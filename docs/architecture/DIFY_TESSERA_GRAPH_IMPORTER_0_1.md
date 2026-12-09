# Dify to Tessera structural graph importer — prototype 0.1

**Status:** Implemented as a strict translation prototype; not a Dify runtime and not production-ready.

## Purpose

Translate a Dify workflow DSL export into Tessera's editor-independent GraphEnvelope. The importer is a translator only: it never executes Dify nodes, invokes a solver, authorizes a project, resolves source artifacts or admits work through CAL.

## Explicit binding requirement

Every Dify node must include data.tessera_binding:

- type_id: exact Tessera manifest type ID;
- version: exact manifest version;
- config: canonical node configuration;
- inputs: map from Dify target-handle IDs to Tessera input-port names;
- outputs: map from Dify source-handle IDs to Tessera output-port names.

The adapter does not infer engineering meaning from Dify node names, titles, prompts, tools or LLM output. An unmapped node or edge handle is rejected. A workflow containing unsupported Dify constructs cannot be partially imported or silently simplified.

External inputs and requested outputs are supplied explicitly by the trusted import caller using Tessera's canonical port references. External input source references and guarantee declarations remain claims; runtime ingestion must resolve and hash actual artifact bytes.

## Preserved source identity

The importer stores the source Dify workflow ID/revision and import timestamp, plus a SHA-256 digest of the complete JSON export. Original Dify node IDs are retained as dify:<id> references. Layout and viewport are preserved as non-authoritative graph metadata and must not affect the canonical engineering graph meaning.

## Structural example

The test suite constructs a synthetic Dify DSL-shaped graph with explicit Tessera bindings for IFC import, model validation, linear-static analysis, response extraction and CAL verification. It checks that the translated graph validates against the illustrative manifests in examples/structural_workflow/manifests.json.

Those manifests still use fixture://non-executable/... implementation references. Passing this test demonstrates translation and contract validation only; it does not produce engineering results or make the structural fixture executable.

## Required next gates

1. Test against an actual workflow exported from the pinned Dify revision, including exact node and handle fields.
2. Define a supported Dify-node allow-list and explicit import diagnostics for unsupported constructs.
3. Bind the translated graph to immutable Tessera project/model revisions and content-addressed input snapshots.
4. Route compilation through trusted authorization and CAL admission before any runtime execution.
5. Add append-only execution, engineer approval/override and evidence persistence.
6. Run Dify's Docker stack and verify create/connect/save/reopen acceptance on a Docker-capable host.

LFX remains a separate importer/exporter targeting the same canonical graph contract; it is not a Dify executor.
