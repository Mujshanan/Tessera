# Tessera Node Contract 1.0

Status: **proposed stable interface**  
Contract identifier: \`TESSERA-NODE-1.0\`

## Purpose

The Node Contract defines how a reusable engineering operation is described,
typed, versioned, authorized for execution, and associated with evidence.
It is discipline-neutral. Structural, mechanical, electrical, civil, and
architectural modules provide their own domain schemas and implementations.

The contract does not define engineering equations, certify a design, or make
a manifest executable.

## Core objects

- **Node package:** reusable manifest plus a trusted, registered implementation.
- **Node instance:** configured occurrence of a node in a canonical workflow graph.
- **Node execution:** one invocation against pinned inputs and execution context.
- **Evidence record:** immutable record binding the execution, inputs, outputs,
  implementation identity, and applicable assurance results.

These objects must not be conflated. Reusing a package does not reuse its
project-specific execution or evidence.

## Manifest

The machine-readable contract is
[\`schemas/node-contract-1.0.schema.json\`](../../schemas/node-contract-1.0.schema.json).
The reference validator is \`tessera_core.node_contract.validate_node_manifest\`.

A manifest declares:

1. Stable node identity and semantic version.
2. Discipline and category.
3. Host adapter and implementation identifier.
4. Typed input and output ports.
5. Port schema identity/version, cardinality, units, dimensions and optional
   coordinate-system metadata.
6. Execution class, determinism policy, cache scope and revision requirement.
7. Assurance expectations.
8. Lifecycle status.

Port names must be unique within each direction. A physical unit requires a
physical dimension in Node Contract 1.0. Canonical graph ports retain
`schema_id`, `dimension`, and `coordinate_system` metadata in addition to
the existing `schema_version` and `unit` fields. These fields participate in
the graph fingerprint.

Legacy graph ports may omit dimensions during the migration period; they
remain compatible only under exact unit matching. New Node Contract manifests
must declare a dimension whenever they declare a physical unit.

Connections require compatible physical dimensions, exact units, matching
coordinate systems when declared, and matching schema identifiers when
declared. The graph runtime does not silently convert values. A workflow must
contain an explicit, versioned conversion node for unit changes or an explicit
transformation node for coordinate-frame changes. Such nodes and their
implementations are part of the graph fingerprint and execution evidence.

## Trust and execution boundary

A manifest is descriptive data, not executable code and not an authorization.
The runtime resolves \`implementation_id\` only through a host-controlled,
allow-listed registry. Graph-supplied code, import paths, shell commands, and
dynamic module loading are not permitted.

The runtime must separately enforce capabilities, project/revision binding,
preconditions, resource policy, and CAL admission. A manifest declaring
\`admission_required: true\` cannot override an unavailable or rejecting
admission service.

## Determinism and caching

- \`deterministic\`: identical canonical inputs and implementation environment
  are expected to produce identical outputs.
- \`seeded\`: a declared seed is part of the canonical input.
- \`controlled\`: repeatability depends on explicitly recorded solver/runtime
  controls; the full environment and configuration must be fingerprinted.
- \`nondeterministic\`: outputs may vary; caching must be disabled unless a
  separately reviewed policy proves safe.

Cache scope is one of \`none\`, \`run\`, \`revision\`, \`project\`, or \`shared\`.
A runtime must not widen the scope declared by a node. Cache keys include the
node package/version, canonical inputs, configuration, relevant environment,
and revision context where applicable.

## Assurance semantics

Execution success is not engineering verification. The assurance fields
declare expected evidence and gates; CAL evaluates the applicable contracts
and evidence independently. A successful solver execution may still lead to
CAL rejection or abstention.

Engineer approval remains a separate lifecycle action. Neither a node manifest
nor a CAL PASS constitutes professional sign-off or construction release.

## Compatibility and evolution

- Node package versions use semantic versioning.
- Port schema versions are independently versioned.
- Breaking input/output or semantic changes require a major node version.
- Backward-compatible optional additions may use a minor version.
- Clarifications and non-semantic fixes may use a patch version.
- Deprecated nodes remain readable for historical executions but should not
  be selected for new workflows unless explicitly allowed.
- Disabled nodes cannot be newly dispatched.
- Historical executions retain the exact manifest and implementation
  fingerprints used at execution time.

The canonical graph contract remains responsible for graph topology,
connections, snapshots and graph fingerprints. This Node Contract complements
rather than replaces \`graph_contract.py\` and its \`NodeType\` definitions.

## Scope limits for 1.0

Version 1.0 does not specify distributed workers, plugin installation,
sandboxing, automatic unit conversion, agent planning, solver APIs, discipline
equations, or professional approval. Those capabilities may evolve around the
stable manifest and execution boundaries.

## Acceptance criteria

- Valid manifests pass the reference validator.
- Unknown fields and unsupported contract versions fail closed.
- Duplicate ports, invalid versions, malformed units/dimensions, and invalid
  execution/assurance policies are rejected.
- The JSON Schema and reference validator cover the same required contract
  fields and enumerations.
- Manifests never cause dynamic code loading.
- Existing structural graph behaviour remains unchanged until its explicit
  migration is implemented and separately tested.
