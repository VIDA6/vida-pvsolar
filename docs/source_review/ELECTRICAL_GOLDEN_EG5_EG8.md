# Electrical Golden E-G5 / E-G8

Date: 2026-10-06
Status: IMPLEMENTATION_WRITTEN / TARGETED_TESTS_PENDING

## E-G5 pandapower cross-check

Purpose:
Cross-check Vida-normalized pandapower output against a separately constructed direct pandapower network.

Fixture:
- 20 kV two-bus system
- explicit 1 km line parameters
- 0.10 MW + 0.02 MVAr load
- 0.03 MW static PV generator
- 0.01 MW charging storage
- explicit slack grid

Assertions:
- bus voltage magnitude matches direct pandapower
- bus angle matches direct pandapower
- line loading matches
- active loss matches
- Vida power-balance residual closes
- explicit R/X/C survive adapter payload
- no standard cable type is inferred

This is a normalization/cross-check test. It does not validate pandapower against itself as an independent physics solver; analytical E-G4 and SimBench remain separate validation evidence.

## E-G8 no invented protection

Added typed protection-boundary assessment.

If no breaker/fuse/relay is supplied:
- status = NOT_CHECKED
- protection_device_ids remains empty
- warning = PROTECTION_DEVICE_NOT_SUPPLIED
- warning = PROTECTION_STATUS_NOT_CHECKED

If a protection device ID is supplied:
- status = INPUT_PRESENT_NOT_VALIDATED
- no PASS is emitted
- no breaking-capacity or coordination result is invented

Current boundary does not implement:
- fault-duty calculation
- breaking-capacity verification
- TCC/selectivity
- relay settings
- fuse curves
- SPD/RCD coordination
- code compliance

No REST/MCP exposure.
No capability-registry promotion before green regression.
