# Tessera Node Graph Contract 0.1

**Status:** graph specification, in-process compiler and three-member structural vertical slice are implemented as draft prototypes; visual editor and production isolation are not implemented.

## 1. Decision

Tessera uses a canonical, versioned, serializable workflow graph as the source of workflow structure. The visual editor is a client of this contract. It is not the execution engine, project database, solver, or assurance authority.

The graph contract is deliberately separate from:
- PEG, which represents project entities, provenance and engineering dependencies;
- WorkflowEngine, which schedules operations, tracks task state and manages cache;
- specialist adapters, which execute domain operations;
- CAL, which independently admits/verifies evidence and governs abstention;
- the UI, which edits and visualizes graph specifications.

## 2. Contract model

The prototype module is `src/tessera_core/graph_contract.py`.

| Object | Responsibility |
|---|---|
| `PortSpec` | Port name, primitive data type, optional explicit unit and required flag |
| `NodeType` | Versioned operation contract and opaque implementation registry reference |
| `NodeInstance` | Occurrence of a node type, exact type version, config and literal input bindings |
| `GraphEdge` | Directed connection between a named output and input port |
| `WorkflowGraph` | Registration, graph validation, deterministic topological ordering, serialization and fingerprint |

The graph schema identifier is `TESSERA-WORKFLOW-GRAPH-0.1`.

Supported primitive port types are `number`, `string`, `boolean`, `object` and `array`. Engineering-specific structures should use named, versioned object schemas in a later contract revision rather than proliferating ambiguous primitive values.

## 3. Validation rules in 0.1

- Every node instance references a registered node type and exact version.
- Node and port identifiers are non-empty; node IDs and port names are unique in their respective scopes.
- Every edge references existing nodes and declared ports.
- Source and target port primitive types must match.
- Units must match exactly. A conversion must be represented by an explicit conversion node; the graph does not silently convert units.
- Each input port has at most one producer.
- Required inputs must be connected or explicitly literal-bound, but not both.
- Literal values must match the declared primitive type; numeric values must be finite.
- The graph must be acyclic.
- Topological ordering is deterministic.
- Serialization sorts node types, nodes and edges for stable fingerprints.
- Fingerprints identify the graph specification; they are not signatures, proof of execution, or evidence of engineering correctness.

## 4. Execution boundary

The contract does not import or execute arbitrary Python. `implementation_ref` is an opaque registry key. A future controlled registry must resolve it to a registered implementation with a declared package/version and execution policy.

The intended bridge is:

1. Validate graph specification.
2. Resolve registered node implementations by exact type/version.
3. Compile graph nodes and edges into WorkflowEngine task definitions and dependencies.
4. Bind literal and upstream values through declared port contracts.
5. Execute through WorkflowEngine.
6. Capture task events, environment identity, input/output fingerprints and artifacts.
7. Submit exact revision-bound outputs and required witnesses to CAL.
8. Expose execution state and CAL disposition in the UI.

No UI-provided function body, import path, shell command or arbitrary executable payload is trusted merely because it appears in a graph.

## 5. Engineering semantics and units

Primitive typing is only the first boundary. It is not a complete engineering type system.

The next contract should introduce named semantic schemas such as:
- `Length[m]`, `Force[kN]`, `Stress[MPa]`;
- `StructuralModel[2D-Truss@0.1]`;
- `LoadCase[...]`, `LoadCombination[...]`;
- `SolverResult[...]`;
- `EvidenceRef[...]`.

A value should carry schema identity, version, unit system and, where relevant, coordinate/reference frame and project revision. The 0.1 prototype only enforces primitive type and exact unit-string equality; it does not prove dimensional correctness or convert compatible units.

## 6. Relationship to PEG and CAL

The workflow graph describes executable operations. PEG records engineering objects, source lineage, project revisions and dependency relationships. They should be linked by stable IDs and fingerprints, not collapsed into one graph.

CAL remains outside the trust boundary of the graph editor and agent. A workflow node may request verification, but cannot write an authoritative PASS. CAL evaluates evidence bound to the exact project revision, graph fingerprint, operation versions, solver/environment identity and required engineering checks.

A successful graph execution means only that the declared operations completed. It does not establish physical validity, code compliance or professional approval.

## 7. Limitations of 0.1

Not implemented:
- Persistent, signed node implementation registry and plugin trust policy.
- JSON Schema export/import and schema migration.
- Rich semantic engineering types, dimensional algebra and coordinate frames.
- Fan-in/merge nodes, streaming ports, conditional branches, loops and subworkflow invocation.
- Retry, cancellation, parallel scheduling and resource constraints at graph level.
- Persistent graph store, collaborative editing, merge/conflict resolution and UI.
- Graph-level authorization, secrets isolation and sandboxing.
- CAL attestation binding to graph fingerprints.

The current validator also uses one producer per input port. Multi-source aggregation should be explicit through a merge/collector node rather than implicit fan-in.

## 8. Acceptance tests added

`tests/test_graph_contract.py` covers deterministic topological order and fingerprinting, canonical serialization, exact unit/type matching, explicit conversion requirement, missing or invalid literal inputs, duplicate producers, cycles, unknown ports and exact node type versions.

The graph contract tests validate serialization and static checks. The separate graph-production tests exercise registered execution, OpenSeesPy, independent direct stiffness, CAL, revision invalidation and evidence gating. They remain integration-fixture tests, not proof of general structural correctness or code compliance.

## 9. Implementation gates

1. The in-process allowlist and graph-to-WorkflowEngine compiler are implemented.
2. The graph-native OpenSeesPy → independent reference → CAL → evidence → report vertical slice is implemented in `src/tessera_core/graph_production.py`.
3. Tessera evidence and execution result fingerprints include the graph fingerprint and solver/reference result fingerprints.
4. The CAL admission input hash includes the workflow fingerprint and the returned admission binding carries that hash into verification; a separate typed workflow-fingerprint field remains a protocol refinement.
5. Remaining gates are semantic engineering schemas, explicit conversion nodes, signed package registry, sandboxed execution, durable graph templates, and visual editor.


## 10. Graph-to-engine compiler prototype

Implemented in `src/tessera_core/graph_runtime.py`.

- `NodeRegistry` is an explicit in-process allowlist keyed by exact `(type_id, version)`.
- Registry resolution requires the graph's `implementation_ref` to match the registered implementation reference.
- `GraphRuntime` validates the graph, resolves all implementations before creating tasks, compiles nodes to existing `TaskDef` objects, and compiles graph edges to `WorkflowEngine.depends_on` dependencies.
- Node handlers receive resolved named inputs and node configuration, and must return an output mapping with exactly the declared output keys.
- Runtime checks primitive output types and rejects non-finite numeric values. Missing or malformed outputs fail the task; downstream tasks are blocked by the existing engine.
- Execution results include run ID, optional project revision ID, graph fingerprint, task states and successful node outputs.
- Task cache identity includes node type/version, implementation reference, environment, node config, literal inputs and upstream output fingerprints. The whole-graph fingerprint is returned as run metadata rather than included in every task cache key, allowing unaffected nodes to remain cacheable when unrelated graph branches change.

## 11. Runtime security and limitations

This compiler is an in-process prototype. A registered Python handler is trusted code and can execute with the host process's permissions. The registry is not yet signed, remotely managed or sandboxed. Never register agent-supplied or user-uploaded code as a trusted implementation. A production runner requires process/container isolation, resource limits, filesystem/network policy, secret isolation, signed package provenance and explicit authorization.

The compiler does not yet implement:
- persistent registry manifests or plugin signing;
- dimensional analysis or unit conversion;
- multi-input fan-in beyond one producer per port;
- conditional/loop/streaming nodes;
- cancellation, retries, concurrency scheduling or distributed execution;
- CAL attestation binding to the graph fingerprint;
- a production UI or durable graph store.

A successful graph run indicates that registered handlers completed and satisfied the declared primitive output shape. It does not imply CAL PASS, physical validity, code compliance or engineer approval.


## 12. Graph-native structural vertical slice

See `docs/architecture/TESSERA_GRAPH_STRUCTURAL_VERTICAL_SLICE_0_1.md`.

The graph now drives the three-member truss workflow through separately registered structure/load inputs, model generation, mandatory CAL admission, OpenSeesPy, independent direct stiffness, quantity takeoff, CAL reconciliation, revision-bound evidence and engineer-review reporting. A missing CAL gate or denied admission blocks solver dispatch. Load-only and section-property revision tests check selective cache reuse and invalidation. Corrupted solver results and CAL authorization denial block evidence and reporting.

The current sidecar binds the graph fingerprint through the canonical CAL admission input hash and subsequent admission binding, while Tessera also retains it in its evidence/result fingerprints. A separate typed protocol field remains future work. The runtime remains an in-process trusted-code prototype, and no visual editor or production sandbox is implied.
