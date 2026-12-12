# ACI CODE-318-25 — CC-001 Clause-to-Equation Register

**Status:** Draft engineering specification; not approved for design use  
**Code basis:** ACI CODE-318-25, SI edition (licensed source review still required)  
**Project:** CC-001 reinforced-concrete column R&D benchmark  
**Purpose:** Trace every implemented equation and limit to an exact source, applicability condition, independent check, and regression test.

## 1. Status vocabulary

- **USER-SUPPLIED / UNVERIFIED:** Candidate statement transcribed from the project discussion. It has not been checked against the licensed code text.
- **SOURCE-REVIEW REQUIRED:** Exact clause, table, equation, units, exceptions, and commentary applicability must be reviewed.
- **IMPLEMENTED — NOMINAL ONLY:** Existing Tessera code computes an unfactored nominal section response; this is not a code design check.
- **BLOCKED:** Must not be used for a design decision until the source and implementation have been independently reviewed.
- **VERIFIED:** Reserved for an engineer-reviewed source entry plus passing independent implementation and tests. No entry in this register currently has this status.

A clause number is a locator, not evidence that a formula or paraphrase is correct. A source citation must identify the exact ACI edition, SI/US customary version, clause/table/equation, page, and a SHA-256 digest of the licensed source file or permitted excerpt. Do not store copied copyrighted code text in this register.

## 2. Global implementation rules

1. Keep nominal resistance, design resistance, demand, and acceptance as distinct quantities.
2. Preserve compression-positive axial-force convention internally and document every sign conversion at interfaces.
3. SI is the calculation basis: MPa, mm, N, kN, and kN·m. Convert only at explicit boundaries; never mix US customary constants with SI equations.
4. Every equation record must include variables, units, assumptions, applicability, exclusions, source provenance, production function, independent implementation, and tests.
5. Missing or ambiguous inputs produce BLOCKED/ABSTAIN, not a silent default.
6. A numerical parity PASS proves only the registered numerical obligation. It does not establish code compliance, model adequacy, constructability, or professional approval.
7. Do not infer code rules from commentary, previews, search snippets, or secondary summaries when the operative code text is required.
8. Do not implement a clause from this register while its status is USER-SUPPLIED / UNVERIFIED or SOURCE-REVIEW REQUIRED.

## 3. Clause register

| ID | Clause locator | Candidate subject / equation family | Applicability and required inputs | Current status | Production / independent check | Required evidence and tests |
|---|---|---|---|---|---|---|
| MAT-01 | 19.2, 19.3 | Concrete design properties, density and durability | Specified strength, lightweight/normalweight classification, exposure and project durability basis | SOURCE-REVIEW REQUIRED | Not implemented as a code check | Material-source record; unit tests for invalid/missing material data |
| REB-01 | 20.2, 20.5 | Reinforcement properties and durability | Grade, product standard, fy, Es, ductility and coating/exposure data as applicable | SOURCE-REVIEW REQUIRED | Nominal kernel accepts explicit Es and fy | Source trace; steel constitutive boundary tests |
| SEC-01 | 22.2.2.1 | Maximum usable concrete compression strain; user supplied εcu = 0.003 | Verify exact applicability, exceptions and strain assumptions | USER-SUPPLIED / UNVERIFIED | Nominal kernel accepts explicit εcu | Source page and clause review; strain compatibility tests |
| SEC-02 | 22.2.2.4; Table 22.2.2.4.3 | Equivalent rectangular compression block; α1 and β1 | Exact table values/formula, concrete strength range, limits and units | USER-SUPPLIED / UNVERIFIED | Nominal kernel accepts explicit α1, β1; no defaults | Table transcription checked twice; boundary tests across strength range |
| SEC-03 | 20.2.2; 22.2.3 | Reinforcement strain compatibility and stress law | Verify Es, yield limits, sign convention, bar position, tension/compression treatment | USER-SUPPLIED / UNVERIFIED | `aci318_section.py`; independent `aci318_section_verifier.py` | Independent fibre/bar stress calculations; yield-transition tests |
| SEC-04 | 22.2.4 / exact applicable subclause to confirm | Displaced concrete correction for reinforcement within compression block | Confirm whether/how concrete displaced by compression reinforcement is deducted under selected stress-block model | SOURCE-REVIEW REQUIRED | Existing nominal kernel subtracts displaced concrete | Engineer source review; bar-in-block and bar-outside-block tests |
| AX-01 | 10.6.1.1 | Longitudinal reinforcement ratio limits | Confirm member type, exceptions, bundled bars and applicable minimum/maximum | USER-SUPPLIED / UNVERIFIED | Input geometry computes ratio; no code acceptance | Lower/upper boundary tests after source review |
| AX-02 | 10.7.3.1 | Minimum longitudinal bar count by transverse reinforcement type | Tied vs spiral; confirm all applicable section types and exceptions | USER-SUPPLIED / UNVERIFIED | Not implemented as code check | Bar-count boundary and tie/spiral applicability tests |
| AX-03 | 22.4.2.1–22.4.2.2 | Nominal concentric axial strength Po and permitted axial cap | Exact material strengths, steel-area definition, fy cap, tied/spiral classification and all exceptions | USER-SUPPLIED / UNVERIFIED | BLOCKED | Independent closed-form calculation; tied/spiral boundary tests |
| AX-04 | 22.4 | Uniaxial P-M interaction and plastic-centroid moment reference | Section geometry, bar coordinates, material models, neutral-axis sweep, tension/compression endpoints | IMPLEMENTED — NOMINAL ONLY | `aci318_section.py`, `aci318_interaction.py`; separate numerical verifier | Add axial/tension endpoint coverage, monotonicity diagnostics, mesh/grid convergence |
| AX-05 | 22.4.5 | Biaxial axial-flexural strength; 3D strain compatibility or permitted approximation | Confirm method applicability, limits, required load domain and interaction rules | BLOCKED | Existing cloud is only a finite nominal sample | Independent 3D surface tests; no interpolation until error bounds and acceptance policy exist |
| AX-06 | 10.4.5.4 / 6.6.4.5.4 | Minimum moment / minimum eccentricity | Confirm exact formula, dimensions, axes, sign and analysis-method applicability | USER-SUPPLIED / UNVERIFIED | BLOCKED | Unit dimensional test; both principal axes; zero and small first-order moment cases |
| PHI-01 | Table 21.2.2; 21.2.2.1 | Base strength-reduction factor by member type and net tensile strain | Explicit net tensile strain, yield-strain limit, qualifying spiral vs other transverse reinforcement; member applicability and exceptions | CANDIDATE IMPLEMENTED — SOURCE REVIEW REQUIRED | `aci318_table_phi.py`; `test_aci318_table_phi.py` | Compression/transition/tension endpoints, continuity, both reinforcement categories, optional compression-controlled transition value, invalid inputs; licensed-source review required |
| PHI-02 | 21.2.2.3 | 2025 axial-strength-dependent upper limit on φ in transition/low-axial region | Exact inequality, interpolation endpoints, balanced nominal axial strength definition, exceptions and applicability | CANDIDATE IMPLEMENTED — SOURCE REVIEW REQUIRED | `aci318_phi.py`; `test_aci318_phi.py` | Endpoint, midpoint, outside-interval, signed axial-force, scope, and fail-closed input tests; licensed-source review still required |
| PHI-03 | Table 21.2.2 + 21.2.2.3 | Compose strain-based table φ and axial cap at every nominal interaction-cloud point | Yield-strain definition, balanced point derivation, pointwise applicability, section/member scope and all exceptions | CANDIDATE IMPLEMENTED — SOURCE REVIEW REQUIRED | `aci318_design_phi.py`; `test_aci318_design_phi.py` | Full 18-point synthetic cloud; independent scalar reference for every point; tied/spiral categories and nonprestressed scope tests; not a design envelope |
| PHI-04 | Table 21.2.2 + 21.2.2.3; balanced strain state | Candidate derivation of \u03b5ty = fy/Es, 0.1fc'Ag, and direction-specific Pn,bal from the extreme tension-bar strain condition | Explicit fy, Es, \u03b5cu, section geometry, bar coordinates and compression direction; verify code definition, member scope and exceptions | CANDIDATE IMPLEMENTED — SOURCE / ENGINEER REVIEW REQUIRED | `aci318_balanced.py`; independent section reference in `test_aci318_balanced.py` | Multiple compression directions; independently recomputed balanced neutral-axis depth and Pn; verify \u03b5t = \u03b5ty; licensed-source and material-grade review required; candidate only |
| PHI-05 | Table 21.2.2 + 21.2.2.3 | Independent pointwise candidate-φ reconciliation and immutable hash-bound evidence | Independently verify balanced-state geometry and Pn, strain-based φ, axial cap, exact point/direction coverage, source scope and exceptions | CANDIDATE IMPLEMENTED — SOURCE / ENGINEER REVIEW REQUIRED | `aci318_phi_evidence.py`; `test_aci318_design_phi.py`; CAL dependency fingerprint | Every cloud point independently recalculated; balanced inputs checked against independent section reference; tamper-failure test; hashes bind design, parameters, cloud, assumptions, balanced inputs and outputs; separate `rc_column.pointwise_phi.reconcile` CAL operation now admits the complete φ inputs, pins the dedicated verifier identity, independently rebuilds the evidence, and closes its own ledger run; CAL PASS certifies candidate numerical parity only |
| STAB-01 | 6.2.5.1 | Slenderness limits for neglecting second-order effects | Correct sway classification, k, unsupported length, r, end-moment ratio and curvature convention | USER-SUPPLIED / UNVERIFIED | BLOCKED | Regression tests for sway/nonsway and single/double curvature |
| STAB-02 | 6.6.4.4.4 | Effective flexural stiffness (EI)eff and Euler critical load | Exact permitted stiffness method, sustained-load ratio, reinforcement, cracking and material inputs | USER-SUPPLIED / UNVERIFIED | BLOCKED | Independent dimensional check; parameter and limit tests |
| STAB-03 | 6.6.4.5–6.6.4.6 | Nonsway and sway moment magnification | End moments, Cm, Pc, δs, stability index Q, direct-analysis eligibility and bounds | USER-SUPPLIED / UNVERIFIED | BLOCKED | Separate nonsway/sway reference cases; stability and magnification boundary tests |
| STAB-04 | 6.2.6; 10.16.4 | Total second-order moment limits and member P-δ | Confirm exact cap, scope, exceptions and interaction with direct second-order analysis | USER-SUPPLIED / UNVERIFIED | BLOCKED | Independent moment amplification audit and boundary tests |
| SHR-01 | 22.5.1.2; 22.5.3.1 | One-way shear strength and crushing cap | Verify coefficient in SI, λ, concrete strength cap, member category and exceptions | USER-SUPPLIED / UNVERIFIED | BLOCKED | Unit-consistent SI/US cross-check using source-approved conversions |
| SHR-02 | 22.5.2.1 | Effective shear geometry, including rectangular and circular d | Confirm orientation, effective-depth definition, reinforcement layout and applicability | USER-SUPPLIED / UNVERIFIED | BLOCKED | Geometry tests for both principal axes and circular sections |
| SHR-03 | Table 22.5.5.1; 22.5.5.1.1–.2 | Concrete shear contribution Vc, upper/lower bounds and axial-load term | Exact equations, Av threshold, axial compression/tension, λ, size effect and exceptions | USER-SUPPLIED / UNVERIFIED | BLOCKED | Independent calculation cases below/at/above each bound |
| SHR-04 | 22.5.6.1; 22.5.8.5; 10.6.2.2 | Net-tension shear, Vs and minimum transverse shear reinforcement | Exact bar area, spacing, fy limits, strength factor and seismic/nonseismic scope | USER-SUPPLIED / UNVERIFIED | BLOCKED | Independent Vs and Av,min calculations; minimum/detailing boundary tests |
| SHR-05 | 22.5.1.10–.11 | Orthogonal shear interaction | Confirm conditions under which interaction may be neglected and exact combined criterion | USER-SUPPLIED / UNVERIFIED | BLOCKED | Tests on each branch and interaction boundary |
| DET-01 | 25.7.2 | Ties: bar size, spacing, lateral support, tie/crosstie geometry | Verify exact bar-size mapping, unsupported-bar distance, angle and all exceptions | USER-SUPPLIED / UNVERIFIED | BLOCKED | Geometry-based detailing validator and adversarial layouts |
| DET-02 | 25.7.3 | Spiral reinforcement ratio and clear spacing | Spiral classification, core dimensions, transverse steel strength limits and construction tolerances | USER-SUPPLIED / UNVERIFIED | BLOCKED | Independent volumetric-ratio calculation and spacing boundary tests |
| SEIS-01 | 18.7 and related Chapter 18 clauses | Special moment-frame column requirements | Only if the selected seismic-force-resisting system and jurisdiction invoke them | NOT APPLICABLE UNTIL CLASSIFIED | BLOCKED | Record seismic system and applicability decision before implementation |

## 4. Critical correction to the supplied slenderness summary

The frame labels in the supplied notes were reversed. The candidate limits should be reviewed in the official text with this classification:

- **Frames not braced against sidesway:** candidate limit (k\ell_u/r \leq 22).
- **Frames braced against sidesway:** candidate limit (k\ell_u/r \leq 34 + 12(M_1/M_2)), also subject to the stated upper bound of 40 and the applicable moment-ratio conditions.

This correction is a project review note, not a substitute for source verification. Add regression tests that fail if the two classifications are swapped.

## 5. Specific review flags before coding

1. The supplied notes omit several equations entirely. No missing expression is to be reconstructed from memory.
2. Verify every SI coefficient independently from the SI edition; do not assume a rounded conversion is code-authoritative.
3. Verify whether the stated minimum-moment expression, its dimensions and clause locator are correct for the selected analysis method.
4. Verify the 2025 φ axial-strength limitation against the exact code wording, including the definition of balanced condition and the lower axial-strength threshold.
5. Verify shear lower-bound and effective-depth updates against the operative 2025 clauses and exceptions.
6. Verify whether the cited shear, reinforcement and tie provisions apply to ordinary tied columns, seismic columns, or both.
7. The current CC-001 input has no confirmed jurisdiction, code adoption, seismic system, end-moment pair, restraint evidence, bar product certification, or approved cover basis. A complete design disposition is therefore blocked.

## 6. Source-review record template

Create one record per clause/table/equation after review:

| Field | Required value |
|---|---|
| Register ID | Stable ID from this register |
| Code publication | ACI CODE-318-25, exact SI edition |
| Clause/table/equation | Exact locator, including subclause |
| Page | Printed page and PDF page if different |
| Source artifact | Licensed file identifier; do not commit the protected file |
| Source SHA-256 | Lowercase 64-character digest |
| Equation transcription | Engineer-authored concise mathematical transcription |
| Symbols and units | Complete list, SI units and sign convention |
| Applicability | Member/system/material/analysis conditions |
| Exceptions | Every relevant exception and cross-reference |
| Reviewer | Named qualified engineer |
| Review date | ISO 8601 date |
| Production function | Exact module/function and version |
| Independent function | Separate implementation and version |
| Tests | Positive, negative, boundary, dimensional and adversarial cases |
| Status | Reviewed / implemented / independently verified / blocked |

## 7. CC-001 implementation order

1. Repair and stabilize the existing CAL nominal-cloud workflow.
2. Complete source review for SEC-01 through SEC-04 and AX-04; these build on the existing section kernel.
3. Review PHI-01 through PHI-03 against the licensed SI text; verify yield-strain and balanced-strength derivations before any design-strength interaction surface. The current pointwise φ output is candidate-only and is not an interaction envelope.
4. Implement STAB checks only after the missing end moments and frame/restraint inputs are supplied.
5. Implement SHR and DET checks after transverse reinforcement geometry and exact source review.
6. Add an independent end-to-end design verifier and a human-readable calculation report.
7. Keep design release blocked until all applicable clauses, project inputs and engineer approval are complete.

**Current disposition:** NOMINAL SECTION RESPONSE ONLY. ACI CODE COMPLIANCE NOT ASSESSED. DESIGN RELEASE BLOCKED. ENGINEER APPROVAL REQUIRED.
