# W-Beam AISC 360-22 F2 Clause Map — 001

**Work item:** W-BEAM-F2-001  
**Status:** CALCULATION AND INDEPENDENT-VERIFIER PROTOTYPES IMPLEMENTED — NOT APPROVED FOR ENGINEERING USE  
**Template:** `w_beam_aisc360_f2`  
**Target code:** ANSI/AISC 360-22, including applicable published errata  
**Target member family:** rolled, doubly symmetric W-shapes; major-axis flexure only  
**Branch:** `feature/w-beam-aisc360-f2-contract-001`  
**Related contract:** `docs/engineering/W_BEAM_AISC360_F2_CONTRACT_001.md`

> This document is an implementation map and paraphrase, not a replacement for ANSI/AISC 360-22. Equation identifiers below point to the governing specification. Verify every equation, definition, limitation, and erratum against the licensed/current AISC publication before implementation or project use. Engineering review is still required.

## 1. Governing source set and source control

| Source | Role | Status |
|---|---|---|
| ANSI/AISC 360-22, Specification for Structural Steel Buildings, Sections B4.1, F1, F2; Table B4.1b | Governing requirements and equations | Primary source identified; controlled copy and errata review required |
| AISC official Current Standards page | Official acquisition/download route | Official landing page identified |
| AISC 360-22 errata, January 23, 2025 and September 23, 2026 | Edition corrections | Both official errata lists inspected. September 2026 corrections are on pages 16.1-lvi, 83, 109, 120, 202, 603 and 630; none changes B4.1, F1, F2 or Table B4.1b. No F2/B4/F1 correction appears in January 2025 list. Controlled specification copy and independent clause review remain required. |
| AISC 16th Edition Steel Construction Manual / Companion design examples | Independent worked-example benchmark source | Examples F.1-2B (inelastic LTB) and F.1-3B (elastic LTB) identified in official V16.0 Companion; transcription and independent calculation comparison pending |
| AISC Shapes Database v16.0 | Section properties | Candidate only; authorization, exact bytes, extraction and record validation pending |

Official source links:

- Current Standards: https://www.aisc.org/aisc/publications/current-standards/
- AISC 360-22 errata index (lists January 2025 and September 2026 issue dates): https://www.aisc.org/aisc/publications/revisions-and-errata/\n- January 23, 2025 AISC 360-22 errata PDF: https://www.aisc.org/media/qonm4cxk/errata_360-22_1st-printing_01232025.pdf
- September 23, 2026 AISC 360-22 errata PDF: https://www.aisc.org/media/kgjb33g5/errata_360-22_09232026.pdf
- AISC 360-22 announcement / standard identity: https://www.aisc.org/news/aisc-releases-new-version-of-specification-for-structural-steel-buildings-ansiaisc-360-22/
- 16th Edition Companion: https://www.aisc.org/globalassets/aisc/university-programs/teaching-aids/first-semester-design-examples---v16.0.pdf
- Official V16.0 Companion Volume 1 errata (issued June 2, 2025): https://www.aisc.org/media/12lltkmv/manual-companion-v160_vol-1-errata.pdf. Reviewed; listed corrections are on pages IIA-149, IIA-150, IIA-288 and IIA-289, with no correction to examples F.1-2B or F.1-3B.

A searchable copy of the 2022 specification was consulted to locate the clauses, but it is hosted outside the AISC domain. It is a navigation aid only, not the controlled source of record. The official AISC publication and its errata govern. The January 23, 2025 errata PDF and the September 23, 2026 errata PDF were both inspected. The September 2026 list corrects items on pages 16.1-lvi, 83, 109, 120, 202, 603 and 630; it contains no correction to B4.1, F1, F2 or Table B4.1b. The January 2025 list likewise contains no B4.1/F1/F2 correction. This closes the specific errata-content review gate for the identified two published lists, but does not replace verification against a controlled copy of ANSI/AISC 360-22 or independent engineering review.

## 2. Applicability decision

### 2.1 F2 domain

AISC 360-22 Section F2 applies to doubly symmetric I-shaped members and channels bent about their major axis when both web and flange elements are compact under Section B4.1 for flexure.

This template deliberately narrows that domain to rolled W-shapes. It does not generalize F2 to every shape covered by the section.

Required applicability predicates:

1. Exact section record resolves to one approved rolled W-shape in the pinned catalog.
2. The section is doubly symmetric about the relevant principal axes and is unmodified (no cover plates, flange caps, cut-outs, or other alterations that change the section family/properties).
3. Bending is about the major x-axis, with the member coordinate convention explicitly mapped to AISC x/y axes.
4. Both flanges are continuously connected to the web as required by B4.1.
5. Flange and web slenderness are both compact under Table B4.1b at the specified material (F_y).
6. Material grade and specified minimum yield stress (F_y) are traceable to project material evidence.
7. The unbraced segment and its brace points are identified; the assumed brace condition is supported by accepted evidence.
8. The beam satisfies the Chapter F simple-bending assumptions, including the applicable support/load-point restraint against twist and support restraint against rotation about the member longitudinal axis.
9. Demand and moment-diagram evidence come from the same immutable analysis revision/run as the input identity.
10. All required section properties, units, axis conventions, and source records are verified.

Any failed, missing, contradictory, or unreviewed predicate returns **ABSTAIN**. Do not route an out-of-domain shape to F2 by convenience.

### 2.2 Out-of-domain routing

| Condition | Required disposition |
|---|---|
| Doubly symmetric W-shape; compact flange and web; major-axis flexure | Eligible for this F2 template, subject to all other gates |
| Compact web but noncompact/slender flange | Outside F2; F3 is the relevant Chapter F route |
| Noncompact web or other I-shape case covered by F4 | Outside this F2 template; specialist route required |
| Slender web | Outside F2; F5 route may apply |
| Minor-axis flexure | Outside F2; review F6 |
| Axial force with flexure / biaxial bending | Outside this template; review Chapter H |
| Torsion, fatigue, shear, connections, local concentrated forces, web crippling, serviceability, fire, vibration, or construction-stage effects | Not checked by this F2 vertical slice; separate checks required |
| Built-up, singly symmetric, altered, or non-W section | ABSTAIN; unsupported shape family |

F2 is a flexural-strength calculation, not a complete beam design or whole-member approval.

## 3. Clause-to-equation implementation map

| ID | Requirement / calculation | AISC reference | Implementation obligation | Independent review |
|---|---|---|---|---|
| F2-SCOPE-01 | F2 applicability: doubly symmetric I-shape/channel, major-axis bending, compact web and flange | F2 opening; B4.1 | Explicit scope gate before calculation | PENDING |
| B4-CLASS-01 | Flexural element classification | B4.1; Table B4.1b | Compute both flange and web width/thickness ratios from verified dimensions | PENDING |
| B4-FLANGE-10 | Rolled I-shape flange compactness | Table B4.1b, Case 10 | Check (b/t=b_f/(2t_f)), λp = 0.38√(E/Fy), λr = 1.0√(E/Fy) | PENDING |
| B4-WEB-15 | Doubly symmetric I-shape web compactness | Table B4.1b, Case 15 | Check (h/t_w), λp = 3.76√(E/Fy), λr = 5.70√(E/Fy) | PENDING |
| F1-FACTOR-01 | LRFD / ASD flexural factors | F1(a) | LRFD ϕb = 0.90; ASD Ωb = 1.67 | PENDING |
| F1-CB-01 | Moment-gradient factor | F1(c), Eq. F1-1 | Derive Cb from the actual unbraced-segment moment diagram when the equation's conditions hold | PENDING |
| F2-YIELD-01 | Plastic moment / yielding | F2.1, Eq. F2-1 | Compute Mp = Fy Zx | PENDING |
| F2-LTB-01 | LTB not governing for short unbraced segment | F2.2(a) | If Lb ≤ Lp, omit LTB reduction; retain yielding cap | PENDING |
| F2-LTB-02 | Inelastic LTB | F2.2(b), Eq. F2-2 | Evaluate interpolation between Mp and 0.7FySx, multiply by Cb, cap at Mp | PENDING |
| F2-LTB-03 | Elastic LTB | F2.2(c), Eq. F2-3 | Compute FcrSx, cap at Mp | PENDING |
| F2-FCR-01 | Elastic critical stress | Eq. F2-4 | Evaluate the complete square-root expression, with c for the section family | PENDING |
| F2-LP-01 | Limiting unbraced length for yielding | Eq. F2-5 | Compute Lp from ry, E and Fy | PENDING |
| F2-LR-01 | Limiting unbraced length for inelastic LTB | Eq. F2-6 | Compute Lr from rts, E, Fy, J, c, Sx and ho | PENDING |
| F2-RTS-01 | Effective radius parameter | Eq. F2-7 | Compute rts from Iy, Cw and Sx | PENDING |
| F2-C-01 | Section coefficient c | Eq. F2-8a | For doubly symmetric I-shapes, c = 1 | PENDING |
| F1-AVAILABLE-01 | Available flexural strength | F1(a) | ϕbMn for LRFD; Mn/Ωb for ASD | PENDING |
| DCR-01 | Demand/capacity ratio | Project software contract; not an AISC equation | Compare the correct method-specific required moment with available strength | PENDING |

## 4. Classification equations and definitions

### 4.1 Flange — Table B4.1b, Case 10

For a rolled I-shaped section, the outstanding flange element width is one-half the full flange width:

[
lambda_f = rac{b_f}{2t_f}
]

Compact flange requirement:

[
lambda_f leq lambda_{pf}
= 0.38sqrt{rac{E}{F_y}}
]

Noncompact/slender boundary:

[
lambda_{rf}=1.0sqrt{rac{E}{F_y}}
]

If λf exceeds λpf, the section is not in this F2 template's compact-flange domain, even if it is still noncompact rather than slender.

### 4.2 Web — Table B4.1b, Case 15

For rolled sections, (h) is the clear distance between flanges less the fillet at each flange:

[
lambda_w = rac{d-2k_{des}}{t_w}
]

Compact web requirement:

[
lambda_w leq lambda_{pw}
= 3.76sqrt{rac{E}{F_y}}
]

Noncompact/slender boundary:

[
lambda_{rw}=5.70sqrt{rac{E}{F_y}}
]

Use the B4.1 definition of (h), not an unqualified overall depth or a guessed clear depth. For tapered rolled flanges, apply the B4.1 thickness convention. All dimensions and derived ratios must be traceable to the approved section record.

## 5. F1 general provisions

### 5.1 Available-strength factors

For Chapter F:

- LRFD: (phi_b=0.90)
- ASD: (Omega_b=1.67)

The software shall preserve nominal strength (M_n), selected factor, and available strength as separate result fields.

### 5.2 Cb calculation — Equation F1-1

For the applicable doubly symmetric member case with both ends of the unbraced segment braced:

[
C_b =
rac{12.5|M_{max}|}
{2.5|M_{max}|+3|M_A|+4|M_B|+3|M_C|}
]

where (M_A), (M_B), and (M_C) are the absolute moments at the quarter, midspan, and three-quarter points of the unbraced segment, and (M_{max}) is the maximum absolute moment in that segment.

Implementation rules:

- Sample/interpolate the signed moment diagram at the exact segment stations, then take absolute values as specified.
- Preserve the source moment diagram, station coordinates, segment endpoints, and analysis result hash.
- The engine/verifier should derive (C_b) from these data. Do not trust an AI-supplied (C_b) scalar as authoritative.
- If the analysis result cannot establish the segment diagram and stations, ABSTAIN.
- Do not silently clamp (C_b) to 1.0 or 1.5. Do not invent a cap absent an applicable governing provision.
- The equation's conditions and the applicable Commentary must be reviewed for the intended loading and boundary conditions.
- F1 separately states (C_b=1.0) for the specified cantilever case; cantilevers are outside the initial template.

## 6. F2 strength equations

### 6.1 Yielding — Equation F2-1

[
M_p=F_yZ_x
]

[
M_{n,mathrm{yield}}=M_p
]

The input (F_y) is the specified minimum yield stress of the material. (Z_x) is the verified plastic section modulus about the major x-axis.

### 6.2 Inelastic lateral-torsional buckling — Equation F2-2

For (L_p < L_b leq L_r):

[
M_{n,mathrm{LTB,inel}} =
C_bleft[
M_p-(M_p-0.7F_yS_x)
left(rac{L_b-L_p}{L_r-L_p}ight)
ight]
leq M_p
]

The interpolation is bounded above by (M_p). The implementation must retain the uncapped intermediate value and the capped result for auditability.

### 6.3 Elastic lateral-torsional buckling — Equations F2-3 and F2-4

For (L_b>L_r):

[
M_{n,mathrm{LTB,el}}=F_{cr}S_xleq M_p
]

[
F_{cr} =
rac{C_bpi^2E}{(L_b/r_{ts})^2}
sqrt{
1+0.078rac{Jc}{S_xh_o}(L_b/r_{ts})^2
}
]

AISC includes a user note that the square-root term may conservatively be taken as 1.0. The initial implementation shall use the full expression; any simplified mode must be an explicit, separately identified conservative option, not a hidden substitution.

### 6.4 Limiting unbraced lengths — Equations F2-5 and F2-6

[
L_p=1.76r_ysqrt{rac{E}{F_y}}
]

[
L_r =
1.95r_{ts}rac{E}{0.7F_y}
sqrt{
rac{Jc}{S_xh_o}
+
sqrt{
left(rac{Jc}{S_xh_o}ight)^2
+6.76left(rac{0.7F_y}{E}ight)^2
}
}
]

### 6.5 Effective radius and coefficient — Equations F2-7 and F2-8a

[
r_{ts}^{,2}=rac{sqrt{I_yC_w}}{S_x}
]

For doubly symmetric I-shapes:

[
c=1
]

The channel expression in F2-8b is not used by this W-shape-only template. It must not be accidentally selected by a generic shape branch.

### 6.6 Governing nominal and available strength

The F2 nominal strength is the lower value from yielding and the applicable LTB limit state:

[
M_n = min(M_{n,mathrm{yield}},M_{n,mathrm{LTB}})
]

For (L_bleq L_p), LTB does not apply and the yielding limit controls within F2.

Then:

[
M_{available} =
egin{cases}
phi_b M_n & 	ext{LRFD}\
M_n/Omega_b & 	ext{ASD}
end{cases}
]

The method-specific required moment must be compared to the corresponding available strength. Do not compare LRFD demand to ASD resistance or vice versa.

## 7. Input and evidence requirements

The current Pydantic contract is a data-shape boundary, not an engineering applicability proof. It now carries material standard/grade evidence and an SI W-section property record. For rolled W-shapes, the B4 web slenderness dimension is derived as h = d - 2k_des; do not substitute the tabulated toe-to-toe dimension T. Before production calculation, ensure the following are explicit and bound into the canonical input/evidence:

| Data | Minimum evidence / rule |
|---|---|
| Member and project identity | Stable project, revision, run, member IDs |
| Code identity | AISC 360-22 plus errata snapshot/revision and policy version |
| Section identity | Exact W designation, approved catalog manifest, source record ID |
| Section properties | (Z_x,S_x,r_y,I_y,J,C_w,h_o,b_f,t_f,t_w,h), units, source/derivation and independent validation |
| Material | Grade, standard/specification, (F_y), (E), source certificate or accepted project material record |
| Unbraced length | Segment endpoints, brace points, compression-flange lateral restraint / twist restraint evidence |
| Moment diagram | Analysis model fingerprint, solver/version, result hash, load combination, station values and interpolation rule |
| Cb | Structured `CbMomentDiagramEvidence`: stable segment ID, unbraced segment endpoints, absolute `Mmax`, `MA`, `MB`, `MC`, derivation method, and source result SHA-256; source hash must equal `analysis_identity.result_sha256`. The deterministic calculation derives Cb; the independent verifier must independently inspect/recompute the diagram. |
| Method and demand | Explicit LRFD (M_u) or ASD (M_a), nonnegative magnitude (zero is valid; `None` means missing) and exact analysis provenance |
| Units | Canonical SI internally; explicit source units and validated conversions |
| Review state | Evidence disposition; PENDING/REJECTED cannot satisfy an admissibility gate |

### Contract corrections and implementation status

1. **Implemented in the contract branch:** `mu_nm` and `ma_nm` accept nonnegative values, including zero; absence remains `None`. The method-specific exclusivity rule is unchanged.
2. **Implemented as a provenance boundary:** the trusted scalar `cb` input has been replaced by `CbMomentDiagramEvidence`, containing the unbraced segment endpoints, absolute `Mmax`, `MA`, `MB`, `MC`, derivation method, and source result hash. The hash must match `analysis_identity.result_sha256`; the contract derives Cb from those ordinates. This validates declared structure and hash binding only: a downstream independent verifier must still inspect the actual analysis diagram and independently recompute the ordinates and Cb.
3. Material designation and numeric `Fy` / `E` are not enough. Bind material standard/grade and accepted source evidence before calculation implementation.
4. Catalog byte identity alone is not catalog validity. Section extraction, units, row identity and engineering suitability remain independent gates.

## 8. Dimensional and numerical controls

Use a single canonical SI representation internally:

- Stress: Pa
- Length: m
- Area: m²
- Second moment / warping / torsional properties with their correct dimensions
- Elastic/plastic section modulus: m³
- Moment: N·m

Dimensional checks:

- (M_p=F_yZ_x) has units N·m.
- (L_p) and (L_r) have units m.
- (r_{ts}^2) has units m².
- (F_{cr}) has units Pa.
- (F_{cr}S_x) has units N·m.
- (J/(S_xh_o)) is dimensionless.

Reject non-finite, non-positive required section/material/length properties, invalid square-root radicands, inconsistent units, and impossible or contradictory section-property records. Never repair invalid inputs by clipping them silently.

Numerical branch handling must be explicit at (L_b=L_p) and (L_b=L_r). Test exact equality and values immediately on both sides. Do not divide by (L_r-L_p) unless the validity and ordering of the two limits have been established.

## 9. Independent verifier contract

The verifier must be a separately implemented calculation and must not import or call the production F2 calculation function.

It independently verifies:

1. W-shape identity and approved catalog manifest/record.
2. Major-axis and doubly symmetric applicability.
3. Flange/web compactness using independently sourced dimensions and (F_y).
4. Material provenance and units.
5. Brace segment and (L_b) definition.
6. Moment-diagram provenance and (C_b) recomputation.
7. (M_p,L_p,L_r,r_{ts},F_{cr}), applicable branch and (M_n).
8. LRFD/ASD factor and available strength.
9. Demand, DCR, and all intermediate reported values.
10. Canonical input/evidence hashes, implementation digests and stale-evidence invalidation.

Output policy:

- **PASS:** all declared scope, evidence, calculation and independent agreement obligations pass.
- **FAIL:** an independently established design requirement is violated.
- **ABSTAIN:** unsupported scope, missing/unreviewed evidence, invalid data, unresolved interpretation, calculation error, or non-reconcilable production/reference disagreement.

A failed applicability or evidence gate is not a design FAIL; it is ABSTAIN.

## 10. Test and benchmark matrix

| Test group | Required cases |
|---|---|
| Scope | W-shape accepted; S/M/C/channel/built-up/altered shape rejected or abstained; minor-axis and combined-force requests abstain |
| Compactness | Compact flange/web; exact λp; just above λp; exact λr; just above λr; tapered flange handling |
| F2-1 | Yielding calculation; property and unit mutations |
| F2-2 | (L_p<L_b<L_r); exact endpoints; Cb sensitivity; cap at (M_p) |
| F2-3/F2-4 | (L_b>L_r); full root term; conservative user-note option only if explicitly enabled |
| F2-5/F2-6 | Positive finite lengths; unit conversions; invalid (L_p/L_r) ordering |
| F2-7/F2-8a | (r_{ts}) and c; independent section-property calculation / source comparison |
| F1-1 | Uniform moment; reverse curvature; one end moment zero; varied moment diagram; segment-station and sign handling |
| LRFD/ASD | Correct factor and demand pairing; mismatched method/demand rejected |
| Demand | Zero, positive, absent, negative, non-finite, stale and tampered demand |
| Evidence | PENDING/REJECTED reviewer state; wrong result hash; changed brace layout; changed analysis run |
| Independent assurance | Golden vectors; mutation of each intermediate; differential/property-based tests; clean environment |
| Lifecycle | Any governing input or dependency change invalidates dependent evidence |

### Segment granularity

One `WBeamF2Input` instance represents **one unbraced segment** of a member, identified by `cb_moment_diagram.segment_id`. The workflow must create one calculation instance for every distinct unbraced segment, bind each instance to its own segment endpoints, moment ordinates and segment-specific demand, then aggregate the member result using the governing (lowest) available flexural strength / highest applicable demand-to-capacity ratio. A single center-segment check must not be presented as verification of the entire beam. The member-level aggregator and its evidence are a separate implementation/release gate.

### 10.1 Selected authoritative benchmark vectors

**Primary — Example F.1-2B, W-shape flexural member in major-axis bending, braced at third points.** Official AISC V16.0 Companion, Vol. 1, printed pages F-10–F-11 (PDF pages 67–68). This is a direct Specification calculation and exercises F1-1, F2-5, F2-6, F2-2 and the LRFD/ASD available-strength factors.

| Input / intermediate | Companion value |
|---|---:|
| Section / material | W18×50; ASTM A992/A992M |
| (F_y) / (E) | 50 ksi / 29,000 ksi |
| Required moment | (M_u=266) kip-ft; (M_a=184) kip-ft |
| Bracing | Ends and third points; center segment governs |
| Center-segment (L_b) | 11.7 ft |
| Center-segment (C_b) | 1.01 from (M_{max}=1.00, M_A=0.972, M_B=1.00, M_C=0.972) (normalized ordinates) |
| End-segment (C_b) | 1.46 from normalized ordinates 0.889, 0.306, 0.556, 0.750 |
| (r_y, S_x, J, r_{ts}, h_o) | 1.65 in.; 88.9 in³; 1.24 in⁴; 1.98 in.; 17.4 in. |
| (c) | 1.0 |
| (L_p, L_r) | 5.83 ft; 16.9 ft |
| Governing branch | (L_p < L_b < L_r), inelastic LTB (F2-2) |
| Nominal strength (M_n) | 338 kip-ft |
| Available strength | LRFD: 304 kip-ft; ASD: 202 kip-ft |

The Companion reports the center span governs because it has the higher required strength and lower (C_b). The normalized moment ordinates are scaled by the segment maximum in the calculation fixture. With unrounded F1-1 ordinates and section properties, the prototype computes C_b ≈ 1.01362, L_p ≈ 5.828 ft, L_r ≈ 16.961 ft, and M_n ≈ 340.20 kip-ft. The Companion prints rounded intermediate values (C_b = 1.01, L_p = 5.83 ft, L_r = 16.9 ft) and reports M_n = 338 kip-ft. The approximately 0.65% difference is retained as a rounding-reconciliation item, not hidden by hardcoding the Companion output. The current test uses a 1% comparison tolerance and is a provisional rounded-example regression, not a precision golden vector.

**Secondary — Example F.1-3B, W-shape flexural member in major-axis bending, braced at midspan.** Official AISC V16.0 Companion, printed pages F-14–F-15 (PDF pages 71–72). This is a direct Specification calculation for the elastic LTB branch.

| Input / intermediate | Companion value |
|---|---:|
| Section / material | W18×50; ASTM A992/A992M |
| (F_y) / (E) | 50 ksi / 29,000 ksi |
| (L_b, C_b) | 17.5 ft; 1.30 |
| (L_p, L_r) | 5.83 ft; 16.9 ft |
| (r_{ts}, S_x, J, h_o, c) | 1.98 in.; 88.9 in³; 1.24 in⁴; 17.4 in.; 1.0 |
| Governing branch | (L_b > L_r), elastic LTB (F2-3/F2-4) |
| (F_{cr}) | 43.2 ksi |
| Nominal strength (M_n) | 320 kip-ft |
| Available strength | LRFD: 288 kip-ft; ASD: 192 kip-ft |

Source: https://www.aisc.org/globalassets/aisc/university-programs/teaching-aids/first-semester-design-examples---v16.0.pdf

The prototype reproduces the F.1-3B rounded values: F_cr ≈ 43.175 ksi (Companion 43.2 ksi), M_n ≈ 319.855 kip-ft (Companion 320 kip-ft). These are provisional rounded-example regression checks. F.1-2B retains the explicit 0.65% rounding discrepancy described above. Do not describe either vector as an exact golden vector until the Companion's intermediate rounding has been fully reconciled. Do not substitute the F.1-2A table-based example for F.1-2B's direct F2 calculation.

## 11. Release gates

The calculation and independent-verifier code now exists as a prototype. The following gates remain before engineering release:

- [ ] Official AISC 360-22 controlled copy acquired and exact revision recorded.
- [x] AISC 360-22 errata lists issued January 2025 and September 23, 2026 reviewed; no B4.1/F1/F2/Table B4.1b correction identified.
- [ ] Clause map reviewed by an independent qualified steel-design reviewer.
- [ ] AISC Shapes Database v16.0 source authorization and byte identity established.
- [ ] Catalog extraction, units, source-row identity and sample records independently validated.
- [x] Contract corrections (zero demand, Cb derivation/provenance, material and section-property traceability) implemented; [ ] full CI and source-record validation pending.
- [x] Matching AISC Companion F2 worked examples selected and transcribed into provisional rounded-example regression tests; [ ] exact F.1-2B rounding reconciliation and approved golden vectors pending.
- [x] Production F2 calculator and separately implemented verifier added; [ ] clean CI run and independent code review pending.
- [x] Normalized moment-diagram extraction and member segment aggregation prototypes added; [ ] native solver exporter, source-to-normalized parity verification, independent aggregation review, and CI completion pending.

Next: complete CI for the new adapter/aggregation tests, implement a solver-specific exporter from native OpenSeesPy output (the current adapter consumes a normalized artifact only), verify W18×50 properties against the actual AISC workbook, and integrate the independent verifier/CAL evidence lifecycle. EoR review/authorization remains separate. CAL PASS is not code-compliance certification or professional approval.

### Prototype implementation status

- Production calculator: `src/tessera_core/w_beam_f2.py`; implements compactness screening, F1-1 Cb, F2-1 through F2-7, the three LTB regimes, LRFD/ASD resistance and segment DCR.
- Focused W-beam CI including normalized moment extraction, member aggregation and mixed-identity rejection: **60 passed** (Python 3.12; run 49101303117).
- Independent verifier: `src/tessera_core/w_beam_f2_verifier.py`; recomputes the equations separately and compares intermediate/result fields. It does not import the production calculator and cannot issue CAL PASS.
- Regression tests: `tests/test_w_beam_f2.py`; includes F.1-2B and F.1-3B rounded-example checks, LRFD/ASD, zero demand, evidence blocking, compactness rejection, branch boundaries, verifier parity and tamper detection.
- Full repository suite: **210 passed, 4 failed, 2 skipped**. The four failures are W-column CAL sidecar admission tests (`tests/test_w_col_aisc360_braced.py`) returning `ADMISSION_VALIDATION_FAILED`; no W-beam test failed. A separate diagnostic ran that exact test file on PR base commit `68e7e7b0c3eda6ba9631dc11e45427581f57c3ba` and reproduced the same four failures (**22 passed, 4 failed**). They therefore predate PR #53. The full suite is still not green.
- Section property fixture: W18×50 candidate values include d=18 in., bf=7.50 in., tf=0.570 in., tw=0.355 in., kdes=0.972 in., Sx=88.9 in³, Zx=101 in³, ry=1.65 in., Iy=40.1 in⁴, Cw=3,040 in⁶, J=1.24 in⁴ and ho=17.4 in. These values are test-fixture inputs only until the downloaded official AISC Shapes Database v16.0 workbook is hash-pinned, extracted and independently checked.
- One calculation input/result still represents one unbraced segment. `src/tessera_core/w_beam_f2_analysis.py` now adds a provenance-bound normalized moment-diagram adapter and a member-level segment aggregator. The aggregator enforces unique segment IDs, contiguous full-span coverage, finite demands/capacities, DCR consistency, shared analysis/catalog/section/material/design-method identity across segments, and deterministic governing-segment selection. Its output carries the shared identity and a canonical SHA-256 over the ordered segment result records. Its output remains pending independent verification.
- The moment adapter parses a versioned `PIECEWISE_LINEAR` normalized result artifact, verifies its own byte hash, binds the declared native solver-result hash plus solver/version/model/load/member identity, interpolates quarter-point ordinates, and finds the maximum absolute moment over every station and segment endpoint. This is an exact envelope only when the underlying moment function is genuinely piecewise linear. Cases with distributed loads or other curved within-element moment functions are outside this adapter's current domain and must ABSTAIN; a piecewise-polynomial representation and extrema solver are required before those cases can be admitted. This is **not yet a native OpenSeesPy result-file parser or exporter**. The solver-specific exporter must prove that the normalized piecewise-linear representation faithfully represents the native result; unsupported interpolation/exports must ABSTAIN. The independent verifier still does not inspect the native solver result, so production workflow integration must ABSTAIN until that exporter and independent source-to-normalized parity check exist.
- The W-shape contract now requires shape family W, rolled manufacture, doubly symmetric geometry, and an unmodified section; it derives the B4 web dimension as h = d − 2k_des and checks ho against d − tf.

## 12. Source references

1. American Institute of Steel Construction, ANSI/AISC 360-22, *Specification for Structural Steel Buildings*, August 1, 2022 (revised September 2023), Sections B4.1, F1, F2, Table B4.1b. Official acquisition: https://www.aisc.org/aisc/publications/current-standards/
2. AISC, Revisions and Errata: https://www.aisc.org/aisc/publications/revisions-and-errata/
3. AISC, *Companion to the 16th Edition Steel Construction Manual — Design Examples*: https://www.aisc.org/globalassets/aisc/university-programs/teaching-aids/first-semester-design-examples---v16.0.pdf
4. AISC, 2022 Specification Interactive Reference List: https://www.aisc.org/aisc/publications/current-standards/aisc-360/2022-specification-interactive-reference-list/

**Review status:** All rows remain PENDING until an identified reviewer records disposition, date, and evidence. This file is a draft engineering specification, not authorization to design or release a member.
