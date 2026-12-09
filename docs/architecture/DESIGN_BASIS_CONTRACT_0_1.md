# Structural design-basis contract 0.1

**Status:** first implementation increment; schema and tests are proposed on a feature branch.  
**Scope:** project-level design decisions consumed by later structural analysis and code-check workflows.

## Purpose

A structural code check is only meaningful when the project design basis is explicit. Tessera must not infer a jurisdiction, code edition, material standard, design method, occupancy, risk category, loading standard, load combination, or serviceability limit from a model file or from a software default.

This contract separates:
1. **Canonical model data:** geometry, members, materials, sections, supports and applied actions.
2. **Design basis:** the governing criteria and project decisions used to interpret the model and its actions.
3. **Analysis result:** the response produced by a declared solver and analysis configuration.
4. **Code-check result:** a standard-specific calculation using the applicable design basis, member data and analysis effects.
5. **Approval:** an engineer-controlled decision, not an automatic consequence of a passing software check.

## Schema 0.1

The Python contract is tessera_core.design_basis.StructuralDesignBasis.

| Field group | Required content |
|---|---|
| Identity | Basis ID, project ID and schema version |
| Jurisdiction | Explicit jurisdiction or authority |
| Governing code | Structural design code name and edition |
| Loading standard | Adopted actions/loading standard name and edition |
| Material standard | Name and edition |
| Design method | LRFD, ASD, limit-state method or explicitly declared other method |
| Project classification | Occupancy/use and risk category |
| Units | SI only in schema 0.1, matching the current canonical truss model |
| Actions | Named load cases with source and description |
| Combinations | Explicit expression, limit state, source and referenced load-case IDs |
| Serviceability | Response, numerical limit, units and source |
| Assumptions | Explicit analysis assumptions |
| Approval | Draft/review/approved state; approved records require reviewer and timezone-aware timestamp |

The action-case records identify load cases; actual forces and model data remain in the canonical structural model. Combination expressions are stored as declared project inputs in this first schema. They are not parsed or evaluated by the schema validator.

## Fail-closed readiness

Draft and in-review records may be incomplete so unresolved decisions can be recorded. readiness_gaps() reports missing required decisions. assert_ready_for_design() requires a complete, explicitly approved record. An approved record cannot contain missing mandatory design-basis fields.

No jurisdiction, code edition, load factor, resistance factor, risk category, or serviceability limit is supplied by a default. A missing value blocks readiness.

## Explicit non-claims

Schema 0.1 does not:
- interpret or validate the legal applicability of a code;
- generate load magnitudes, load combinations or load factors;
- calculate structural response or member capacities;
- implement AISC, Eurocode or other design provisions;
- classify section slenderness or check connections;
- establish code compliance, safety or professional approval;
- support US customary units (a later schema version must add explicit unit conversion and tests).

The existing AISC 360-22 axial-check prototype remains a separate, limited code-check workstream. This design-basis contract does not merge, replace or expand that prototype.

## Acceptance tests

- Incomplete drafts remain recordable but cannot pass the design-readiness gate.
- Approved records require complete mandatory fields and approval metadata.
- Load combinations must reference known load cases.
- Duplicate identities, non-finite values, invalid units and malformed approval timestamps are rejected.
- Fingerprints change when any declared design-basis input changes.


## Code-check result contract

The companion module tessera_core.code_checks defines a provision-level CodeCheckResult. Each record is bound to the design-basis and canonical-model fingerprints and identifies the method and method version. It records the provision, limit state, status, evidence references, assumptions, limitations and explanation.

The initial statuses are PASS, FAIL, NOT_EVALUATED, INDETERMINATE and NOT_APPLICABLE. PASS/FAIL records require a non-negative demand, positive capacity, unit and internally consistent demand/capacity utilization. A PASS must have utilization at or below 1.0; a FAIL must exceed 1.0. Unevaluated outcomes cannot carry numerical pass/fail ratios.

This validator checks record consistency only. It does not check a design formula, applicability clause, standard edition, input interpretation or authoritative source. A PASS record is not, by itself, evidence of code compliance. Standard-specific calculation methods must be separately versioned, independently benchmarked and reviewed.

