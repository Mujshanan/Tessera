# ESC-001 — Deterministic Engineering Escalation Policy

**Status:** Experimental policy specification, version 1.0.0  
**Implementation:** `tessera_core.escalation`  
**Policy manifest:** `tessera_adapters/engineering_escalation_policy_esc_001.json`

## 1. Purpose and boundary

ESC-001 converts human-by-exception automation into an explicit review hold or
hard stop when a run enters an unverified regime, approaches an engineering
boundary, or reaches a computational stability/cost limit.

Tessera owns the structural triggers and workflow actions. Deterministic
structural verifiers and solvers supply the facts. CAL receives generic
escalation event fields and binds the event to input, policy, candidate and
evidence digests. CAL does not contain FFD, drift, buckling, structural design
or professional-approval rules.

The current implementation is an experimental policy engine. It does not
replace structural analysis, code checks, design-basis approval, or engineering
sign-off.

## 2. Rules

| Rule | Trigger | Action | Engineer action |
|---|---|---|---|
| ESC-ABSTAIN | Domain disposition ABSTAIN or explicit abstain reasons | Hard stop affected candidate | Inspect missing/unparseable witnesses, geometry/datum/interface assumptions, or solver convergence; correct and authorize a new run |
| ESC-RESET | GHRS reset; repeated if count >= 3 or reset_count/evaluated_steps >= 0.15 in current run | Isolated: re-anchor and soft hold. Repeated: disable surrogate and hard stop | Inspect step size, surrogate coverage, and nonlinear/buckling sensitivity |
| ESC-NEAR-LIMIT | General utilization >= 0.90; approved low-sensitivity check >= 0.95; drift >= 0.85; or sharp demand jump | Force exact evaluation; require engineer review; prevent auto-selection | Review load combinations, detailing/ductility margins and modeling/construction tolerance sensitivity |
| ESC-BUDGET | After >= 25 evaluated candidates, p_fb >= p_fb_star; or exact-call/runtime hard cap reached | Fallback threshold: switch to exact-only and review. Hard cap: pause and export verified partial results | Decide budget expansion, tighter search bounds, or partial shortlist |
| ESC-FAIL-BOUNDS | FAIL_BOUNDS on baseline/incumbent, or completed sweep has zero exact PASS candidates | Hard stop optimization campaign | Review governing limit states, member sizing, stiffness strategy and load/capacity assumptions |

A normal non-baseline candidate with FAIL_BOUNDS is rejected as a candidate;
it does not by itself halt the whole sweep.

## 3. Precedence and aggregation

Disposition precedence is ABSTAIN, GHRS_RESET, FAIL_BOUNDS, PASS. The policy
engine emits the ABSTAIN event alone when ABSTAIN applies. Otherwise it
evaluates reset, campaign-critical bounds failure, budget and near-limit
conditions in that order. Multiple applicable events are retained; a lower
priority event never erases a higher priority event.

The aggregate action is the most restrictive action. A host workflow must
enforce the target scope (candidate or batch) and must not treat an event as a
global batch stop unless its action says so.

## 4. Threshold semantics

- Reset rate is cumulative resets divided by evaluated steps in the current
  run. If no steps have been evaluated, the rate is zero.
- The fallback-rate trigger is inactive before the configured warm-up of 25
  evaluated candidates. `p_fb` is a computational fallback frequency, not a
  probability of structural failure.
- The fallback threshold switches the workflow to exact-only/capped evaluation;
  it does not declare a design failed.
- A hard budget cap is reached when exact calls or elapsed runtime are greater
  than or equal to their allocated limits. The host pauses and exports only
  verified results already produced.
- A zero-PASS condition is valid only when `sweep_complete=true`; an
  interrupted or budget-limited sweep is incomplete, not proof of infeasibility.
- Low-sensitivity check IDs must be explicitly approved and supplied by the
  host. The engine does not infer sensitivity class.

## 5. Event binding and CAL boundary

Each emitted decision exposes `to_event_dict()` with:
`run_id`, `candidate_id`, `rule_id`, `disposition`, `severity`,
`workflow_action`, `metrics`, `input_sha256`,
`policy_manifest_sha256`, optional `evidence_sha256`, and required engineer
action. The policy digest is computed from canonical sorted-key JSON and
therefore changes when a threshold changes.

The payload is shaped for the generic CAL escalation contract. This branch
does not alter Tessera's CAL dependency pin or claim that the new CAL event
class is already available in the pinned package. A later adapter can
construct CAL's `EscalationEvent` after that contract is released and pinned.

The digest is a content identifier, not a digital signature, trusted timestamp,
WORM guarantee, or proof that the policy's engineering thresholds are valid.

## 6. Approval and override

A soft hold blocks automatic selection/approval of the affected candidate.
An isolated reset may re-anchor and allow the run to continue collecting
verified data, but the affected item remains review-required.

An engineer override must be a separate, identity-bound, candidate-specific
authorization event. It may authorize a controlled rerun or resolve a
workflow hold after review. It must not convert an objectively failed
mandatory acceptance check into PASS or waive law, code, or professional
duties. Changes to approval-critical candidate inputs invalidate the prior
approval under the host's candidate-governance policy.

## 7. Known limitations

- The engine evaluates supplied facts; it does not independently calculate
  FFD Jacobians, drift, demand derivatives, fallback rates, or solver budgets.
- The sharp-demand-jump trigger is a boolean supplied by a deterministic
  domain evaluator; its numerical definition must be configured by the
  engineering application and bound into its policy/evidence.
- The default thresholds are not universal code limits. They require project,
  design-basis and engineer approval before operational use.
- The policy engine is not yet wired into the production truss workflow's
  task transitions; this change provides the deterministic contract and
  adversarial unit tests first.
