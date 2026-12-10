# TESSERA-APPROVAL-BOUNDARY-001

## Purpose

Engineering approval is an authorization event, not a property that an imported
or AI-generated Structural IR can grant itself. The IR assurance field
`engineering_approval` remains descriptive and must never be used as the
sole release credential.

## Detached approval record

The initial implementation introduces
`tessera_core.approval.EngineeringApprovalRecord`. Its signed payload binds:

- project identifier;
- canonical Structural IR SHA-256;
- source revision;
- engineer identity;
- approval scope;
- issue timestamp;
- signing key identifier.

The record is detached from the IR so that approval cannot be silently carried
forward when the model changes. Any change to the canonical IR, source revision,
project, or requested approval scope invalidates the binding.

## Trust boundary

`verify_engineering_approval` checks the expected bindings and delegates
signature and identity verification to an application-owned
`signature_verifier`. That verifier is a security-critical integration point.
It must resolve the key identifier to an authorized engineer, verify the
cryptographic signature, enforce key validity and revocation, and check the
engineer's authority for the requested scope.

The current implementation does **not** provide a key registry, cryptographic
signature algorithm, identity provider, revocation service, or approval UI.
A permissive callback is not a trusted verifier. Production release must remain
blocked until a trusted verifier is configured and independently tested.

## Fail-closed behavior

Binding mismatch, an invalid signature or identity, or an exception from the
verifier returns a negative verification result. Callers must treat every
result other than `verified == True` as a hold/ABSTAIN condition.

The verifier result is an authorization input to the CAL admission workflow;
it does not replace structural validation, solver verification, evidence
closure, or a separately recorded release decision.

## Scope of this change

This change also introduces the `EXTERNALLY_MAPPED` provenance state and uses it
for member classifications supplied through `member_type_by_guid`. The
classification is no longer mislabeled as an IFC source fact. Section and
material mapping provenance continues to be supplied by the mapping payload and
must be reviewed at the mapping boundary.

The detached approval contract does not yet change the Structural IR assurance
fields, CAL admission, solver execution, or PR #24. Those remain separate
follow-up work.
