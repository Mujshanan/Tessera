# CandidateManifest lifecycle binding 0.1

## Purpose

CandidateManifest 0.1 is now attached to an immutable execution through an
additive SQLite provenance store. The binding is keyed by the manifest's
canonical SHA-256 digest. The manifest payload is stored once by digest and the
execution-to-manifest relation is immutable.

## Binding rules

Before binding, the lifecycle store validates the manifest and checks that
its project ID, revision ID, and revision snapshot fingerprint exactly match
the persisted execution and revision rows. A mismatch is rejected.

A repeated binding of the same execution to the same digest is idempotent.
A different digest cannot replace an existing binding. Database triggers
reject updates and deletes to both manifest records and execution bindings.

## Reuse semantics

- `VALID`: a stored, integrity-valid manifest exactly matches the current candidate.
- `STALE`: both manifests are valid and identify the same candidate, but a
  revision, input, design-basis, version, or dependency changed.
- `UNKNOWN`: the execution has no manifest, a manifest is invalid, or the
  binding cannot be established.

Existing executions are not backfilled. They remain readable, but return
`UNKNOWN` for candidate-bound reuse. This avoids fabricating historical
provenance.

## M3 workflow integration

The M3 truss workflow accepts an optional validated CandidateManifest. When
provided, it checks project, revision, revision fingerprint, and the canonical
fingerprint of the actual structure/load inputs before execution. The
execution is bound to that manifest after the execution row is created.
Without a manifest, the engineering workflow can still run, but its
candidate-provenance status is explicitly `UNKNOWN`; its evidence must not be
treated as eligible for candidate-bound reuse.

The M3 fixture does not yet have a trusted dependency scanner or a complete
design-basis registry. Therefore the workflow does not invent dependency
closure or design-basis provenance. A caller may provide a manifest only when
those upstream sources have actually established it.

## Boundaries

This layer does not execute solvers, replace independent structural
reconciliation, implement CAL, or approve engineering outputs. SHA-256 provides
content integrity detection, not a signature or proof of which binary ran.
CAL remains an independent assurance system.
