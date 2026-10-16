# Energy Intelligence Cross-Engine Validation — 2026-10-05

## Scope

This checkpoint validates consistency between independently implemented Vida engines.

## Cases

### Capacity expansion -> deterministic adequacy

A full-calendar-year oemof.solph/HiGHS planning case has:

- load: 80 MW flat
- existing firm capacity: 40 MW
- candidate firm capacity: up to 100 MW

The planning runtime builds 40 MW. The resulting 80 MW supply trace is then passed to Vida deterministic adequacy.

Validation result:

- peak deficit: 0 MW
- energy deficit / EUE: 0 MWh
- LOLE: 0 event-periods
- LOLP: 0
- peak capacity margin: 0 MW

### Unit commitment -> flexibility

A committed 100 MW generator starts at 40 MW and is limited to 0.5 MW/min upward ramp. Net load rises from 40 MW to 100 MW over 60 minutes.

UC result:

- second-period dispatch: 70 MW
- second-period unserved snapshot: 30 MW

Flexibility result:

- net-load ramp: 1.0 MW/min
- upward ramp capability: 0.5 MW/min
- upward ramp shortfall: 0.5 MW/min
- 0.5 MW/min x 60 min = 30 MW end-of-step capability gap

### TESPy -> CoolProp -> Exergy

A TESPy compressor solution supplies inlet/outlet thermodynamic states. Those states are independently evaluated for physical exergy with the controlled CoolProp service and an explicit dead state.

The compressor shaft power is used as component fuel exergy and stream exergy gain as product exergy.

Validation result:

- stream exergy gain > 0
- stream exergy gain < shaft-power input
- exergy destruction > 0
- exergy efficiency between 0 and 1
- product + destruction closes to fuel exergy within numerical tolerance

## Test Result

Test file: tests/test_energy_intelligence_cross_engine.py

- 3 passed
- 0 failed
- 1 oemof FutureWarning concerning legacy max/maximum alias behavior

The FutureWarning is dependency-level and does not change solved values in this validated case.
