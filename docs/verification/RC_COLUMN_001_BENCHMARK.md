# RC-COLUMN-001 — Benchmark definition

**Status:** Benchmark brief recorded; not yet a complete design input contract  
**Repository milestone:** Tessera CC-001  
**Design basis:** ACI CODE-318-25 (SI edition); project jurisdiction, legal adoption and amendments remain to be confirmed

**Units:** SI (MPa, mm, kN, kN·m)

## 1. Purpose

Create the first end-to-end reinforced-concrete column workflow in Tessera. The workflow must separate deterministic design calculations, an independently implemented verification path, CAL evidence integrity, and professional engineering approval.

This benchmark is a software-development fixture. It is not an issued design or a statement that the column is adequate.

## 2. Baseline data supplied

| Parameter | Value | Unit / interpretation |
|---|---:|---|
| Section width | 400 | mm |
| Section depth | 400 | mm |
| Unsupported height | 3,300 | mm |
| Frame classification | Braced | Assumption to substantiate |
| End restraint | Fixed / fixed | Idealisation to substantiate |
| Concrete specified compressive strength f'c | 30 | MPa; synthetic placeholder only, not converted from cube strength |
| Reinforcement specified yield strength fy | 460 | MPa; grade/product certification not supplied |
| Longitudinal reinforcement | 8 × 20 | mm diameter bars |
| Nominal cover | 40 | mm; intended to outer face of links, confirm |
| Links | 8 mm at 200 | mm spacing |
| Factored axial action | 1,200 | kN compression |
| Factored moment about x | 90 | kN·m |
| Ultimate moment about y | 45 | kN·m |
| Factored shear in x | 45 | kN |
| Ultimate shear in y | 25 | kN |

The five ULS actions are intended to act simultaneously in one declared load combination. The combination identifier, action sign convention, and whether these are already factored design actions must be recorded in the frozen input.

## 3. Proposed assumptions — not yet accepted as verified facts

The initial brief proposes:

- Effective height: 0.75 × 3,300 = 2,475 mm.
- Braced member with both ends held in position and restrained against rotation.
- Eight longitudinal bars arranged symmetrically: four corner bars and one bar at the midpoint of each face.
- Nominal cover measured to the outside of the link cage.

These assumptions must be explicit fields in the input contract and must be checked against the selected code provisions and actual structural restraint conditions. The effective-height factor must not be silently hard-coded.

## 4. Missing information to resolve before claiming a complete design check

1. Exact code edition, amendments, National Annex or jurisdictional requirements, and project design-basis identifier.
2. End moments at both ends about both axes, or an explicitly justified moment-gradient representation, for slenderness and moment amplification checks.
3. Confirmation of effective-height conditions and whether the stated 0.75 factor is applicable.
4. Exact bar coordinates, orientation of the x/y axes, and link/crosstie arrangement restraining all longitudinal bars.
5. Whether 40 mm cover is nominal cover to links, and the applicable durability, fire and execution requirements.
6. Whether the supplied N, Mx, My, Vx and Vy are already factored ULS design actions and their load-combination identity.
7. Any additional eccentricity, imperfections, minimum moment or construction-tolerance rules required by the selected design method.
8. Whether shear actions are design values at the column critical section and whether biaxial shear interaction is required by the adopted method.
9. Concrete density / aggregate assumptions or other material inputs if required by the selected provisions.
10. Any project-specific restrictions on reinforcement ratio, spacing, confinement, lap zones or seismic detailing.

A missing value must be marked as required, explicitly assumed with provenance, or shown as not applicable with justification. It must not be silently defaulted.

## 5. Required computational scope

The design engine and independent verifier must have separately implemented calculation paths for the declared checks. The independent verifier must not import or call the production calculation functions.

The initial check inventory is:

- Input and unit validation.
- Section and reinforcement geometry validation.
- Longitudinal reinforcement area and ratio.
- Column stability, slenderness and second-order effects in both principal directions.
- Minimum eccentricity or imperfection requirements only where required by the applicable ACI provision and analysis method; do not import BS rules.
- Axial force and uniaxial / biaxial moment resistance under ACI CODE-318-25.
- Shear resistance and link adequacy in both directions, including any required interaction treatment.
- Reinforcement detailing and spacing constraints.
- Overall disposition with governing checks and traceable calculation values.

The exact equations, limits, strength-reduction factors and detailing rules must be documented against ACI CODE-318-25 SI and applicable adopted building-code provisions before implementation is treated as design-code complete.

## 5.1 ACI CODE-318-25 chapter map

The official ACI CODE-318-25 table of contents identifies these primary locations for this column workflow:

- 5.3 — load factors and combinations.
- 6.3 — modeling assumptions; 6.6 — linear elastic first-order analysis; 6.7 — linear elastic second-order analysis.
- 10.1–10.7 — columns: scope, general requirements, design limits, required strength, design strength, reinforcement limits and detailing.
- 18.7 — columns of special moment frames, only if that seismic system is selected; other Chapter 18 provisions may apply depending on the system.
- 19.2 and 19.3 — concrete design properties and durability.
- 20.2 and 20.5 — nonprestressed reinforcement properties and reinforcement durability.
- 21.2 — strength-reduction factors.
- 22.2 — design assumptions for moment and axial strength; 22.4 — axial or combined flexural and axial strength; 22.5 — one-way shear strength.
- 25.2 — minimum reinforcement spacing; 25.3 — hooks/crossties; 25.7 — transverse reinforcement.

These are chapter-level navigation references from ACI's published table of contents, not a substitute for reviewing the operative SI code clauses, tables, equations, exceptions and commentary. The implementation traceability register must record exact subclause identifiers and the source edition/page reviewed by the engineer.

## 5.2 First ACI-oriented section module — implementation boundary

A new parameterized section module calculates nominal Pn, Mnx and Mny for one specified neutral-axis depth and compression direction. It:
- clips the rectangular section to the specified equivalent compression-block region;
- integrates the uniform concrete block using its polygon area and centroid;
- calculates bar strains from plane-section compatibility;
- applies an elastic-perfectly-plastic steel law capped at the supplied fy;
- subtracts displaced concrete for bars located inside the block; and
- reports steel strain extrema for later strength-reduction classification.

The module requires explicit alpha1, beta1, epsilon_cu and steel modulus inputs, with source and review status. It contains no default ACI numerical parameters. Current tests use synthetic, unreviewed parameters solely to test geometry, resultant assembly and parity with the independent verifier.

This is an initial nominal section-response kernel, not an ACI 318-25 design check. Before it can be used for code design, a qualified engineer must verify the exact ACI CODE-318-25 SI assumptions and applicability against the licensed text, including all material/strain conditions and relevant limits. No strength-reduction factor, maximum axial strength limit, design interaction envelope, slenderness, second-order effects, shear, tie detailing or seismic checks are included.
## 5.3 Nominal interaction point-cloud sampler — implementation boundary

A deterministic sampler now evaluates the Cartesian product of caller-supplied neutral-axis depths and compression orientations using the nominal section kernel. The grid is explicit, finite, bounded in size, and preserves input order. A separately coded verifier samples the same coordinates and compares axial force, both moment components, concrete/steel force contributions, compression-block geometry and strain extrema.

The result is labelled `NOMINAL_POINT_CLOUD_NOT_DESIGN_ENVELOPE`. It is not interpolated, factored, capped, or checked against design actions. It must not be used to infer a design-strength surface, interpolate uncomputed states, declare a PASS, or size reinforcement. Strength reduction, axial limits, code-specific strain classifications, interpolation/error control and biaxial demand-capacity acceptance remain blocked on licensed ACI CODE-318-25 SI clause review.

## 6. Independent verification strategy

Use an independently coded reinforced-concrete section analysis (strain compatibility / equilibrium) as a numerical cross-check of section axial-force and biaxial-moment response, with independently constructed geometry and reinforcement coordinates.

This independent section analysis is not, by itself, an independent implementation of every prescriptive ACI 318 provision. Slenderness, minimum eccentricity, shear and detailing checks need separate independently reviewable checks and test vectors.

Predeclare tolerances and equilibrium residual limits before evaluating the benchmark. Include asymmetric and boundary test cases, not only the supplied symmetric square section.

## 7. CAL evidence requirements

Evidence must bind at minimum:

- canonical input snapshot and units;
- code basis and assumptions;
- production implementation version;
- independent verifier identity and version;
- policy and tolerance versions;
- calculation output and verifier output digests;
- run, project and revision identifiers;
- test / execution status;
- engineer review and approval status.

A changed load, geometry, material, reinforcement layout, code basis or governing assumption must invalidate affected evidence.

CAL PASS means only that the registered computational verification obligations passed. It does not by itself establish code compliance, physical model adequacy or professional approval.

## 8. Acceptance gates

- [ ] Complete input contract; no silent defaults.
- [ ] Code basis and equation/limit references reviewed.
- [ ] Deterministic design engine implemented.
- [ ] Independent section-response verifier implemented separately.
- [ ] Separate checks for slenderness, shear and detailing.
- [ ] Positive, negative, boundary and corrupted-output tests.
- [ ] Evidence hash and revision invalidation tests.
- [ ] CI passes on supported Python versions.
- [ ] Reproducible report generated with assumptions, governing checks and explicit approval state.
- [ ] Qualified engineer reviews the calculation method and benchmark result before any design-compliance claim.

## 9. Explicit non-goals

No new agent framework, UI redesign, IFC integration, optimization feature or broad architecture refactor is part of CC-001. The immediate deliverable is a headless, testable engineering workflow and its evidence package.
