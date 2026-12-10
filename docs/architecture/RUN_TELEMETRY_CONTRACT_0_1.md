# Run telemetry contract

**Schema:** `run-telemetry-record.schema.json`  
**CSV export:** `run_telemetry.csv`  
**Granularity:** one record per sweep or candidate batch  
**Status:** draft contract; example values are illustrative, not measured results.

## Purpose

This is the compact operational telemetry record shared by office and research tracks. It complements the richer TB-PROD-001 experiment run record: telemetry captures sweep-level performance and governance events, while the benchmark record captures the controlled experimental run, operator effort, acceptance outcomes and cost accounting.

## Invariants

The JSON Schema validates field types and ranges. The telemetry validator must additionally enforce these cross-field rules:

- `exact_runs_saved = exact_runs_baseline - exact_runs_used`; reject negative savings.
- `exact_runs_saved_pct = exact_runs_saved / exact_runs_baseline`, within a documented rounding tolerance.
- `escalations.total = sum(escalations.by_rule values)`.
- `p_fb < p_fb_star` is the strict break-even condition. Equality does not qualify.
- `verified_pass_count` counts only candidates accepted by the configured exact-reference and CAL verification path; it is not a surrogate prediction count or engineer approval count.
- `surrogate_false_pass_count` is determined by comparing surrogate-positive cases against exact-reference outcomes.
- `time_to_first_shortlist_sec` cannot exceed `wall_clock_sec` when non-null.
- `provenance_sha256` is computed over a canonical, documented serialization of the run evidence. Do not hash the record containing its own digest.

JSON Schema alone cannot express all arithmetic relationships above; implement them in a deterministic validator and test both valid and invalid records.

## Interpretation rules

- Exact-run savings are a compute-efficiency measure, not a quality or productivity measure by themselves.
- A favorable fallback rate does not establish surrogate accuracy. Boundary false-pass rate, derivative errors, OOD coverage and Pareto preservation remain separate qualification requirements.
- Any surrogate false pass must be investigated and must not be counted as a verified pass.
- Escalations are not inherently failures. They are governance events; analyze their rule-level distribution and the engineer time they consume.
- Hashes provide tamper evidence only. They do not make storage immutable or prove the truth of the underlying engineering data.
- A CAL PASS is limited to its declared contract and is not code compliance or professional sign-off.

## CSV

The accompanying CSV uses one row per sweep. Empty values represent unavailable optional context, not zero. Preserve the raw JSON record as the canonical source; treat CSV as a flat analytics export.

## Example

The example JSON and CSV row are illustrative only. The sample digest is a placeholder and must not be used as a real provenance digest.
