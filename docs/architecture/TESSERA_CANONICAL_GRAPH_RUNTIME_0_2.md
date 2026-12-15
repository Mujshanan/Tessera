# Tessera Canonical Graph Runtime 0.2

**Status:** draft integration foundation on `integration/vision-consolidation-001`; subject to CI and engineering review. This document describes the bounded code in this branch, not a production release.

## Architectural ownership

- **Canonical Graph Contract:** editor-independent workflow definition, versioned node manifests, typed ports, configuration constraints, explicit external inputs, semantic fingerprint and immutable snapshot.
- **Graph Import Adapter:** converts a declared editor envelope plus exact manifest versions into the canonical graph. The authoring platform is replaceable.
- **GraphRuntime:** validates and compiles a frozen graph into the existing Tessera WorkflowEngine. It resolves implementations only through a host-owned registry.
- **WorkflowEngine:** executes the compiled tasks. Its present implementation is in-process and has no durable distributed scheduler, retry policy, cancellation or crash recovery.
- **CAL:** independent admission and verification boundary. Required CAL admission happens before execution. Verification is accepted only when the admission, run, graph fingerprint, binding hash, output digest, ledger and closure claims match.
- **Engineering authority:** graph execution and CAL PASS do not constitute professional approval or construction release.

## Canonical graph semantics

The graph schema is `TESSERA-WORKFLOW-GRAPH-0.2`. A node manifest pins:

- operation identity and version;
- implementation registry reference;
- input and output port contracts;
- unit, schema version, cardinality and domain metadata;
- provenance and domain guarantees/requirements;
- configuration schema;
- execution class, determinism policy and required capabilities;
- CAL policy and lifecycle status.

Graph data never carries Python source, dynamic import paths, shell commands or executable code. The runtime executes only an exact registered implementation. The current registry is an in-process trust boundary, not a sandbox.

Visual layout metadata is excluded from the semantic fingerprint. Changing node positions or viewport state must not change the engineering workflow identity.

## Execution and assurance

A graph is snapshotted and validated before compilation. The runtime resolves exact node implementations, checks their execution class/capabilities/determinism policy, and compiles dependencies into the existing WorkflowEngine.

External inputs are bound at run time against declared source references and provenance/domain contracts. Execution is tied to the graph's declared project and revision. A revision mismatch blocks execution.

CAL policy is explicit:
- `required`: without a compatible CAL gate, the run is blocked before node execution.
- `optional`: if CAL is requested, missing or invalid assurance cannot be represented as PASS.
- `exempt`: reserved for operations whose declared contract does not require CAL admission; this is not a general bypass for engineering release.

The runtime reports execution state separately from CAL disposition. A failed node cannot be overridden by a CAL PASS. A successful run with required verification may become `READY_FOR_ENGINEER_REVIEW`, never automatically approved or released.

## Cache semantics

Implementation cache scopes are explicit and bound into the worker environment fingerprint:

| Scope | Reuse boundary |
|---|---|
| `run` | Same run identity only |
| `revision` | Same project and revision |
| `project` | Same project |
| `shared` | Identical declared graph, implementation and input fingerprints |

Only deterministic/seeded operations admitted by their manifest and runtime policy should be configured for reusable caching. Non-deterministic operations must not be registered under a reusable cache policy.

## Deliberate limitations

This branch does not yet implement:
- durable multi-process queueing or distributed scheduling;
- worker sandboxing or resource isolation;
- retries, cancellation, process supervision or crash recovery;
- full TCEM domain models or a persistent Project/Revision service integration for every graph input;
- a visual node editor (LFX remains an authoring/UI decision, not part of this backend contract);
- LangGraph agent orchestration or the initial three agent roles;
- automatic professional approval, code compliance certification or construction release.

These are separate milestones. Do not infer that a feature exists because it appears in the long-term product architecture.

## Verification

The accompanying tests cover graph immutability, deterministic fingerprints, exact manifest resolution, typed and semantic ports, explicit external input binding, editor-envelope normalization, CAL admission/verification binding, fail-closed behavior, and cache-scope boundaries. The required CI result must be checked on the exact PR head commit before this foundation is treated as integrated.
