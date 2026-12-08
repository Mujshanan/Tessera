# Milestone 2 — Engineering Version Control

**Status:** Initial implementation in progress  
**Branch:** milestone-2/engineering-version-control

## Objective

Give every engineering project a durable, recoverable revision history. A result and its evidence must be attributable to the exact project revision and execution configuration that produced them. A later edit must not silently rewrite history or allow an old result to appear current.

## Data model

- **Project:** stable project identity.
- **Revision:** immutable snapshot, parent revision, schema version, canonical snapshot fingerprint, author, timestamp and message.
- **Branch:** mutable named reference to a revision (for example main, option-a, option-b). Branch-head updates use optimistic concurrency.
- **Execution:** immutable link to a revision plus model, solver, rules and result fingerprints.
- **Evidence link:** evidence identity and fingerprint linked to the execution that produced it.

A restore is a **new revision** whose snapshot is copied from an earlier revision. It never moves a branch pointer backwards or edits history.

## Initial persistence choice

Use SQLite for the first local project store:
- explicit schema version (PRAGMA user_version);
- foreign-key enforcement;
- WAL and FULL synchronous mode for file-backed databases;
- transactionally committed branch-head changes;
- immutable revision rows enforced by database triggers;
- optimistic expected-head check to reject stale writers.

This is a local single-node baseline. Backups, multi-process deployment, network filesystems, distributed collaboration, migration tooling beyond schema v1 and crash-recovery qualification remain open work.

## Semantic comparison

Compare project objects by stable object ID, then compare their structured fields. Report added, removed and modified objects and metadata changes. A GUID or object ID is an identity aid, not proof that two geometries or semantic objects are equivalent. IFC identity reconciliation belongs in M4.

## Stale-result policy

The initial implementation is deliberately conservative: an execution is CURRENT only while its recorded revision is the branch head. When the branch advances, it becomes STALE. This prevents accidental reuse but can invalidate a result after an unrelated documentation-only change. M3 will refine reuse around explicit dependency/scope fingerprints and PEG invalidation.

Every execution records model, solver, rules and result fingerprints. Evidence is linked to that execution. A fingerprint provides identity/integrity comparison; it does not prove engineering correctness, authorship or non-repudiation.

## Acceptance tests

1. Old snapshots remain unchanged after a new revision.
2. Branches can diverge from a common revision.
3. Stale writers are rejected.
4. Restore creates a new revision with the old snapshot content.
5. Semantic diff identifies object additions, removals and field changes.
6. Executions and evidence remain linked to their exact revision.
7. Advancing the branch marks earlier executions STALE.
8. Database triggers reject revision update and deletion.

## Explicit non-claims

This milestone is not yet a collaborative cloud version-control service, IFC-aware merge engine, engineering approval workflow, digital-signature service, immutable off-site archive or selective solver-reuse engine. The first stale-result policy is conservative, not optimised.
