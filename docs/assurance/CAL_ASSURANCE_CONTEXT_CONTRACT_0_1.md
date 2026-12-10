# CAL Assurance Context Contract 0.1

Status: implemented in the Tessera integration branch as a versioned validation and hashing contract. It is not yet a complete CAL-kernel protocol feature.

## Purpose

Every CAL admission must identify the exact claim, project revision, physical basis, regulatory disposition, computational method, verification method, qualified domain, provenance roots and scope. A missing or malformed context causes admission to return `ABSTAIN` before solver dispatch.

The manifest is claim-specific. It does not assert that every listed source is truthful, that the root artifacts are externally authenticated, or that the model is physically adequate.

## Canonical contract

Schema identifier: `TESSERA-CAL-ASSURANCE-CONTEXT-0.1`. The machine-readable JSON Schema is `schemas/cal-assurance-context.schema.json`; the Python validator enforces the same contract at the CAL admission boundary.

The top-level object has exactly these sections:

- `identity`: project, immutable revision and claim identity.
- `physical_basis`: model family, geometry/load/support fingerprints, material law and units.
- `regulatory_basis`: `ASSESSED` with authority/code/edition, or explicit `NOT_APPLICABLE` with rationale. `NOT_ASSESSED` is rejected for this CAL admission path.
- `computational_basis`: solver/version, analysis type, dimensionality and model idealization.
- `verification_basis`: primary and distinct independent method, ruleset digest and acceptance claim.
- `qualified_domain`: domain identifier, parameter point and qualification status. A single-point case must set `envelope_claim=NONE`.
- `provenance`: trust level, authentication disposition and non-empty root artifact records with SHA-256 digests and named authorities.
- `scope`: included claims, excluded claims and an explicit unknown-risk register.

Unknown top-level and section fields are rejected in version 0.1. This is intentional: extensions require a new schema version rather than silently changing the meaning of a hashed manifest.

## Binding and invalidation

Tessera validates the manifest, computes a canonical SHA-256 fingerprint, and includes both the complete manifest and its fingerprint in the CAL admission task inputs. Therefore the CAL task input hash and admission binding cover the context. CAL verification carries the same context fingerprint forward, and Tessera stores it in the resulting evidence context fingerprints.

A change to a context field changes its fingerprint and the CAL input binding. Existing evidence must not be reused for a different context. The workflow uses revision/run-scoped admission, verification and evidence tasks; a changed project revision also changes the context identity and dependent execution.

The fingerprint is an integrity identifier, not an authentication signature. Hashing a manifest cannot establish the truth or independence of its sources.

## Current truss fixture declaration

The current three-member demonstration is deliberately narrow:

- 2D, pin-jointed, linear-elastic truss.
- Linear-static OpenSeesPy analysis.
- Independent direct-stiffness numerical reference.
- One exact project revision and parameter point.
- Numerical solver/reference reconciliation only.

The fixture declares `SINGLE_POINT_CASE_ONLY` and `envelope_claim=NONE`. Its provenance is `LOCAL_HASHED_REVISION` and `UNSIGNED`; the local project-version store is named as the authority, not represented as an external signing authority.

The regulatory basis is explicitly `NOT_APPLICABLE` because this fixture does not perform design-code checks. The excluded scope explicitly includes code compliance, buckling, nonlinear behavior, connections, physical validation, continuous-envelope safety and professional approval.

This means a numerical CAL PASS cannot be read as a structural design approval or as evidence that the model's assumptions are true.

## Implemented controls and remaining work

Implemented in this branch:
- Exact-key and schema validation.
- Mandatory project/revision/claim identity.
- SHA-256 format validation for context dependencies.
- Explicit regulatory disposition and rationale.
- Distinct primary and independent methods.
- Single-point versus bounded-envelope declaration.
- Provenance root shape and trust/authentication consistency.
- Included/excluded scope and unknown-risk register.
- Canonical context fingerprint.
- CAL admission abstention when context is missing or mismatched, with machine-readable `CONTEXT_INCOMPLETE`, `CONTEXT_MISMATCH`, `CONTEXT_INVALID` and `CAL_ADMISSION_INPUT_INVALID` reason codes.
- Context is explicit in the graph admission-node config (therefore included in graph identity/cache inputs), the CAL admission input binding and Tessera evidence fingerprints.
- Tests for missing fields, unrecognized fields, false envelope claims, unsigned external trust, changed context and missing-context abstention.

Not implemented or not claimed:
- Cryptographic signatures or externally authenticated roots.
- Proof that provenance roots are independent of the claim.
- General provenance-DAG cycle/well-foundedness analysis.
- Automated continuity/nonconvex boundary certification.
- Representation-transition qualification.
- Regulatory code checking.
- Full CAL-kernel native typed context protocol or signed execution attestation.
- A complete unknown-risk discovery process.

The threat model remains a design and review artifact for these remaining obligations; this contract does not close all five threat classes.
