# T02 — Project Identity, Revision and Artifact Integrity

**Status:** Contract and adapter prototype; production revision-store integration is not yet complete.

## Objective

Connect the portable project format to the repository's existing revision history and existing execution-envelope contract. T02 does not introduce a parallel VCS, a second execution-envelope format, or a new authoritative project database.

## Existing systems retained

- The existing project/version-control store remains the sole authority for revision creation, branches, branch heads, optimistic concurrency and restore operations.
- The `.tessera` SQLite container remains a project persistence/export prototype.
- The existing `schemas/execution-envelope-0.1.schema.json` remains the execution-envelope shape. T02 validates and binds its `project_id`, `revision_id`, `revision_fingerprint` and `integrity_sha256`; it does not define a competing envelope.
- The existing execution envelope's graph, node implementation, runtime, outcome, CAL verdict and evidence-reference fields remain intact.

## Portable revision records

`schemas/revision-record-0.1.schema.json` defines a portable integrity record containing:
- stable portable revision UUID;
- portable sequence number;
- parent revision UUID;
- canonical project-state SHA-256;
- previous revision-record SHA-256;
- revision-record SHA-256.

The existing prototype's SQLite revision table uses integer primary keys and parent integers. `adapt_sqlite_revision_rows()` maps those existing keys to deterministic UUIDv5 identifiers scoped by the stable project UUID. The portable sequence is ordered from the existing revision rows; it does not create new revisions or mutate the database. Parent links must match the existing history.

Revision-record hashes use domain separation with `TESSERA:REVISION:0.1\0`. The declared canonical JSON profile is sorted-key compact UTF-8 JSON with non-finite numbers rejected. This is not claimed to be RFC 8785/JCS.

## Execution-envelope binding

The validator consumes the existing `TESSERA-EXECUTION-ENVELOPE-0.1` shape and checks:
1. The envelope belongs to the expected project UUID.
2. Its revision UUID exists in the portable revision chain.
3. Its `revision_fingerprint` equals that revision's state hash.
4. Its `integrity_sha256` recomputes over the envelope excluding that integrity field, using the T02 domain-separated envelope hash.
5. When an artifact index is supplied, `input_hash` equals the hash of the sorted artifact path/hash/byte-length manifest.

The envelope is an immutable statement of execution context. It is not the execution outcome, CAL verdict, or human release approval. The existing schema's CAL and evidence fields remain separate from project revision identity.

## Artifact identity

A path is a locator, not an identity. Artifact identity is the tuple of project-relative path, SHA-256 and byte length in the exact revision's state. Replacing artifact bytes at a path must create a new revision through the existing version-control API. Execution input hashes must be calculated from the exact artifact manifest used by the execution.

## Trust boundaries and non-claims

- SHA-256 establishes content identity/integrity relative to a trusted digest; it does not authenticate authorship or prove engineering correctness.
- A hash chain detects tampering only if a trusted chain head is retained or externally anchored. T02 does not add signatures or external anchoring.
- This prototype does not yet add database immutability triggers, signed revision attestations, branch concurrency, database migrations, historical revision export/import, or crash-recovery behavior.
- The SQLite prototype's current revision rows are not yet guaranteed immutable at the database layer. The production adapter must use the existing revision-store immutability guarantees and reject updates/deletes.
- External solver dispatch must persist intent before dispatch and reconcile unknown outcomes rather than blindly retry. This is governed by the existing execution-recovery design, not implemented by this T02 contract module.
- CAL verdicts/certificates and human approvals must remain separately authenticated, hash-bound records referencing the exact execution. Tessera must not synthesize or upgrade CAL verdicts.

## Acceptance gates

1. Adapter maps the existing revision store to portable IDs deterministically without creating an independent revision sequence.
2. Branching and restore semantics remain those of the existing version-control store.
3. Export/import preserves project ID, portable revision IDs, parent links and revision hashes.
4. Artifact hashes and lengths are recomputed at import and execution admission.
5. Existing execution envelopes are checked against the exact project/revision fingerprint and artifact manifest.
6. Execution intent, solver result, CAL verdict and human approval remain distinct records.
7. Tests reject modified revision parents, chain links, state fingerprints, envelope integrity and artifact input manifests.
8. Full repository CI passes on the exact PR head before acceptance.
