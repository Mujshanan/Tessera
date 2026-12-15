# Tessera Execution Envelope 0.1 (TC-003)

## Purpose

An execution envelope is the canonical, immutable record of what a graph execution consumed, which implementation identities ran, what outputs were produced, and what CAL verdict/evidence references were returned. It binds execution to a project revision and graph fingerprint.

It complements the existing `ProjectVersionStore.executions` row and evidence links. It does not create a second execution lifecycle.

## Required bindings

- Project and immutable revision IDs plus the revision snapshot SHA-256.
- Graph ID and canonical graph SHA-256.
- Sorted node implementation identities: node ID, node type ID/version, host implementation reference.
- Canonical input hash and output hash (null only for failed/abstained execution).
- Runtime/platform identity; optional dependency-lock hash and container image digest.
- Timezone-aware start and completion timestamps.
- Execution status and CAL verdict, kept as separate fields.
- CAL evidence references and an envelope integrity SHA-256.

## State separation

| Concern | Representation | Meaning |
|---|---|---|
| Execution | `execution_status` | Whether node execution completed successfully |
| Assurance | `cal_verdict` | CAL PASS/FAIL/ABSTAIN or NOT_REQUIRED |
| Evidence | `cal_evidence_refs` | References to separately stored CAL evidence |
| Engineer decision | Separate approval record | Human review/approval; never inferred from execution or CAL |

A CAL PASS requires successful execution. Failed or abstained execution cannot claim an output hash. The envelope does not claim code compliance, design certification, construction release, or a digital signature.

## Integrity and storage

The integrity hash is SHA-256 over canonical UTF-8 JSON of every envelope field except `integrity_sha256`, with sorted keys, compact separators, Unicode preserved, and non-finite numbers rejected. Node implementation entries are sorted by node ID before hashing.

The SQLite store attaches one envelope to an existing execution ID. Project/revision identity must match the immutable execution row. Envelope rows are protected by update/delete triggers. Existing schema-v1 databases migrate to schema v2; legacy execution rows remain readable and are not given fabricated envelopes.

## Failed and abstained executions

A workflow that reaches a failed or blocked terminal state also receives an immutable
execution row and envelope. The envelope records `FAILED` when any task failed, or
`ABSTAINED` when the run is blocked without a recorded task failure. Both states
require `output_hash: null` and use `cal_verdict: ABSTAIN` unless a separate
authoritative CAL result is available. A task exception is not itself evidence of a
CAL FAIL.

Failed/abstained runs do not create engineering evidence links or reports. When a
CandidateManifest was supplied and validated, its identity may still be bound to the
failed execution for provenance; this receipt does not make evidence reusable.
Candidate-bound reuse returns `UNKNOWN / EXECUTION_NOT_SUCCESSFUL` unless the
stored, hash-valid envelope records `SUCCEEDED`.

## Limitations

The envelope records declared implementation/environment identity; it does not prove that the host actually ran those binaries or that the environment is reproducible. A runtime adapter must collect trustworthy hashes and timestamps. SHA-256 provides integrity detection, not authorship or non-repudiation. Signatures, approval events, distributed execution, and artifact retention remain separate work.
