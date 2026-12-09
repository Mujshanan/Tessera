# Tessera vertical slice v0.2

## Goal
Demonstrate one controlled chain: validated parameter set → deterministic geometry → Project Engineering Graph dependency traversal → selective downstream invalidation.

## Canonical contract
- Parameter values are normalized to SI units before fingerprinting.
- Parameter schema defines required fields, dimensions, bounds and permitted values.
- Every generated object records a deterministic fingerprint of its canonical inputs and schema version.
- Directed edges point from an upstream dependency to the downstream object or operation.
- A changed upstream fingerprint marks descendants stale; unrelated branches remain current.
- A stale result is not silently reused. Re-execution is a separate workflow-engine responsibility.

## Current prototype boundary
The Deepnote test uses a synthetic rectangular member. It validates finite values, bounds, missing/unknown fields, deterministic geometry fingerprints and selective invalidation. Solver, design-check and documentation nodes are placeholders and are not executed.

## Next implementation
1. Replace the illustrative graph with a versioned project schema and persistent store.
2. Add explicit relation semantics and edge-specific invalidation policies.
3. Add task state machine: READY, RUNNING, SUCCEEDED, FAILED, BLOCKED, STALE.
4. Add execution cache keyed by operation version + input fingerprints + environment fingerprint.
5. Connect one real solver adapter and an independently checkable benchmark before claiming engineering validity.
