# Tessera Execution and Recovery v0.1

Status: Proposed execution semantics.

## Workflow model
Initial workflows are typed directed acyclic graphs. Every node declares ID, operation type, input/output schemas, dependencies, permissions, timeout, retry policy and verification obligations. Reject cycles unless a later format version defines bounded loop semantics.

## States
PROPOSED, ADMITTED or REJECTED, INTENT_RECORDED, EXECUTING, EXECUTED, VERIFYING, PASS/FAIL/ABSTAIN, PENDING_APPROVAL and RELEASED. Exceptional states include FAILED, INTERRUPTED and UNKNOWN_OUTCOME.

Transport success, execution completion, verification PASS and engineering release are distinct events.

## Determinism
The scheduler determines node readiness from declared dependencies and persisted state. Given the same admitted graph and recorded inputs, scheduling decisions/state transitions should be reproducible. External solver or AI results need not be deterministic; record exact inputs, versions and outputs.

## Journal and recovery
Persist intent before dispatch. Persist response digest/bytes and external state reconciliation before downstream nodes consume outputs. On restart, incomplete operations become interrupted or unknown-outcome; never infer success from process exit or missing error.

For unknown outcomes, reconcile external application state and idempotency before retry. Every retry is a new attempt linked to its predecessor.

## Failure
Failed, rejected, stale or abstaining nodes block dependent nodes by default. Independent nodes may continue only if explicitly declared and no release invariant is weakened. A failed verification cannot be hidden by rerunning and replacing the original record.

## Caching
Cache keys bind declared inputs, revision/dependency hashes, tool/schema identities, workflow hash, policy hash and relevant environment. CAL governance events are not reusable merely because numerical outputs are cached; follow selected CAL run-closure requirements.

## Approval
Approval is a separate authenticated append-only event bound to exact revision, certificate and release scope. Agents and plugins cannot create human approval events.
