# Electrical Golden E-G4 — Analytical Voltage Drop

Date: 2026-10-06
Status: IMPLEMENTATION_WRITTEN / TARGETED_TESTS_PENDING

## Scope

Vida-native deterministic feeder voltage-drop/rise calculation.

Supported:
- SINGLE_PHASE
- THREE_PHASE balanced phasor approximation
- explicit R/X in ohm/km
- explicit one-way route length in metres
- explicit current
- explicit power factor
- LAGGING / LEADING reactive mode
- separate resistance/reactance voltage components
- source-reference preservation

Not included:
- conductor temperature correction
- ampacity
- grouping/derating
- harmonic/neutral effects
- code-specific voltage-drop limits
- protection selection
- automatic PASS/FAIL compliance

No standard, design limit or cable property is inferred.

## Equations

Single phase:
dV = 2 I L (R cos(phi) + s X sin(phi))

Three phase:
dV = sqrt(3) I L (R cos(phi) + s X sin(phi))

where:
- L is one-way route length in km
- s = +1 lagging
- s = -1 leading
- positive dV denotes drop
- negative dV denotes rise

## Independent golden case

Input:
- 400 V line-line
- 100 A
- 100 m one-way
- R = 0.2 ohm/km
- X = 0.08 ohm/km
- PF = 0.9 lagging

Hand-calculated expected:
- voltage change = 3.7216782084456397 V
- voltage change = 0.9304195521114099 %
- receiving voltage = 396.27832179155433 V

The test uses fixed independently calculated expected values rather than calling the production formula twice.

## Files

Added:
- app/platform/electrical_analysis.py
- app/services/electrical_analysis.py
- tests/test_electrical_voltage_drop_golden.py

## Promotion boundary

No public REST/MCP surface.
No capability-registry promotion until targeted and affected regressions are green.

Required next gate:
0 failed / 0 errors.
