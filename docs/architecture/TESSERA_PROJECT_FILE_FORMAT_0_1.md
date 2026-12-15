# Tessera canonical project file format — proposal v0.1

**Status:** Prototype specification; not a frozen compatibility standard.  
**Canonical working artifact:** `<project-name>.tessera`  
**Initial container implementation:** SQLite.  
**Directory representation:** deterministic, inspectable interchange/export form.

## 1. Decision

A Tessera project is a portable, independently identifiable engineering package. The native `.tessera` file is its canonical working representation. Tessera UI, agents, workflow editor, adapters and orchestration operate on this project; they must not create a competing hidden source of truth.

Directory export is a first-class interoperability representation for Git, external tools, inspection and archival. It is not a second independently authoritative project.

## 2. Container contents

The v0.1 prototype stores:

- project format, format version and schema version;
- stable project UUID and display name;
- path-addressed artifact bytes and media types;
- SHA-256 and byte length for each artifact;
- immutable revision sequence and canonical state hash.

The prototype intentionally does not yet define collaboration, encryption, compression, external blob references, signatures, merge semantics, or schema migration procedures.

## 3. Canonical state identity

Canonical JSON is UTF-8, sorted by key, compact separators, and no insignificant whitespace. Artifact entries are sorted by normalized relative POSIX path. The state hash is SHA-256 over the canonical JSON object:

```json
{
  "format": "tessera-project",
  "format_version": 1,
  "schema_version": 1,
  "project_id": "<stable UUID>",
  "name": "<project name>",
  "artifacts": [
    {
      "path": "model/input.json",
      "media_type": "application/json",
      "sha256": "<artifact SHA-256>",
      "size_bytes": 123
    }
  ]
}
```

Presentation-only metadata must not affect engineering-state identity. The exact fields included in the hash are part of the format contract and must change only through a versioned specification.

## 4. Directory export contract

An exported directory contains:

- `project.json`: project identity and schema metadata;
- `manifest.lock`: sorted artifact records and canonical state hash;
- `artifacts/`: artifact bytes at their normalized relative paths.

Import must validate format versions, project identity, path safety, duplicate paths, byte lengths, artifact hashes and canonical state hash before accepting the project. An unchanged export/import round trip must preserve project UUID and canonical state hash.

## 5. Security and integrity requirements

- Reject absolute paths, parent traversal, drive-qualified paths, backslash path ambiguity and duplicate artifact paths.
- Never overwrite an existing project file or export target implicitly.
- Verify artifact bytes against stored SHA-256 and length before export, import or CAL handoff.
- Do not trust a manifest merely because it is self-consistent; CAL must independently validate declared evidence and engineering obligations.
- Treat project files and imported artifacts as untrusted input.
- Define resource limits, archive-bomb defenses (if ZIP support is added), and SQLite defensive/open modes before production release.

## 6. CAL boundary

CAL consumes explicit artifact identities, hashes, provenance and verification evidence. It does not trust Tessera UI state, AI agent claims, or a successful file import. Missing, stale, inconsistent or inconclusive evidence must fail closed or result in ABSTAIN according to the applicable CAL contract.

## 7. Acceptance gates

1. Create/open/save/close/reopen without data loss.
2. Export/import preserves project UUID and canonical state hash.
3. Artifact tampering, missing files, unsafe paths and manifest inconsistencies are rejected.
4. Interrupted writes and interrupted exports have defined recovery behavior.
5. Project inspection and integrity verification work without the Tessera UI or agent runtime.
6. CAL verifies exported evidence independently.
7. A structural engineering vertical slice persists inputs, solver outputs, references, review state and CAL evidence.
8. Compatibility and migration tests cover every supported schema version.

## 8. Promotion rule

This remains an isolated prototype until the repository CI runs its tests, the format receives security review, large-file behavior is benchmarked, crash recovery is demonstrated, and the in-review project/workflow stack is reconciled. Only then may selected components move into `src/tessera_core/`.
