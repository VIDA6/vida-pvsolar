# Cross-Domain Golden — Ground-Mounted Fixed-Tilt PV

Date: 2026-10-06
Status: IMPLEMENTATION_WRITTEN / TARGETED_TESTS_PENDING

## Purpose

Validate that the already bounded Vida meteorology, structural, civil,
topology/BOQ, diagram and report layers can hand engineering values across
domains without inventing missing inputs.

## Canonical chain

Weather provenance
-> air-density input
-> air density
-> explicit design wind speed
-> explicit uplift pressure coefficient
-> velocity pressure
-> uplift pressure
-> PV-table uplift force
-> support reactions
-> net support compression after explicit dead weight
-> footing bearing screening
-> BOQ projection
-> canonical engineering-flow diagram
-> deterministic report

## Inputs that must be explicit

- weather provenance
- temperature
- pressure
- relative humidity
- design wind speed
- design-wind source reference
- uplift pressure coefficient
- coefficient source reference
- PV table geometry
- support positions
- dead weight per support
- dead-weight source reference
- footing width / length
- foundation design basis
- foundation source reference
- allowable bearing pressure if PASS/FAIL is required
- canonical electrical topology and topology reference

No design-wind coefficient is inferred.

## Weather -> pressure

Air density:
existing M-G3 Vida-native ideal-gas-mixture calculation.

Velocity pressure:
q = 0.5 * rho * V^2

Uplift pressure:
p = q * C_uplift

C_uplift is caller-supplied and source-linked.

## Pressure -> structure

Existing S-G4:
uniform pressure over the explicit rectangular PV table.

Outputs:
- total uplift force
- resultant location
- left/right support uplift demands

No connection capacity is inferred.

## Structure -> foundation

For the bounded golden:
net support compression =
explicit dead weight per support - support uplift demand.

If net compression <= 0:
- bearing screening is not attempted;
- result is BLOCKED;
- uplift/anchorage foundation model is required.

If net compression > 0:
existing C-G1 gross bearing screening is called directly.

Without allowable bearing pressure:
foundation status stays NOT_CHECKED and overall chain is PARTIAL.

## BOQ

Electrical cable rows reuse app.platform.package.boq(topology).

Additional cross-domain rows are only direct projections:
- table quantity = explicit table_count
- left footing quantity = explicit table_count
- right footing quantity = explicit table_count

No concrete volume, rebar, excavation, anchor, cable size or equipment quantity
is manufactured.

## Diagram

Uses the canonical Vida Diagram model:
GENERIC_ENGINEERING_FLOW.

No second diagram schema is introduced.

## Report

The report is deterministic presentation only.
It performs no engineering calculation.

It preserves:
- state
- input hash
- provenance
- wind/pressure values
- structural reactions
- foundation statuses
- BOQ
- blockers
- warnings
- limitations
- construction_ready=false

## Revision / reproducibility

The result stores SHA-256 of the full canonical input.

Changing an upstream input or revision must change the input hash and dependent
downstream values where applicable.

This prevents a prior result from being silently treated as current for changed
inputs.

## Safety / promotion boundary

No REST/MCP exposure.
No capability-registry promotion before targeted regression is green.

No claim of:
- structural code compliance
- aerodynamic-code compliance
- geotechnical approval
- protection coordination
- manufacturer approval
- construction approval

Required gate:
0 failed / 0 errors.
