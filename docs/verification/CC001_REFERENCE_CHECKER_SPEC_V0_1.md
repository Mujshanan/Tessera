# CC-001 Reference Checker Specification v0.1

**Status:** Initial software contract only. Not an ACI 318-25 interpretation, design method, or approved design procedure.  
**Code basis:** ACI 318-25 SI edition, subject to licensed-source review and applicable errata.  
**Implementation:** `tessera_core/rc_column_reference_models.py`

## 1. Purpose and boundary

CC-001 is the first end-to-end reinforced-concrete column verification workflow. The reference checker will produce traceable clause-level results for a declared design snapshot. It must not infer missing design inputs, silently choose code parameters, or treat numerical agreement as proof of code compliance.

The initial implementation establishes result contracts, deterministic aggregation, and an executable input-readiness precheck with an independently coded geometric/arithmetic reference. It does not yet calculate slenderness, axial strength, biaxial interaction, shear, or detailing.

## 2. Required execution groups

The planned sequence is:

1. **PRECHECK** — input schema and geometry, source-reference presence, restraint/effective-height provenance, load-combination identity, and computational convergence/residual/conditioning evidence before downstream checks.
2. **SLENDERNESS** — axis-specific slenderness classification, applicability of second-order analysis, magnification and stability evidence.
3. **AXIAL_CAP** — nominal axial strength and applicable design-strength upper bound.
4. **BIAXIAL_PM** — axial-flexural resistance for the declared section, reinforcement and load combination.
5. **SHEAR** — applicable shear directions, demand, resistance and upper limits.
6. **DETAILING** — reinforcement ratio, cover, spacing, transverse reinforcement and confinement requirements.

This is an execution plan, not a claim that every listed item maps one-to-one to a single ACI clause. Exact applicability and source references must be resolved from the licensed SI edition before implementing the mechanics.

## 3. Implemented input-readiness precheck (v0.1)

Files:
- `tessera_core/rc_column_precheck.py`
- `tessera_core/rc_column_precheck_verifier.py`
- `tests/test_rc_column_precheck.py`

The precheck currently evaluates:
- strict `RCColumnDesignInput` schema validity (invalid payloads raise validation errors and the workflow converts them to ABSTAIN);
- reinforcement bar-centre positions against the declared cover/link/bar envelope;
- presence of references for code basis, load combination, restraint model, effective height, reinforcement layout, cover basis and both material specifications;
- the declaration that all longitudinal bars are laterally restrained;
- bar count, individual bar area, total longitudinal steel area, gross section area, steel ratio and geometric clearance limits.

The independent reference recomputes the geometric envelope and reinforcement metrics without importing production precheck helpers, and checks the canonical input fingerprint. Tests cover complete references, missing-reference ABSTAIN, invalid/missing input, geometry rejection, independent parity and tampered metrics.

**Interpretation limit:** a record ID means only that a reference was supplied. The precheck does not authenticate or review the referenced document, establish that an effective-height assumption is correct, verify the load combination, or decide whether a code requirement is satisfied. Its PASS means `READY_FOR_ENGINEERING_CHECKS` only. The main nominal workflow now requires precheck evidence references, runs the independent precheck reference, and binds the precheck result/reference into the CAL admission input. The CAL-side nominal verifier independently recomputes the precheck geometry/fingerprint and validates required-clause coverage and reference presence before reconciling the nominal interaction cloud. The verifier fingerprints the precheck engine and reference implementation as execution dependencies. It remains a nominal parity workflow and cannot issue a design-compliance PASS.

Binary PRECHECK predicates may have no numerical ratio or margin. They must identify the tested predicate in `metric_name`; no artificial demand/capacity ratio is permitted.

## 4. Clause result contract

Each result records:
- clause identifier, category, optional axis and load-combination ID;
- whether the obligation is required by the governing verification contract;
- status: PASS, FAIL, ABSTAIN or NOT_APPLICABLE;
- verification status: VERIFIED, INDEPENDENTLY_REPRODUCED or NOT_VERIFIED;
- reason code and applicability rationale where relevant;
- optional explicit-unit demand and capacity;
- ratio definition, ratio and signed margin;
- source-record identifier.

Every quantity carries an explicit SI unit. Demand and capacity must use the same unit. A capacity denominator must be positive.

For comparable checks:

- `DEMAND_OVER_CAPACITY`: ratio = demand / capacity.
- `REQUIRED_OVER_ACTUAL`: ratio = required / actual.
- margin = 1 − ratio.

Positive margin is on the satisfying side; zero is at the limit; negative is a violation. Checks with a different mathematical form must define a reviewed normalization before they can use this margin convention. PASS and FAIL require a finite, internally consistent ratio and margin. A non-comparable observation must not be forced into this schema as a fabricated margin.

## 5. Applicability, verification and aggregation

- A documented NOT_APPLICABLE result is acceptable; an undocumented one is unresolved.
- A required ABSTAIN blocks an overall PASS.
- A required result marked NOT_VERIFIED blocks an overall PASS and cannot govern an authoritative FAIL.
- A required clause absent from the result set is recorded as missing and forces ABSTAIN.
- A verified or independently reproduced required FAIL remains visible even when another required obligation forces overall ABSTAIN.
- Overall precedence is ABSTAIN > FAIL > PASS.
- Governing FAIL is the most negative margin, then deterministic lexical tie-break by clause ID, axis and load-combination ID.
- Tightest PASS is the smallest nonnegative margin using the same deterministic tie-break.
- The governing ABSTAIN is selected deterministically and reported separately from the governing FAIL.

The required-clause set is supplied by the versioned verification contract. A calculation module cannot make its own check optional by setting a local flag.

## 6. Slenderness interpretation guard

A slenderness threshold used to decide whether second-order effects may be neglected is a classification/applicability decision. Exceeding that threshold does not, by itself, establish structural failure. The workflow must distinguish:
- classification of the member;
- whether second-order analysis is required;
- whether the selected magnification/analysis method is valid;
- final strength and stability acceptance.

## 7. Golden-vector acceptance criteria

The initial contract tests cover:
1. five synthetic CAL-GV-ACI318-25-COL golden vectors: clean PASS, multiple FAIL, exact-limit PASS, ABSTAIN-over-FAIL, and equal-margin deterministic tie-break;
2. order-invariance for the multiple-failure and equal-margin vectors;
3. explicit units and rejection of non-finite quantities;
2. ratio/margin consistency and compatible demand/capacity units;
3. deterministic governing-failure and tightest-pass selection;
4. required ABSTAIN overriding FAIL without erasing the failure finding;
5. missing required clauses forcing ABSTAIN;
6. unverified findings not becoming authoritative certification;
7. documented non-applicability;
8. duplicate clause-result rejection.

Subsequent engineering golden vectors must additionally demonstrate:
- same canonical input yields same clause results and fingerprints;
- changing an input changes the relevant dependency fingerprint;
- slenderness classification alone is not a structural FAIL;
- every mandatory applicable obligation is evaluated or explicitly abstained;
- production and independent implementations agree within predeclared tolerances;
- no unreviewed formula or source record can support final compliance PASS.

## 8. Source and release gate

No ACI equation is approved by this specification. Before a check is implemented, record the exact edition and SI/US version, clause/table/equation, page, applicability, permitted source digest, units, assumptions, production function, independent implementation and regression vectors. Verify errata for the selected edition. Do not store copied copyrighted code text in the repository.

The first release remains an R&D reference checker until all mandatory checks, independent calculations, evidence provenance, source review and engineer approval gates are complete.


## 6A. Geometry-only slenderness metrics (v0.1)

Files:
- `tessera_core/rc_column_slenderness.py`
- `tessera_core/rc_column_slenderness_verifier.py`
- `tests/test_rc_column_slenderness.py`

The initial slenderness step computes the gross-rectangle radii of gyration and axis-specific geometric ratios from explicitly supplied effective lengths:
- about global X: (r_x = h/\\sqrt{12}), using section depth (h);
- about global Y: (r_y = b/\\sqrt{12}), using section width (b);
- each axis reports (l_{e}/r) independently.

The effective length for each axis is an explicit input with separate basis-record references. The module does not derive effective length from the unsupported height, assume a k-factor, or copy the single effective-height field into both axes.

**Strict limitation:** this is a geometric metric only. It does not apply an ACI slenderness threshold, decide whether second-order effects may be neglected, calculate effective stiffness or Euler critical load, apply moment magnification, or issue a structural PASS/FAIL. Its classification is fixed to `NOT_ASSESSED_CODE_LIMIT_SOURCE_REQUIRED`, and second-order requirement is `NOT_ASSESSED`. The effective-length reference IDs establish presence only, not authenticity or engineering correctness. The nominal workflow now requires explicit axis-specific effective-length evidence, stores the production geometric result and independent reference in the CAL admission input, and the CAL-side verifier reconstructs both before accepting the nominal-cloud parity result. The geometric evaluator and independent reference are included in the CAL execution dependency fingerprint. These values are synthetic in the integration tests and do not establish a valid effective-length factor or a design classification.

The next code-dependent step remains blocked until the applicable ACI 318-25 SI provisions and their applicability are reviewed. In particular, no ACI slenderness threshold, sway/nonsway classification, effective stiffness, Euler critical load, moment magnification, or total second-order moment cap has been implemented. The next implementation must establish frame classification, axis-specific restraint/effective-length basis, end-moment conventions, load-combination alignment, and all stated exceptions from reviewed source requirements. The candidate STAB-01 through STAB-04 entries remain unverified and must not drive design decisions.


## 6B. Stability input and applicability contracts (v0.1)

Files:
- `tessera_core/rc_column_stability_contracts.py`
- `tests/test_rc_column_stability_contracts.py`

The stability contract layer records:
- axis-specific effective lengths and their independent basis-record identifiers;
- axis-specific end moments, declared sign-convention category and common load-combination identity;
- frame classification and its source record;
- story/global stability model provenance;
- code edition, SI basis, jurisdiction/amendment statement, source-record digest and errata-review record;
- a reviewed applicability disposition and rationale for each required stability clause.

The current required clause identifiers are §6.2.5.1, §6.2.5.3, §6.6.4.4.4, §6.6.4.5 and §6.6.4.6, represented by stable internal identifiers. These identifiers are traceability keys, not assertions that the clause interpretation or applicability has been approved.

The gate checks design/evidence fingerprint agreement, axis identity, effective-length and basis-record agreement, end-moment agreement with the design snapshot, frame classification, global-model provenance, load-combination alignment, jurisdiction basis, complete clause review coverage, and explicit applicability dispositions. Its outcomes are:
- `READY_FOR_EQUATION_REVIEW`: all required reviews and input bindings are present and no unresolved disposition remains;
- `ABSTAIN`: missing reviews, unresolved applicability, or inconsistent evidence;
- `NOT_APPLICABLE`: every required clause has an explicit reviewed NOT_APPLICABLE disposition.

**Boundary:** READY is not an ACI compliance verdict and does not authorize a design PASS. The contract does not calculate slenderness limits, effective stiffness, Euler critical loads, moment magnifiers, sway stability indices, or second-order moment caps. The reviewer/source record IDs establish traceability assertions only; source authenticity and technical correctness require qualified review. No stability equation is implemented by this change.
