# Design basis and code-check contracts 0.1

**Status:** initial data contracts implemented on a feature branch. No design-standard equations are implemented by this change.

## 1. Purpose

This slice establishes a project-level record of the decisions that must exist before a structural design workflow can be released for engineering use, plus a traceable result shape for future provision-level checks.

It does not choose a jurisdiction, building code, loading standard, material standard, risk category, design method, load combination, or serviceability limit on the engineer's behalf.

## 2. Design-basis record

The StructuralDesignBasis schema 0.1 records:
- project and basis identifiers;
- jurisdiction and governing structural code/edition;
- material standard/edition;
- design method (LRFD, ASD, limit-state, or other);
- occupancy/use and risk category;
- SI unit system;
- named load cases with action type and source;
- load combinations with referenced cases, expression, limit state and source;
- serviceability criteria with response, numerical limit, unit and source;
- design life and analysis assumptions;
- draft/approval state, approver and timezone-aware approval timestamp.

Draft records may remain incomplete so missing decisions can be documented. Readiness checks do not fill gaps with defaults. Placeholder language such as "to be confirmed", "TBD", "pending" or "to be selected" is treated as unresolved. An approved record must be complete and carry explicit approval metadata.

The fingerprint is a deterministic content digest. It is not a digital signature, proof of authorship, or approval credential.

## 3. Code-check result contract

CodeCheckResult binds one check to:
- provision and limit-state identifiers;
- design-basis and structural-model fingerprints;
- method identifier and version;
- status: PASS, FAIL, NOT_EVALUATED, INDETERMINATE or NOT_APPLICABLE;
- demand, capacity, utilization and unit for evaluated ratio checks;
- evidence references, assumptions, limitations and explanation.

The result validator checks internal consistency of the recorded demand/capacity ratio and PASS/FAIL threshold. It does not validate the method's equations, input interpretation, code edition, or source authority. A PASS record alone is not evidence of code compliance.

## 4. Implementation sequence

1. Complete the project design-basis schema and fail-closed readiness gate.
2. Add a versioned check-result contract and provenance fields.
3. Audit the existing AISC axial-check proposal (PR #13) against official examples and the adopted standard edition before integrating any formulas.
4. Implement only a narrowly scoped, independently benchmarked check method.
5. Add provision-level input validation, applicability decisions and explicit unsupported-case outcomes.
6. Bind every check to immutable project, model, design-basis and method fingerprints.
7. Integrate load combinations and selected discrete sections only after their provenance and validation contracts are stable.

## 5. Known limitations

- Schema 0.1 is SI-only.
- Load-combination expressions are stored as declared text; this slice does not parse factors or generate combinations.
- No load standard or jurisdictional amendments are selected by default.
- No AISC or other code formula is implemented here.
- No section catalogue, local slenderness classification, connection design, system stability, second-order analysis, or full-building design check is implied.
- Engineering review and approval remain external professional decisions.

