# W-Beam AISC 360-22 F2 Template Contract

**Work item:** W-BEAM-F2-001  
**Status:** CONTRACT BASELINE — CALCULATION, VERIFIER, NORMALIZED-DIAGRAM AND AGGREGATION PROTOTYPES PRESENT; NOT APPROVED FOR ENGINEERING USE  
**Branch:** `feature/w-beam-aisc360-f2-contract-001`  
**Base:** Tessera W-column/CAL hardening PR #52 head  
**Initial scope:** One rolled W-shape beam in major-axis flexure, LRFD or ASD, within the explicitly validated AISC 360-22 Chapter F2 applicability domain.

## 1. Purpose and boundary

Implement a narrow, deterministic W-section beam flexural design template and connect it to the existing Tessera engineering-template and CAL assurance interfaces.

The AI agent may prepare inputs and select a registered template. It must not supply trusted scope flags, section properties, code equations, verifier results, or final verdicts.

The production calculation and independent verifier must be separate implementations. CAL verifies the declared evidence and execution identity; it does not establish that the AISC interpretation is correct. A licensed/qualified engineer must review the clause mapping, assumptions, source data, and project applicability.

This template is not a complete beam design system. It does not initially cover:
- biaxial bending or combined axial-flexural interaction;
- shear, torsion, concentrated-force limit states, web crippling, or stiffener design;
- lateral bracing design or verification of the restraint system;
- moment-gradient determination from an unverified load model;
- second-order frame analysis, system stability, or load-combination generation;
- connections, fire, fatigue, vibration, serviceability, or construction-stage checks;
- non-W shapes, singly symmetric shapes, built-up members, or noncompact/slender sections outside the declared F2 domain.

Unsupported or unverified conditions must return ABSTAIN, not be approximated silently.

## 2. Code and reference-data identity

- Design specification target: ANSI/AISC 360-22.
- Initial design family: rolled W-shapes, doubly symmetric, major-axis flexure.
- Initial method: explicit LRFD or ASD input; never infer the method.
- Section-property source candidate: official AISC Shapes Database v16.0 workbook.
- Official source landing page: https://www.aisc.org/aisc/publications/steel-construction-manual/shapes-database-v160/

The AISC landing page describes v16.0 as an Excel database consistent with the 16th Edition Steel Construction Manual and containing US customary and metric values. The page currently lists member pricing at $0 and non-member pricing at $100, with an Add to Cart flow; it does not expose a direct anonymous workbook URL in the page content inspected. Obtain the workbook through an authorized official account/cart route or other permission explicitly granted by AISC. Do not use an unofficial mirror as the production source, commit the workbook, or redistribute it unless its access and licence terms explicitly permit that use.

The previously reported SHA-256
`82d0ceb96a0d938ae1a6bd9637cb10a1e269225b5d668dce5b0bdc8d86013496`
is an **unverified candidate only**. It must not be pinned, trusted, or used to certify extracted data until the exact downloaded bytes are independently hashed and matched.

The catalog ingestion record must include:
- source title, publisher, edition/version, retrieval date and authorized source URL;
- exact workbook SHA-256 and file size;
- worksheet names and extraction-tool/version identity;
- source row or record identity for each section;
- original units and explicit unit mapping;
- field mapping, null policy and conversion policy;
- independently checked sample records and extraction test results.

Preserve source values and units. Do not silently convert between US customary and SI values or mix values from different unit systems.

## 3. Applicability gate

Before calculating strength, validate all of the following:

1. Section designation resolves to exactly one record in the pinned, verified catalog.
2. Section family is W and the section is in the supported rolled-shape set.
3. Bending axis is explicitly the major x-axis.
4. The member is doubly symmetric and satisfies the declared F2 geometric assumptions.
5. Flange and web slenderness classifications meet the F2 compact-section applicability requirements using the applicable AISC 360-22 provisions and material yield stress.
6. The material grade and (F_y) are explicit and traceable.
7. (E), (G), (J), (C_w), (S_x), (Z_x), (r_y), (r_{ts}), and (h_o) are available from verified source values or transparently derived by a reviewed method.
8. Unbraced length (L_b), end restraint assumptions, and moment-gradient factor (C_b) are explicit and justified.
9. The analysis supplying moments and load combinations is identified by immutable revision/run identity.
10. All required units, signs, coordinate conventions and finite-value constraints pass validation.

Any missing, conflicting, out-of-domain, or unverified condition returns a structured ABSTAIN reason before a PASS/FAIL design verdict is possible.

## 4. Input contract

The versioned input object must contain at least:

| Field | Contract |
|---|---|
| template_id | Fixed identifier: `w_beam_aisc360_f2` |
| template_version | Immutable semantic version |
| code_edition | Exact value `AISC 360-22` |
| project_id / revision_id / run_id | Immutable project execution identity |
| member_id | Non-empty stable member identifier |
| section_id | Exact catalog designation |
| catalog_manifest_hash | SHA-256 of verified catalog manifest |
| material_id | Traceable material designation |
| fy | Positive finite stress with explicit unit |
| E | Positive finite elastic modulus with explicit unit |
| design_method | Exactly `LRFD` or `ASD` |
| bending_axis | Explicitly `major_x` |
| Lb | Positive finite unbraced length with explicit unit |
| Cb | Positive finite moment-gradient factor with documented derivation |
| Mu | Required factored moment for LRFD, with explicit unit and sign convention |
| Ma | Required service-level moment for ASD, with explicit unit and sign convention |
| moment_diagram_evidence | Source and hash of analysis result used to derive the governing moment and Cb |
| restraint_evidence | Traceable support/bracing assumptions and reviewer disposition |
| analysis_identity | Solver, version, model fingerprint, load-case/combination identity and result hash |

Only the demand field appropriate to the selected method may be used. A missing or ambiguous demand is an input error/ABSTAIN, not zero.

## 5. Calculation contract

The implementation shall follow the verified AISC 360-22 Chapter F2 clause mapping for the declared compact W-shape major-axis domain.

At minimum, the calculation contract must explicitly represent:
- nominal yielding/plastic-moment resistance and the applicable cap;
- limiting unbraced lengths (L_p) and (L_r);
- the applicable lateral-torsional buckling resistance regimes;
- the (C_b) treatment and its permitted bounds;
- LRFD resistance factor or ASD safety factor;
- governing limit state, nominal resistance, available resistance and demand/capacity ratio.

Do not implement equations from memory alone. Before coding, prepare a clause-to-equation table with equation identifiers, variable definitions, units, applicability conditions, authoritative source page/equation references, and independent reviewer disposition. Any unresolved clause interpretation blocks implementation.

The design result must expose intermediate values and the governing branch. It must not return only a scalar capacity or Boolean pass.

## 5A. Current prototype boundary

The branch now contains:
- a deterministic one-unbraced-segment F2 calculation prototype;
- a separately implemented arithmetic verifier;
- a parser for a hash-checked, versioned normalized piecewise-linear moment-diagram artifact; and
- a member-level segment aggregator that checks complete span coverage and common analysis/catalog/section/material/design-method identity.

The normalized-diagram parser is not a native OpenSeesPy result-file parser or exporter. A solver-specific exporter and independent source-to-normalized parity check are still required. Its current `PIECEWISE_LINEAR` envelope is exact only for genuinely piecewise-linear moment functions; curved within-element diagrams, including typical distributed-load cases, must ABSTAIN until a piecewise-polynomial representation and extrema solver are implemented. The arithmetic verifier does not independently inspect native solver output. The aggregator does not prove the physical adequacy of the bracing system or issue a CAL verdict. All these prototypes remain fail-closed and pending independent engineering/software review.

## 6. Independent verification contract

The verifier must:
- be separately implemented from the production calculation;
- independently validate input schema, units, applicability and catalog identity;
- independently recompute section classification, (L_p), (L_r), nominal resistance, available resistance and DCR;
- verify the governing branch and all reported intermediate values;
- verify demand provenance and exact analysis/run identity;
- reject missing, extra, non-finite, contradictory or tampered fields;
- compare production and reference outputs using declared tolerances with units and numerical rationale;
- return PASS only when the independent result and all required checks agree;
- return FAIL for a verified design requirement violation;
- return ABSTAIN for missing evidence, unsupported scope, unresolved intervals, calculation errors or disagreement that cannot establish a verified violation.

The verifier must not import or call the production W-beam calculation function.

## 7. GHRS–SCALE and CAL evidence

GHRS–SCALE gates must check scope, applicability, data enclosure/validity, demand/resistance comparison and evidence completeness. No whole-domain or interval claim may be made unless the relevant enclosure is actually established.

CAL evidence must bind at least:
- template ID/version and code edition;
- catalog manifest and source-workbook hashes;
- canonical input hash;
- production implementation digest;
- independent verifier identity/digest;
- analysis/model/run identity and result hash;
- calculation output hash;
- gate policy/version and verdict;
- verification receipt and ledger closure reference.

Changing the member, section, material, unbraced length, load result, code edition, catalog, implementation or verifier must invalidate the dependent evidence unless an explicit re-certification rule proves reuse is valid.

Software verification status is not professional approval. The terminal artifact state must remain `VERIFIED_PENDING_EOR` (or a stricter non-release state) until a separate, revision-bound EoR authorization workflow exists and has been independently verified. Never infer professional approval from CAL PASS or pilot-template approval.

## 8. Required tests and benchmark set

### Contract and catalog
- valid W-shape lookup and exact source-row traceability;
- unknown, duplicate, wrong-family and malformed section identifiers;
- missing source fields and unit mismatch;
- workbook hash mismatch and modified workbook;
- independent spot-checks against the official source.

### Applicability
- compact flange and web boundary cases;
- just-inside and just-outside applicability limits;
- missing or invalid (F_y), (E), (L_b), (C_b), or restraint evidence;
- unsupported shape family and bending axis;
- non-finite values and invalid units.

### Calculation
- all F2 resistance regimes, including (L_b \leq L_p), (L_p < L_b \leq L_r), and (L_b > L_r);
- LRFD and ASD;
- (C_b) boundary and validation cases;
- yielding-governed and LTB-governed examples;
- unit-consistency and dimensional checks;
- authoritative AISC v16.0 Manual Companion examples where the applicability and inputs match the implemented scope.

### Independent assurance and lifecycle
- production/reference agreement on golden vectors;
- deliberate mutation of each important intermediate output;
- altered catalog, code edition, input, analysis identity and verifier digest;
- FAIL, ABSTAIN and PASS cases;
- evidence invalidation after every governing input change;
- no promotion to professional certification without EoR authorization.

## 9. Implementation sequence and exit gates

1. **Source acquisition:** obtain the official workbook under permitted terms; independently verify bytes and SHA-256.
2. **Catalog contract:** document worksheet/column mappings, units, row identity and extraction tests.
3. **Clause map:** produce and review the F2 equation/applicability table before implementing design equations.
4. **Input schema:** implement strict typed inputs and fail-closed applicability gates.
5. **Production calculation:** implement only the reviewed compact W-shape F2 domain.
6. **Independent verifier:** implement a separate calculation and golden vectors.
7. **GHRS–SCALE/CAL:** bind gates, exact identity and immutable evidence.
8. **Deliverables:** generate calculation sheets, BoQ quantities and drawing annotations only from the verified result.
9. **End-to-end validation:** execute positive, negative, boundary, tamper and stale-evidence scenarios on a clean environment.
10. **Engineering review:** obtain independent clause-to-code review and EoR authorization before any project release.

## 10. Release rule

Until all applicable exit gates are complete, the template is `DRAFT_UNVERIFIED`. Passing software tests alone does not authorize the template for engineering design. A CAL PASS means only that the configured evidence obligations passed; it is not a code-compliance opinion, solver validation, physical model validation, or professional sign-off.


## Exact continuous-profile F1-1 handoff (bounded prototype)

A new `continuous_moment_f1_adapter` accepts the retained interval-polynomial
result from the bounded 2D Euler-Bernoulli recovery prototype. It does not
route that profile through the existing piecewise-linear station adapter.
Instead, it checks solver/version, model fingerprint, analysis-result digest,
member, load-combination, moment component, units and local-axis identity;
checks segment bounds and interval coverage; and independently recomputes the
quarter, midpoint, three-quarter ordinates and the continuous absolute maximum
from the interval polynomials.

The adapter returns the existing `CbMomentDiagramEvidence` together with a
canonical profile hash and `SourceEvidence` whose reviewer disposition is
`PENDING`. The latter must be supplied as the W-beam input's
`moment_diagram_evidence`; it must not be silently promoted to ACCEPTED.
The adapter also invokes the separate
`verify_continuous_cb_profile` implementation in
`w_beam_f2_verifier.py`. A mismatch, incomplete interval coverage, unsupported
units, or identity mismatch raises a fail-closed error.

Supported force/moment unit declarations are `N,m` and `kN,m`; the adapter
converts kN*m ordinates to N*m before creating the F2 contract. Segment
coordinates remain metres. The handoff is numerical evidence only: its hashes
establish content identity, not source authenticity. It does not prove that
the upstream loads and end actions were extracted from the same native solver
run, and it does not issue a CAL verdict or engineering approval.

The bridge is intentionally duck-typed and does not import the separate
prototype branch. The matching recovery-provenance fields are being added in
the companion continuous-envelope PR. Until both changes are integrated and
reviewed together, this is a tested contract boundary rather than a released
end-to-end workflow.
