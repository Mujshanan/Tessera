# OpenSeesPy Native Element-Force Capture 001

**Status:** Prototype; not promoted to a runtime adapter.  
**Branch:** feature/opensees-native-force-capture-001

## Purpose

Capture raw OpenSeesPy element responses into deterministic, hash-bound
artifacts while keeping response interpretation formulation-specific and
fail-closed.

## Current capture contract

The native end-force capture module queries
`eleResponse(element_tag, "localForce")` and preserves the returned vector
without assigning universal ordering or sign semantics.

Each element declaration requires:
- native element tag;
- exact element formulation identifier;
- expected response-vector length;
- versioned response-layout identifier;
- local-axis convention identifier.

The artifact binds:
- OpenSeesPy version;
- externally supplied analysis-result SHA-256;
- model-fingerprint SHA-256;
- load-case identity;
- declared units;
- raw response vectors;
- canonical artifact SHA-256.

Rows are sorted by element tag before hashing, so declaration order does not
change the artifact digest.

## Verified bounded response cases

### 2D elasticBeamColumn tip-load cantilever

The live fixture uses a 2 m cantilever with a 1 kN transverse tip load and a
global-X-aligned local axis. It checks the declared six-entry layout
`[N_i, V_i, M_i, N_j, V_j, M_j]` by comparing:
- captured end-action magnitudes against analytical shear and fixed-end moment;
- independently queried fixed-support reactions against 1 kN and 2 kN·m;
- captured i-end shear and moment magnitudes against the support reactions;
- captured j-end shear magnitude against the applied tip load.

This is a source-to-export consistency regression for this single aligned-axis
linear-elastic fixture. It does not establish general local-to-global
transformation, sign conventions for other orientations, or other element
formulations.

### 2D rotated elasticBeamColumn tip-load cantilever

A second live fixture rotates a 2 m cantilever by 30 degrees in the global
plane and applies a 1 kN tip load in the geometry-derived local-y direction.
It checks the declared 2D end-force layout by comparing local shear and
moment magnitudes against the analytical values, then independently queries
the global support reaction and projects its force vector onto the member's
geometry-derived local axes.

This establishes local/global parity for one explicitly declared 30-degree
orientation and one linear-elastic element/load case. It does not establish a
general transformation registry, arbitrary-angle coverage, or other
formulations.

### 2D elasticBeamColumn reversed-connectivity tip-load cantilever

A third live fixture defines the free end as element node i and the fixed end
as node j, reversing the element connectivity relative to global X. The
registry-backed adapter preserves the declared i/j slot labels and raw signed
values. The test checks the free-i and fixed-j shear/moment magnitudes against
the analytical cantilever actions and checks support-reaction magnitudes.

CI run `49119025923` passed this fixture on Python 3.12, Python 3.13, and the
IFC-enabled Python 3.12 job. This validates the declared slot mapping for this
specific reversed-connectivity fixture; it does not define a universal sign
convention or local-to-global transformation.

### 2D forceBeamColumn uniformly loaded cantilever

The live fixture uses a 4 m cantilever under a 1 kN/m uniform transverse load
with five-point Lobatto integration. It queries the section force at the root,
midpoint integration point, and free end, checking the moment magnitudes
against the analytical elastic values (8, 2, and 0 kN·m).

The official OpenSees documentation lists `section <sectionNumber> ...` and
`integrationPoints` as supported `forceBeamColumn` element responses.
Section numbers identify integration points from node I to node J.
`sectionX x` selects the section closest to a requested physical location;
it does not promise a continuously evaluated response at every x.

Sources:
- [Force-Based Beam Column Element](https://opensees.github.io/OpenSeesDocumentation/user/manual/model/elements/forceBeamColumn.html)
- [Element Recorder: section response and sectionX](https://opensees.github.io/OpenSeesDocumentation/user/manual/output/ElementRecorder.html)
- [Beam Integration: locations and weights](https://opensees.github.io/OpenSeesDocumentation/user/manual/model/beamIntegration.html)

The section fixture establishes usable responses at those integration points
for this formulation and load case. It does **not** establish the continuous
moment envelope between integration points.

## Versioned response-layout registry (initial)

`prototypes/opensees_response_layout_registry.py` introduces an exact-match,
fail-closed registry. Its first entry is
`OPENSEES-ELASTICBEAMCOLUMN-2D-LOCALFORCE-0.1`, scoped to the six-slot
2D `elasticBeamColumn` `localForce` vector:

`[N_i, V_i, M_i, N_j, V_j, M_j]`.

The registry requires an exact match on solver, element formulation, response
query, model dimension, DOFs per node, and response length. Unknown IDs and
context mismatches are rejected. Slot mapping preserves the raw numerical
values and signs; it does not transform local actions to global axes or
interpret engineering demand.

The entry records aligned-axis, 30-degree rotated, and reversed-connectivity
live fixtures as its current validation evidence. This is not evidence for
arbitrary orientations, 3D elements, or other formulations. No
`forceBeamColumn` end-force layout is registered yet.

**Integration boundary:** `prototypes/opensees_capture_layout_adapter.py`
now provides an opt-in registry-backed wrapper around raw capture. It requires
explicit model dimension and DOFs per node, resolves every element against the
registry, and fails closed on unknown IDs or context mismatches. On success it
retains the raw vector and adds sign-preserving component names. Its status is
`LAYOUT_MAPPED_NOT_ENGINEERING_INTERPRETED`; it does not transform axes or
produce design actions. The lower-level raw capture function remains unchanged
and continues to emit `NOT_INTERPRETED`.

## Deliberate limitations

This prototype does **not**:
- run an analysis or prove that the supplied result digest identifies the
  current OpenSees domain state;
- authenticate the solver executable or its build;
- provide a universal force-vector interpretation registry;
- transform forces into global axes;
- turn finite integration-point samples into a certified continuous moment
  diagram;
- independently verify general assembled model equilibrium or compare
  against a second solver;
- authorize a W-beam F2 calculation or issue a CAL verdict.

Element-end forces alone are insufficient to establish the interior
bending-moment envelope for a member under distributed loading. Integration
point section forces are useful native samples, but maxima between samples
still require a separately justified recovery or bounding method. The W-beam
F2 adapter must continue to ABSTAIN whenever the continuous moment envelope
is not independently established.

## Tests

- `tests/test_opensees_native_force_capture.py`: fake-provider contract tests
  for raw vector preservation, source identity, deterministic ordering and
  hashing, malformed responses, duplicate tags, and tamper detection.
- `tests/test_opensees_native_force_capture_live.py`: live aligned-axis elasticBeamColumn
  tip-load cantilever with analytical end-action and support-reaction checks.
- `tests/test_opensees_native_force_capture_rotated_live.py`: live 30-degree
  elasticBeamColumn cantilever with geometry-derived local/global reaction parity.
- `tests/test_opensees_response_layout_registry.py`: exact-match registry
  resolution, unsupported-context rejection, and sign-preserving slot mapping.
- `tests/test_opensees_capture_layout_adapter.py`: opt-in adapter mapping,
  raw-vector preservation, artifact re-hashing, and fail-closed context checks.
- `tests/test_opensees_capture_layout_adapter_live.py`: live adapter checks for
  aligned and 30-degree rotated cantilevers.
- `tests/test_opensees_capture_layout_adapter_reversed_connectivity_live.py`:
  live cantilever with element i/j connectivity reversed relative to global X;
  CI run `49119025923` passed on Python 3.12, Python 3.13, and IFC-enabled
  Python 3.12.
- `tests/test_opensees_forcebeamcolumn_section_response_live.py`: live
  forceBeamColumn uniform-load cantilever with section-moment checks at three
  Lobatto integration points.

CI run `49114215963` passed after the initial registry was added:
- Python 3.12: regression suite passed.
- Python 3.13: regression suite passed.
- IFC-enabled Python 3.12: regression suite passed.

The registry-backed adapter and its fake-provider tests were added after that run.
CI run `49115357486` passed the live adapter tests against aligned and 30-degree
rotated OpenSeesPy cantilevers on Python 3.12, Python 3.13, and IFC-enabled
Python 3.12. A reversed-connectivity live fixture was then added and requires
its own fresh CI execution.

## Promotion gates

- supported-formulation-specific response layouts and local-axis definitions;
- additional orientations, element formulations, load patterns and nonlinear
  state fixtures;
- independent source-to-export parity and assembled equilibrium checks for
  each promoted formulation;
- verified continuous-force recovery or conservative envelope bounds;
- CI execution on every declared Python/OpenSeesPy version.
