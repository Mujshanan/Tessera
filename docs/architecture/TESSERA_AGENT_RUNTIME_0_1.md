# Tessera Agent Runtime 0.1

## Purpose

Tessera is an AI-agent-first engineering workspace. Agents receive engineering
tasks, select installed skills, and request execution through host-allowlisted
adapters. The model does not execute arbitrary code and cannot make CAL or
engineering-release decisions.

This first vertical slice is intentionally limited to one agent, one skill and
one solver adapter. It is not a multi-agent framework or a general-purpose
workflow editor.

## Runtime boundaries

- **Agent planner:** provider-neutral interface. A model returns only a skill
  identifier, exact skill version and JSON inputs.
- **Skill registry:** host-installed allowlist. A model cannot install or
  redefine skills.
- **Engineering skill:** validates task inputs and builds a canonical
  WorkflowGraph.
- **Node registry / adapter:** host-owned allowlist of executable handlers.
  Graph payloads never contain executable code or import paths that are loaded
  dynamically.
- **GraphRuntime:** the single graph executor. It validates the graph, manifest,
  implementation identity, execution class, capability and determinism policy.
- **CAL:** admission is required before solver execution; result verification
  must close against the same run, graph fingerprint, graph binding and output
  hash.
- **Engineer:** CAL PASS produces READY_FOR_ENGINEER_REVIEW, not design
  approval or engineering release.

## First installed skill

structural.truss.reconcile@0.1.0 runs the existing 2D three-member benchmark.
It accepts one bounded input, load_N, defaulting to 100 kN. The skill builds
the canonical model and a graph node that invokes the existing OpenSeesPy
adapter and its independent direct-stiffness reference.

The adapter is a numerical reconciliation benchmark. It is not a general
structural solver interface, design-code checker, physical validation process,
or substitute for engineering judgement.

## CAL binding

CALTrussGraphGate adapts the existing process-isolated CALStructuralGate
to the canonical graph gate protocol. The CAL admission model fingerprint
includes the graph binding and its hash. The CAL result-payload hash includes
the graph fingerprint, graph binding hash, execution states and canonical
graph output hash. CAL therefore records both the numerical solver/reference
payload and the graph/run identity used to produce it.

The generic graph runtime passes the exact successful node outputs to the
verification adapter. It still validates CAL's returned admission, run,
fingerprint, output hash, closure and ledger fields before declaring PASS.

## Safety and execution policy

- The model planner can select only a registered skill/version.
- Skill input schemas reject unknown fields, booleans-as-numbers, non-finite
  values and invalid ranges.
- Node implementations are registered by the host; no graph-supplied code
  is imported or executed.
- Solver execution requires the solver.openseespy capability and the
  solver execution class.
- CAL admission failure prevents solver dispatch.
- CAL FAIL or ABSTAIN blocks release.
- A successful run always remains AWAITING_ENGINEER; automated release is
  not supported.
- Agent plan fingerprints and graph fingerprints are recorded separately.

## Explicit limitations

- The planner is an interface, not a bundled model provider. A host must inject
  a model/API client through CallableAgentPlanner; no API key or provider
  dependency is embedded in the core.
- The first skill is a fixed benchmark fixture, not arbitrary user-authored
  truss geometry.
- The first CAL graph adapter supports this truss skill only. A generic CAL
  graph admission implementation requires a separate protocol and evidence
  design review.
- Durable agent-task persistence, cancellation, retries, concurrency, sandboxed
  execution and multi-agent delegation are not included.
- No UI or node-editor changes are included.

## Acceptance criteria

1. A planner returns a strict JSON skill plan.
2. Unknown skills and malformed inputs are rejected before execution.
3. The installed skill builds a canonical graph.
4. The host registry resolves the exact OpenSeesPy adapter implementation.
5. CAL admission occurs before the adapter runs.
6. CAL independently compares OpenSeesPy results with direct stiffness.
7. CAL PASS is bound to graph identity and output hash and yields
   READY_FOR_ENGINEER_REVIEW.
8. CAL FAIL/ABSTAIN or admission denial blocks release.
9. No agent path can set engineering_release=true.
