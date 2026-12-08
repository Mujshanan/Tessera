# Tessera Workflow Engine v0.2 — dependency-aware execution

## Change from v0.1
Cache keys now include fingerprints of actual upstream outputs, not only caller-supplied static input labels. An upstream parameter change therefore changes downstream cache keys transitively. Unaffected branches can still reuse cache entries.

## Execution ledger
A SQLite event ledger records run ID, task ID, state, cache key, effective input fingerprint, output fingerprint and structured event details. The prototype uses an in-memory SQLite database to test schema and write/read behaviour. Production must use durable storage, transactions, access control, backup and retention policies.

## Cache identity
Cache key = hash(operation ID, operation version, execution environment fingerprint, effective input fingerprint). Effective inputs include static task inputs and fingerprints of direct upstream outputs. Production adapters must fingerprint solver version, adapter version, model settings, relevant dependencies and execution configuration.

## Required production behaviour
- Change in any upstream output invalidates downstream cache keys.
- Unchanged independent branches may reuse cache entries.
- Failed or blocked prerequisites block dependent tasks.
- Missing outputs are never accepted as successful results.
- Cache entries and execution events are distinct: cache reuse still creates a new run event.
- CAL independently decides whether a result is acceptable and whether prior evidence remains valid.

## Prototype boundary
The Deepnote regression uses synthetic handlers and in-memory SQLite. It proves the cache-key dependency design and ledger mechanics only; it does not prove durable storage, concurrency safety, solver correctness or engineering validity.

## Next integration gate
Connect one existing structural solver through an adapter with a small benchmark model, explicit units and boundary conditions, captured solver/version/configuration fingerprints, and independent hand/reference checks. Do not call the adapter certified until the comparison and failure tests pass.