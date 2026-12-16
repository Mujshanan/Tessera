# Tessera Foundation Pack v0.1

Status: Proposed specification baseline; documentation-only.

## Product boundary
Tessera is a local-first engineering project and orchestration environment. AI agents propose bounded operations; Tessera validates and coordinates them; specialist applications perform engineering computations; independent references check declared results where feasible; CAL evaluates assurance obligations; qualified engineers retain professional approval.

Tessera is not a CAD system, solver, general-purpose agent framework or assurance kernel.

## Components
1. Project layer: identity, revisions, artifacts, configuration and provenance.
2. Workflow layer: typed DAGs, scheduling, dependencies, retries and recovery.
3. Agent clients: model-independent proposal producers; agents do not own authoritative state.
4. MCP gateway: discovery, schema pinning, authorization, journaling and response capture.
5. Plugins: connectors, skills, workflow extensions and independent verifiers.
6. CAL adapter: versioned boundary to independently maintained CAL.
7. Interfaces: CLI first; optional Markdown, graph, model viewer and workflow editor later.

## Source of truth and persistence
The portable project folder is the unit of exchange, backup and version control. It contains human-readable manifests, workflow definitions, artifact references, and exported execution/evidence records.

Compatibility constraint: the current Tessera repository already contains a SQLite-backed workflow/version-control prototype and project-bound workflow work. v0.1 does not mandate removing SQLite or replacing implemented persistence with flat files. The authoritative persistence backend must be explicitly declared per project/runtime profile. Portable export must be deterministic and independently inspectable. Do not claim database-free operation as an implemented fact.

Profiles:
- portable: manifests and content-addressed artifacts in a folder; optional Git.
- local-runtime: may use SQLite for transactional indexes, journals and concurrency control.
- hosted: deferred; requires a separate threat model and authorization design.

## Trust boundaries
- Agent output is untrusted proposal data.
- Plugin code and MCP responses are untrusted until admitted and validated.
- External application state is not assumed to match the last Tessera revision.
- Tessera records provenance but cannot manufacture CAL verdicts.
- CAL certificates require identity, schema, scope, hash and closure validation.
- Human approval is a separate authenticated event.

## Execution lifecycle
PROPOSED → ADMITTED → INTENT_RECORDED → EXECUTING → EXECUTED → VERIFYING → PASS, FAIL or ABSTAIN.

A passing result may advance to PENDING_APPROVAL, then RELEASED only when policy conditions are satisfied. Other terminal states include REJECTED, FAILED, INTERRUPTED and UNKNOWN_OUTCOME.

Transport success is not an engineering pass. An uncertain external call must not be blindly replayed. Reconcile external state and idempotency before retrying; every retry is a distinct attempt.

## Limitations
A CAL PASS is scoped to the exact contract, revision, inputs, implementations, policies and evidence evaluated. It does not automatically establish physical model adequacy, structural safety or code compliance.

## Implementation order
1. Freeze project and evidence schemas.
2. Reconcile existing revision, workflow and execution implementations.
3. Validate the CAL adapter against the exact supported CAL interface and pin.
4. Complete fake-MCP integration and recovery tests.
5. Add commercial connectors.
6. Build richer interfaces after the vertical slice is reproducible.

Existing merged capabilities and open PRs take precedence over duplicate implementations. Changes to identity, evidence, workflow or CAL contracts require versioned migration notes and regression tests.
