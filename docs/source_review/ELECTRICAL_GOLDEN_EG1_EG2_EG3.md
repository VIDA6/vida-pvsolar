# Electrical Golden E-G1 / E-G2 / E-G3

Date: 2026-10-06
Status: IMPLEMENTATION_WRITTEN / TARGETED_TESTS_PENDING

## New deterministic schedule projection

Added to the existing Vida electrical analytical boundary:
- ElectricalScheduleRow
- ElectricalSchedule
- build_electrical_schedule(topology)

Rules:
- schedule is projected only from canonical Topology;
- stable instance_id is preserved;
- missing catalog/voltage/power/length fields remain NOT_CHECKED;
- no conductor size, ampacity, protection rating, fault duty, code rule or manufacturer property is inferred.

No second electrical topology/model was created.

## E-G1 Small rooftop PV

Fixture validates:
- explicit module quantity and nameplate power;
- two explicit string voltage records;
- inverter identity/catalog revision/power;
- DC and AC cable route quantities;
- logical SLD generated from canonical Topology;
- deterministic schedule;
- BOQ cable quantities from canonical IDs;
- CAD physical layout references;
- one stable cable ID crosses schedule -> BOQ -> CAD layout;
- no breaker is invented.

This is a synthetic engineering golden fixture, not a manufacturer or code-compliance case.

## E-G2 PV + BESS

Fixture validates explicit:
- PV module aggregate;
- inverter;
- battery;
- BMS;
- PCS;
- AC bus;
- critical load;
- grid;
- AC/DC connection semantics.

Assertions:
- diagram contains PV_ARRAY / INVERTER / BESS / LOAD / GRID_SOURCE as mapped from explicit topology;
- no breaker is invented;
- reordered canonical input produces identical deterministic diagram JSON;
- schedule preserves supplied voltage/power fields;
- missing BMS specification remains NOT_CHECKED.

## E-G3 Three-phase industrial

Fixture:
- 20 kV utility;
- 20/0.4 kV transformer;
- multiple industrial/motor-labelled loads;
- PV static generation;
- BESS discharging;
- balanced AC Newton-Raphson pandapower runtime.

Assertions:
- convergence;
- LV bus within explicit voltage limits;
- transformer loading within explicit limit;
- positive transformer active loss;
- active/reactive power-balance residual closure;
- BESS negative p_mw (discharging under canonical sign convention) reduces utility import.

Motor starting/transient behavior is not claimed by this steady-state case.

## Promotion boundary

No new REST/MCP surface.
No capability-registry promotion before this targeted gate is green.

Required:
0 failed / 0 errors.
