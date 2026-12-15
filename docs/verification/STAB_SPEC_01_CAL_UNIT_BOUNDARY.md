# CAL-bound slenderness unit boundary

The unit adapter accepts explicit length quantities in mm or m and normalizes
them to mm. It never infers units from numeric magnitude. A unitless value,
unsupported unit, invalid moment pair, or sway input with k below 1 is rejected.

The CAL operation `rc_column.slenderness.unit_boundary.reconcile` independently
reconstructs the normalization from the original tagged input. A CAL PASS means
only unit-normalization parity; it is not a slenderness decision, ACI compliance,
or a design certificate.

The §6.2.5.1 arithmetic screen remains a separate operation. Its unresolved
moment-ratio lower bound and transverse-load treatment remain ABSTAIN conditions.
