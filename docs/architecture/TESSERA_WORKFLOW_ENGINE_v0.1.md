# Tessera Workflow Engine v0.1

## Responsibility
Turn the Project Engineering Graph's dependency information into controlled task execution. PEG describes project objects and dependencies; the workflow engine schedules operations, manages task states, reuses valid cached outputs and propagates failures.

## Task identity and cache contract
A task cache key is a deterministic hash of operation identifier, operation version, execution-environment fingerprint and canonical input fingerprints. Reuse is allowed only on an exact key match. A production environment fingerprint must include relevant solver/application version, adapter version, configuration, libraries and execution settings—not merely a friendly environment label.

## State machine
READY → RUNNING → SUCCEEDED or FAILED. A task with failed or unavailable prerequisites becomes BLOCKED. A changed dependency marks prior outputs STALE until rerun and re-verification. Manual approval and externally controlled steps require explicit gate states rather than automatic success.

## Execution rules
- Validate the dependency graph is acyclic before scheduling.
- Select requested targets and include their transitive prerequisites.
- Execute in topological order.
- Never treat missing output as success.
- Cache hits require exact input, operation and environment fingerprints.
- Failure blocks dependent tasks; unrelated branches may continue if policy permits.
- Record task start/end, inputs, outputs, cache decision, software identity, error and actor in an append-only execution record.
- CAL owns acceptance, independent verification and evidence validity; workflow success alone is not engineering correctness.

## Prototype boundary
The initial Deepnote test uses synthetic handlers to test ordering, exact-key cache reuse, failure propagation and cycle detection. It does not run a structural solver or certify engineering results.

## Production gaps
Persistent task store; concurrency and locking; retries/idempotency; cancellation; resource scheduling; secrets management; application licensing; adapter isolation; reproducible environments; event/audit persistence; human approval gates; CAL integration; solver integration tests.