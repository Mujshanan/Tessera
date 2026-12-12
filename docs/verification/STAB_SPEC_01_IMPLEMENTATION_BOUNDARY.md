# STAB-SPEC-01 — §6.2.5.1 slenderness screening implementation boundary

## Approved scope

The implementation evaluates each principal axis independently. It computes
\(\lambda=k\ell_u/r\), applies the nonsway limit of 22 or the braced-column
limit \(\min(34+12M_1/M_2,40)\), and uses non-strict comparisons. Radius
selection is explicit: \(\sqrt{I_g/A_g)\), 0.30 times the rectangular
dimension in the axis direction, or 0.25 times circular diameter.

## Fail-closed unresolved matters

- A braced-column moment ratio below -0.5 returns ABSTAIN pending confirmation
  of the lower-bound rule.
- Any transverse load between supports returns ABSTAIN pending confirmation
  of its moment-ratio treatment.
- A zero M2 is rejected pending a reviewer-approved alternative.
- No additional slenderness ceiling is implemented.
- The k<1 sway restriction is a conservative input policy, not asserted here
  as a verbatim ACI requirement.

## Verification boundary

The independent reference recomputes radius, slenderness, moment ratio, branch,
limit, status and unresolved-rule abstentions. Passing this reference establishes
arithmetic parity only. It does not establish source authenticity, local adoption,
full ACI compliance, second-order analysis adequacy, or engineer design approval.
