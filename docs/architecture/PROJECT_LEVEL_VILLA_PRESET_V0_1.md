# Project-level villa rule presets v0.1

## Purpose

A project preset declares reusable defaults once at project setup. It supplies
candidate template-family routing hints; it is not a structural design
calculation, a scope certificate, or an ML-authored policy. The selected
engineering template must still validate its own scope and execute its own
deterministic checks and GHRS-SCALE enclosure gate.

## Policy boundaries

- Slab zone tags are mandatory controlled identifiers. Explicit typical-zone tags use the configured default; configured solid-zone overrides
  route to a distinct solid-slab template family. Missing or unknown zone tags ABSTAIN.
- Spans outside the configured ribbed-slab interval ABSTAIN. A solid-zone
  override does not waive the selected solid template's own span and scope
  checks.
- The combined-footing spacing interval only identifies candidates. A candidate
  also requires the configured story/soil predicates, axial-ratio tolerance,
  and explicit geometry/property-line clearance inputs. Overlap, property-line
  conflict, or an unmet candidate predicate ABSTAIN; the selector does not
  certify footing design.
- Spacing above the combined-footing threshold retains the isolated-footing
  default, subject to the isolated-footing template's own scope and checks.
- Column grouping is only a candidate when story, section-dimension and
  reinforcement tolerances pass. The grouped design must be re-evaluated;
  DCR delta, grouped DCR and enclosure slack are checked against the preset
  bounds. Missing or invalid evaluation values ABSTAIN.
- ML may propose geometry, tags and candidate groupings. It cannot edit the
  preset, attest scope, alter thresholds, or override a gate.
- ABSTAIN is excluded from retraining; non-PASS artifacts remain
  DRAFT_UNVERIFIED. EoR approval remains a separate release prerequisite.

## Integration contract

The current module exposes pure selectors that return ROUTE or ABSTAIN and a
candidate template family. It does not invoke a solver. The caller must pass
the selected family to the version-pinned template registry, which performs
the actual scope validation and deterministic evaluation. Do not convert a
selector ROUTE into engineering PASS or CERTIFIED artifact status.

## Threshold governance

The supplied KSA villa numbers are illustrative project policy inputs, not
universal engineering limits or validated design recommendations. Each project
must approve and hash-bind its own preset, applicable code edition, soil/design
basis, template versions and source revision. Changing any of these invalidates
dependent run evidence and requires a new run.
