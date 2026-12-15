# Execution Envelope ↔ CandidateManifest Binding 0.1

## Purpose

This additive bridge binds an existing Execution Envelope 0.1 to the immutable
CandidateManifest record already attached to the same execution. It avoids
changing either upstream contract or importing the unmerged execution-envelope
branch and its unrelated graph-port dependency stack.

## Receipt

The bridge creates a canonical SHA-256 receipt containing:
- execution ID and execution-envelope integrity digest;
- project, revision, and immutable revision snapshot fingerprint;
- CandidateManifest SHA-256 recorded by CandidateManifestLifecycle.

The receipt is a binding record, not a replacement execution envelope, digital
signature, runtime attestation, engineer approval, or construction release.

## Fail-closed verification

Verification returns BOUND only when:
1. the execution envelope's own integrity digest is valid;
2. the receipt digest is valid and its execution/revision identity matches;
3. CandidateManifestLifecycle reports an immutable BOUND record;
4. the receipt's manifest hash equals the lifecycle record's hash; and
5. project, revision, and revision fingerprint agree across all three records.

Missing, legacy, malformed, tampered, or inconsistent data returns UNKNOWN.
The bridge never infers or fabricates a manifest for a legacy execution.

## Persistence and production integration

CandidateManifestLifecycle remains the authoritative immutable execution-to-
manifest store and now also persists one immutable binding receipt per execution.
The receipt is stored in an additive table protected by update/delete triggers.
ProjectVersionStore stores the canonical execution envelope in its schema-v2
migration, also protected by update/delete triggers. Existing schema-v1
databases migrate without fabricated envelopes for historical executions.

The M3 production workflow now creates and attaches the envelope during evidence
finalization, then creates and persists the candidate binding receipt when a
CandidateManifest is present. It reports UNKNOWN when no manifest is bound.
The receipt is reloaded and reverified against the stored envelope and manifest
before the workflow reports BOUND. Restart tests exercise both persisted records.

## Non-claims

The bridge does not prove that declared code was actually executed, that the
dependency closure is complete, or that the solver is correct. Dependency
closure still requires a trusted static scanner. CAL remains independent, and
engineer approval remains a separate decision.
