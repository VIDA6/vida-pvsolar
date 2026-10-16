# Vida PVSolar — Phase 7 Universal Load Catalog, Load Profile & Motor Starting Engine
Date: 2026-10-02
Branch: `vida-v1.1.0-rc2-hardening`
Scope: local development only
Deployment state: **NOT DEPLOYED**

## 1. Architecture

Phase 7 is implemented as three separate layers:

```text
Universal Load Catalog
  app/platform/loads.py
  app/services/load_catalog.py
  app/sql/load_catalog.sql
        ↓
Load Profile Engine
  app/services/load_profile.py
        ↓
Motor Starting Engine
  app/services/motor_starting.py
        ↓
Phase 6 Compatibility
  app/services/compatibility_service.py
```

The Load Catalog is deliberately separate from the Phase 4 Equipment Catalog.
Public Load Catalog endpoints are read-only. Missing catalog files are not created by status/search/resolve requests.

## 2. Universal Load Catalog

Supported sector taxonomy:
Residential, Office, Commercial, Retail, Restaurant, Hotel, Hospital,
Healthcare, Laboratory, School, University, Data Center, Telecom,
Agriculture, Water Pumping, Wastewater, Industrial, Factory, Mining,
Oil & Gas, Workshop, Warehouse, Cold Storage, Transportation,
EV Charging, Marine and Construction.

The taxonomy is broader than the seeded database. It does **not** imply authoritative power values exist for every category.

Typed fields include:
- sector/category/subcategory
- load type
- device/generic name
- manufacturer/model when applicable
- rated/typical/min/max/standby power
- voltage/phase/frequency
- PF and efficiency
- motor flag
- criticality and interruptibility
- duty cycle/cycling
- operating hours and day/night metadata
- weekday/weekend/seasonality references
- starting power/current/multiplier/kVA
- EV charging foundation
- stochastic schedule foundation
- sources and per-parameter provenance
- verification status/confidence/revision

Load records are immutable by `load_id + revision`.

## 3. Source Review

### ResStock
Local repository:
```text
vida/vida-pvsolar/vida-pvsolar-full-repos/resstock
commit dd25369f41a83a0767aefeeac0b6f8a0b0edd649
origin https://github.com/NatLabRockies/resstock
```

Observed license:
`LICENSE.md` is a custom Alliance for Energy Innovation redistribution license with explicit conditions. It is not treated as a simple MIT/BSD dependency.

Decision:
**REFERENCE_ONLY / future ADAPT after license review**

Useful exact references:
```text
resources/hpxml-measures/BuildResidentialScheduleFile/resources/schedules.rb
  class ScheduleGenerator
  create_stochastic_schedules
  simulate_occupant_activities
  generate_occupancy_schedules
  fill_plug_loads_schedule
  generate_plug_load_schedule
  generate_dishwasher_power_schedule
  generate_clothes_washer_dryer_power_schedules
  generate_cooking_power_schedule

resources/hpxml-measures/HPXMLtoOpenStudio/resources/schedules.rb
  HourlyByMonthSchedule
  HourlyByDaySchedule
  MonthWeekdayWeekendSchedule
  Schedule.annual_equivalent_full_load_hrs
  SchedulesFile.import
  SchedulesFile.export
  SchedulesFile.annual_equivalent_full_load_hrs
  SchedulesFile.calc_design_level_from_annual_kwh
```

No ResStock source was copied into Vida Core.

### ComStock
A local path exists, but the checkout contains only `.git` metadata and no usable working tree in this audit. No code reuse claim is made.

### RAMP / RichardsonPy / AMPED / LoadProfileGenerator / EnergyPlus / OpenStudio / FLEX / MEASUR / eCalc
No usable checkout matching these names was found in the current workspace during this phase. They remain future research candidates; no integration claim is made.

## 4. Load Profile Engine

Supported output resolutions:
- 15-minute
- hourly
- daily
- monthly

Supported time bases:
- partial explicit timezone-aware interval
- full calendar year

Calendar-year hourly axes:
- non-leap year: **8760**
- leap year: **8784**

UTC stepping is used internally for exact interval continuity; timestamps are returned in the requested local timezone, preserving DST transitions without duplicate UTC instants.

Supported deterministic inputs:
- explicit schedule rules
- duty cycle
- seasonality
- standby power
- operating hours fallback
- critical/noncritical class
- coincidence factor
- phase assignment metadata

Stochastic inputs have a typed foundation only:
- occupancy reference
- start-time distribution reference
- duration distribution reference
- event probability
- random seed

There is no operational stochastic generator yet.
## 5. Energy and Electrical Equations

Per interval:
```text
E_i = P_i × Δt
```

Total energy:
```text
E_total = Σ E_i
```

When PF is supplied:
```text
Q = P × tan(arccos(PF))
S = sqrt(P² + Q²)
```

Load factor:
```text
LoadFactor = E_total / (P_peak × total_hours)
```

Bill calibration for each supplied billing month:
```text
scale_month = billed_kWh / template_month_kWh
P_calibrated(t) = P_template(t) × scale_month
E_calibrated(t) = E_template(t) × scale_month
```

Bill-calibrated profiles are explicitly marked:
`profile_type=BILL_CALIBRATED`, `source_type=ESTIMATED`, `confidence=LOW`.

Day/night energy is recomputed from calibrated timestamps. Critical/noncritical energy split is proportionally scaled and labeled as estimated because point-level critical decomposition is not retained by the calibration contract.

## 6. Measured Profiles

Measured input currently supports strict 15-minute or hourly intervals.

Rules:
- timestamps must be timezone-aware
- timestamps must be unique
- spacing must be exactly regular in UTC
- a missing interval must be represented explicitly with `quality=MISSING`
- missing values are never silently filled
- hourly measured data does not fabricate a 15-minute peak

## 7. Aggregation

Profiles can be aggregated only when they share:
- exact UTC timestamps
- resolution
- timezone
- day/night window

Active and reactive powers are summed independently. Apparent power is recomputed when reactive power is known for every component profile.

## 8. Motor Starting Engine

Motor model fields include:
- rated kW
- rated current or derivable current inputs
- voltage/phase/frequency
- PF/efficiency
- starting method
- starting current or multiplier
- starting kW/kVA/PF
- start duration
- starting torque metadata
- locked-rotor current/kVA metadata
- starts/hour
- simultaneous group
- delay/sequence/priority
- provenance/confidence

Supported starting-method labels:
DOL, Star-Delta, Soft Starter, VFD, Autotransformer, Part Winding, Other.

No method-specific reduction factor is invented. Non-DOL behavior requires explicit supplied starting data.

Rated current, when derived:
```text
Single phase:
I_rated = P_shaft / (η × V × PF)

Three phase:
I_rated = P_shaft / (η × sqrt(3) × V × PF)
```

Starting current:
```text
I_start = I_rated × k_start
```

Apparent starting power:
```text
Single phase:
S_start(kVA) = V × I_start / 1000

Three phase:
S_start(kVA) = sqrt(3) × V × I_start / 1000
```

Active starting power is calculated only when starting PF or explicit starting kW is supplied:
```text
P_start = S_start × PF_start
```

Motor surge remains separate from the hourly energy profile.

## 9. Multiple-Motor Starts

Each start is an event with:
- start offset
- duration
- kVA/kW/current
- phase/voltage
- simultaneous group

Worst-case starting kVA is evaluated from actual temporal overlap, not by summing every motor carrying the same group label.

Sequential delays therefore reduce simultaneous surge when starts do not overlap.

## 10. Integration with Phase 6

Motor starting output converts to `MotorSurgeRequirement` with provenance.

Checks implemented:
- motor starting kVA vs inverter explicit surge kVA
- motor duration vs inverter surge duration
- starting kW vs inverter surge kW when active power is known
- battery peak active power when motor starting kW and inverter efficiency are known
- battery peak duration
- battery peak DC current using battery-stack Vmin when required inputs are known

For battery-side current:
```text
P_dc_required = P_start / η_inverter
I_dc_required = P_dc_required × 1000 / V_battery_stack_min
```

If starting PF/kW is unknown, battery active-power approval is `UNVERIFIED`; kVA is never silently converted to kW.

## 11. Phase Assignment Summary

Project summary reports connected kW by L1/L2/L3/DC/UNASSIGNED.
Three-phase connected power is divided equally across L1/L2/L3 for the connected-load balance summary.

Nominal connected phase imbalance:
```text
imbalance_% = (max(P_L1,P_L2,P_L3) - min(P_L1,P_L2,P_L3))
              / average(P_L1,P_L2,P_L3) × 100
```

This is connected-load balance metadata, not a time-series phase power-flow solution.
## 12. REST API

Read-only/catalog:
```text
GET /v1/loads/status
GET /v1/loads/categories
GET /v1/loads/search
GET /v1/loads/resolve
```

Load profile calculations:
```text
POST /v1/load-profile/generate
POST /v1/load-profile/aggregate
POST /v1/load-profile/calibrate
POST /v1/load-profile/measured
POST /v1/load-profile/summary
```

Motor calculations:
```text
POST /v1/motor-start/calculate
POST /v1/motor-start/aggregate
POST /v1/motor-start/compatibility
```

There is no public Load Catalog insertion/update/delete endpoint.

## 13. Capability Matrix

| Capability | Status |
|---|---|
| Universal Load Catalog | IMPLEMENTED |
| Sector/category taxonomy | IMPLEMENTED |
| Revision + provenance | IMPLEMENTED |
| Read-only search/resolve API | IMPLEMENTED |
| Deterministic schedule profile | IMPLEMENTED |
| 15-min / hourly / daily / monthly | IMPLEMENTED |
| 8760 / 8784 calendar year | IMPLEMENTED |
| DST-safe UTC interval axis | IMPLEMENTED |
| Day/night energy | IMPLEMENTED |
| Critical/noncritical energy | IMPLEMENTED |
| Measured profile ingestion | IMPLEMENTED |
| Missing-point explicit quality | IMPLEMENTED |
| Profile aggregation | IMPLEMENTED |
| Basic bill calibration | IMPLEMENTED |
| Connected phase balance summary | IMPLEMENTED |
| Motor DOL calculations | IMPLEMENTED |
| Star-Delta/Soft Starter/VFD labels with explicit start data | IMPLEMENTED |
| Multiple-motor overlap aggregation | IMPLEMENTED |
| Motor → inverter surge compatibility | IMPLEMENTED |
| Motor → battery peak compatibility | IMPLEMENTED |
| Stochastic occupancy/event generator | FOUNDATION_ONLY |
| ResStock runtime adapter | FOUNDATION_ONLY |
| ComStock runtime adapter | FOUNDATION_ONLY |
| EnergyPlus/OpenStudio runtime adapter | FOUNDATION_ONLY |
| Bill OCR | NOT IN PHASE 7 |
| GIS/3D shading | NOT IN PHASE 7 |

## 14. Validation

Synthetic validation data is explicitly labeled `TEST FIXTURE`.
No real manufacturer motor/load database was fabricated.

Phase 7 target tests cover:
- catalog revision immutability
- provenance round trip
- sector/category coverage
- SQL wildcard escaping
- hourly energy conservation
- 15-minute energy conservation
- 8760 / 8784
- DST continuity
- schedule windows
- daily/monthly aggregation
- critical/noncritical split
- measured missing points
- monthly bill calibration
- profile aggregation
- phase connected-load balance
- explicit unit conversion
- DOL / star-delta / soft-starter / VFD explicit data
- engineering-default provenance guard
- kVA/current consistency
- overlapping/sequential motor starts
- motor surge → Phase 6 compatibility
- read-only API behavior

## 15. Known Limitations

- Catalog taxonomy is broad; authoritative load values are not seeded automatically.
- No operational stochastic schedule generator exists.
- No runtime ResStock/ComStock/EnergyPlus/OpenStudio adapter exists.
- No measured gap-filling algorithm is enabled; missing points remain explicit.
- Bill calibration is basic monthly energy scaling, not an inverse appliance-disaggregation model.
- Critical/noncritical split after bill calibration is proportional, not point-level recalculated.
- No harmonic/inrush waveform or voltage-sag dynamic simulation is performed.
- No motor torque-speed transient solver exists.
- No breaker/cable/protection coordination is included.
- No grid phase time-series power-flow solution is included.
- No bill OCR is implemented in Phase 7.

## 16. Future Work

1. validated stochastic schedule engine with explicit source/licensing path
2. ResStock/ComStock/OpenStudio adapter layer
3. measured-profile gap filling with explicit quality flags and user-controlled methods
4. load-cluster calibration using bills plus measured samples
5. motor torque/start transient and voltage-drop/protection checks
6. Phase 8 bill/consumption intelligence
7. Phase 9 GIS and site intelligence

## 17. Safety / Release State

No deploy, push to main, merge to main, Render live modification, production database modification, research repository deletion or unknown-file deletion was performed.


## 18. Final Local Regression Snapshot

```text
Phase 7 baseline before implementation:
276 passed, 0 failed, 1 warning

Phase 7 focused/API validation:
33 passed, 0 failed, 1 warning

Registry + cross-phase regression:
74 passed, 0 failed, 1 warning

Final full repository regression:
310 passed, 0 failed, 1 warning
```

Authoritative capability registry after Phase 7:
```text
44 IMPLEMENTED
23 FOUNDATION_ONLY
8 NOT_IMPLEMENTED
75 total
```

The only remaining warning is the pre-existing Starlette TestClient deprecation for `anyio.abc.BlockingPortal`.
