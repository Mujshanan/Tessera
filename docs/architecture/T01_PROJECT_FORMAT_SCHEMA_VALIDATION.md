# T01 — Project Format and Schema Validation

**Status:** Prototype implementation on top of PR #86; not a production format release.

## Scope

T01 adds strict validation for the directory interchange representation already emitted by `prototypes/project_container_v0_1`:

- `project.json`: format identity, format/schema versions, stable project UUID and display name.
- `manifest.lock`: project identity, canonical state SHA-256 and artifact records.
- Artifact records: normalized relative path, media type, SHA-256 and byte length.

The SQLite `.tessera` container remains the prototype's working representation. This task does not replace the existing Tessera project/version store, change the container schema, or promote the prototype into `src/`.

## Contract files

- `schemas/project-manifest-0.1.schema.json`
- `schemas/project-lockfile-0.1.schema.json`

Both schemas use JSON Schema Draft 2020-12 and reject unknown fields. The dependency-free Python validator mirrors the import-boundary invariants and is called before the importer processes the export.

## Validation invariants

1. Exact root fields and supported format/schema versions.
2. Canonical lowercase UUID project identity, consistent across manifest and lockfile.
3. Lowercase 64-character SHA-256 digests.
4. Non-negative integer byte lengths (booleans and floats are rejected).
5. Unique, normalized project-relative POSIX artifact paths; reject absolute paths, traversal, drive prefixes and backslashes.
6. Reject duplicate JSON object keys and non-finite numeric constants.
7. Reject unknown fields rather than silently accepting unversioned extensions.

Artifact bytes, file sizes, symlinks, state-hash recomputation and round-trip integrity continue to be checked by the existing container importer/verifier. T01's metadata validation supplements those checks; it does not replace them.

## Explicit limitations

- This v0.1 export contract is the one implemented by PR #86 (`project.json` plus `manifest.lock`). It is not yet reconciled into a final, general-purpose project directory standard with the broader `tessera.yaml` layout proposed in Foundation Pack PR #87.
- No migrations, signatures, encryption, external artifact provider, collaboration protocol or multi-user locking are introduced.
- A valid manifest is not proof of artifact trust, engineering correctness, CAL verification or human approval.
- SHA-256 establishes content identity/integrity only; it does not authenticate authorship.

## Acceptance

- Schema files are committed alongside dependency-free runtime validation.
- The importer invokes strict JSON parsing and manifest/lockfile validation before accepting records.
- Positive and adversarial tests cover malformed metadata, duplicate keys, unknown fields, identity mismatch, digest errors and unsafe paths.
- Full repository CI must pass on this exact PR head before T01 is accepted.
