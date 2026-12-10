# Tessera CAL-001 stable verification snapshot

- Snapshot source commit: `ea2750a710f6526cb9df9e9999f8f45cbe1effff`
- Snapshot source branch: `integration/tessera-cal-001`
- Verification branch: `integration/tessera-cal-001-verify-ea2750a`

This branch exists only to run the full Python test matrix against a stable code snapshot while the working integration branch may continue to receive commits. The verification commit adds this record only; no application code is changed by the snapshot operation.

A passing run on this branch verifies the snapshot code, not subsequent changes on the working integration branch. The branch should remain unchanged during the run.
