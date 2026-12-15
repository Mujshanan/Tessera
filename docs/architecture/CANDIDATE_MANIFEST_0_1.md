# Candidate Manifest and Evidence Reuse Contract 0.1

## Purpose

Bind engineering evidence to an explicit candidate identity and the complete declared static dependency closure. A prior verification result is reusable only when the current candidate is exactly identical under this contract.

## Ownership boundary

This is a Tessera-side provenance contract. It does not implement CAL, replace MovingSpace verification, scan dependencies itself, or authorize engineering approval. A trusted static scanner/build process must supply the dependency closure. CAL remains independently versioned and authoritative for its own verification verdicts.

## Bound identity

The manifest binds:
- candidate ID and version;
- project and immutable revision identity;
- revision snapshot fingerprint;
- design-basis fingerprint;
- canonical input fingerprint;
- sorted dependency entries, each with kind, identity, version and SHA-256;
- an integrity hash over the canonical manifest payload.

Source dependencies must be normalized repository-relative paths. Absolute paths and parent traversal are rejected. Duplicate dependency identities, unknown fields, incomplete closures and malformed digests fail closed.

## Reuse semantics

| Decision | Meaning | Action |
|---|---|---|
| VALID | Both manifests verify and candidate plus dependency closure match exactly | Evidence may be considered for reuse, subject to CAL's own validity checks |
| STALE | Same candidate identity, but a bound version, revision, input or dependency changed | Recompute and reverify |
| UNKNOWN | Missing, malformed, tampered or incomparable identity/provenance | Abstain from reuse; obtain a complete manifest and verify again |

A candidate ID mismatch is UNKNOWN, not STALE: the records do not establish that they refer to revisions of the same candidate lineage.

## Verify → Correct → Reverify

A correction that changes any bound field invalidates reuse of the previous evidence. The corrected candidate requires a new execution and verification. The previous PASS is never copied to the corrected candidate.

## Deliberate limits

- SHA-256 provides integrity detection, not a digital signature or non-repudiation.
- The manifest does not prove that a declared binary was actually executed.
- A hash list is not a dependency scanner. Closure completeness is asserted by the trusted producer and must be independently controlled by CI/build policy.
- Tessera's reuse decision is necessary but not sufficient: CAL must independently validate its evidence and state requirements.
- This module is not yet wired into the M3 runtime cache or MovingSpace CAL sidecar. That integration is a later acceptance step.


## CI branch policy

Assurance and hardening branches are included in the repository test workflow's push and pull-request filters so stacked assurance work receives the same Python 3.12/3.13 and IFC integration checks. A successful run on an earlier head does not validate later commits; acceptance is tied to the exact candidate commit SHA.
