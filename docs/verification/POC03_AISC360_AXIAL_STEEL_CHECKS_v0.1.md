# POC-03 — AISC 360-22 Axial Steel Member Checks v0.1

## Governing reference and revision control

- ANSI/AISC 360-22, *Specification for Structural Steel Buildings*.
- Apply the January 2025 and September 2026 AISC-published errata when checking the official specification.
- The AISC specification incorporates both LRFD and ASD methods.
- Normative source: https://www.aisc.org/aisc/publications/current-standards/aisc-360
- Errata register: https://www.aisc.org/aisc/publications/revisions-and-errata/

The code records the standard designation, but does not reproduce the copyrighted specification. The project must maintain a reviewed clause-to-implementation register before this module is used for engineering decisions.

## Implemented scope

This first increment is restricted to individual axial members in the existing linear 2D pin-jointed truss model:

- Chapter D: gross-section yielding and net-section rupture in tension.
- Chapter E, Section E3: flexural buckling of compression members, using the elastic buckling stress and the inelastic/elastic column curve.
- LRFD and ASD available strengths are calculated separately.
- A lightest-gross-area selector can screen a user-supplied candidate section list for a single axial demand.

The initial compression implementation requires the user to confirm that local elements are non-slender. It does not classify flange/web elements or implement the local-buckling reductions for slender elements. Tension rupture requires an explicit effective net area, which is connection-dependent; the program does not guess shear-lag factors or bolt-hole deductions.

## Formula summary

Tension nominal strengths:

- Gross yielding: Pn = Fy Ag.
- Net-section rupture: Pn = Fu Ae.

Available strengths:

- LRFD: 0.90 Fy Ag for gross yielding; 0.75 Fu Ae for rupture.
- ASD: Fy Ag / 1.67 for gross yielding; Fu Ae / 2.00 for rupture.

Compression (E3), for the supported non-slender-element case:

- Fe = π² E / (KL/r)².
- If Fy/Fe ≤ 2.25: Fcr = 0.658^(Fy/Fe) Fy.
- Otherwise: Fcr = 0.877 Fe.
- Pn = Fcr Ag.
- LRFD available strength = 0.90 Pn.
- ASD available strength = Pn / 1.67.

The member passes this implemented check when the absolute axial demand divided by the governing available strength is no greater than 1.0.

## Inputs and assumptions

- SI units throughout: Pa, N, m, m².
- Positive axial force means tension; negative means compression.
- Compression uses a supplied effective length KL and the minimum radius of gyration.
- A user-provided section list is not an endorsed AISC Shapes Database. Each property needs provenance (catalogue edition, table/record, and units) before use.
- Material Fy and Fu are explicit inputs and must be appropriate to the actual grade, product form, thickness and specification.
- Effective net area Ae must be derived from the actual connection geometry and applicable AISC provisions.
- The initial selector assumes identical material and member length for all candidates and ranks passing candidates by gross area.

## Explicit exclusions

- No AISC Shapes Database import or embedded catalogue in this increment.
- No local element slenderness classification or Q reductions.
- No tension-member connection design, block shear, gusset/bolt/weld checks, or connection limit states.
- No flexure, shear, torsion, combined axial-flexural interaction, or HSS-specific provisions.
- No global/system stability analysis, second-order analysis, notional loads, or direct-analysis method.
- No built-up members, residual stress/imperfection modelling beyond the Chapter E3 column curve, or bracing design.
- No load combinations or load standard selection. The caller supplies factored LRFD or ASD axial demand consistently with the selected method.
- No code-prescribed serviceability limits. Displacement remains a separately declared project criterion.
- No ETABS write integration, physical validation, or engineering approval.

## Verification and acceptance

Unit tests use hand-calculated formula checks for both design methods, test both compression curve branches through targeted data, enforce required connection/local-slenderness inputs, and exercise section selection. CI must pass before this increment is considered software-verified. A separate reviewed benchmark against AISC 360-22 examples and errata is required before any engineering-use claim.

## Status

Prototype implementation only. Passing software tests does not establish that a real member, connection, structure, or project complies with AISC 360 or the applicable building/loading code.
