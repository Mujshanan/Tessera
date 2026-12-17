# Office Release Control v1

## Purpose

Tessera supports overlapping office workflows. Shadow runs, draft results,
and newer template versions can be evaluated without interrupting established
office processes. This release boundary prevents those results from entering
controlled deliverables.

## Three independent state dimensions

- Execution mode: shadow or certified_pilot.
- Computational verdict: ABSTAIN, FAIL, or PASS, with precedence
  ABSTAIN > FAIL > PASS when aggregating required checks.
- Professional approval: PENDING, APPROVED, or REJECTED, recorded
  separately from computational certification.

A computational PASS is not professional approval. A computationally
CERTIFIED row remains unreleasable until the configured approval roles and
evidence/revision checks are complete.

## Export authorization

The release-control boundary authorizes only explicitly selected artifact rows.
Every selected row must:

1. Belong to a certified_pilot run.
2. Be CERTIFIED, not DRAFT_UNVERIFIED or SHADOW_ONLY.
3. Match an exact (template_id, template_version) in the trusted release
   policy.
4. Carry the same manifest digest as its parent run audit.
5. Have CAL evidence reported as VERIFIED.
6. Belong to the current project revision.
7. Have every required approval role approved, with no rejection recorded.

Any missing, stale, invalid, mismatched, pending, or rejected condition blocks
the entire selected export. Unknown and duplicate artifact IDs are rejected.
The policy and evidence/revision statuses must come from trusted registry,
CAL, and project-revision services, never from model-generated payload fields.

## Operational boundaries

- Shadow artifacts remain available for internal comparison, never client/site
  deliverables.
- Draft artifacts may be reviewed and corrected but cannot be exported as
  certified quantities.
- A newer template version does not inherit approval from an older version.
- Changing project revision, template version, solver/evidence dependencies,
  or gate configuration requires a new run and manifest.
- EoR approval is a professional workflow record; this module does not create
  signatures or assert that an approval is legally valid.
- Site conditions, construction quality, unmodeled effects, and EoR
  responsibility remain outside computational certification.

## Integration boundary

This module is a pure policy decision function. It is not yet wired into
BoQ, schedule, drawing, or supervision exporters. Exporters must call this
gate and refuse output when ReleaseDecision.allowed is false. Persistent
approval records, run-ID uniqueness, authenticated identities, and CAL
manifest verification remain responsibilities of the corresponding services.
