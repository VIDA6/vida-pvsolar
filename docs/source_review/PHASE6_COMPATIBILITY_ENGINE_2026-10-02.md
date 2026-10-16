# Vida PVSolar — Phase 6 Compatibility Engine
Date: 2026-10-02
Scope: local working tree on `vida-v1.1.0-rc2-hardening`
Deployment state: **NOT DEPLOYED**
Production impact: **NONE**

## Architecture

Phase 6 adds a typed, deterministic and read-only compatibility layer without replacing the existing string-sizing or equipment-catalog services.

```text
app/platform/compatibility.py
    typed request/result/evidence contracts
          ↓
app/services/compatibility_service.py
    deterministic engineering checks
          ↓
app/services/equipment_catalog.py
    explicit revision or latest VERIFIED revision
          ↓
FastAPI read-only calculation routes
```

Existing `app/services/pv_electrical.corrected` is reused for datasheet linear temperature correction. No duplicate voltage-temperature implementation and no unprovided diode-model parameters are invented.

Input modes:
- Catalog selector: `catalog_id` with optional explicit revision. If revision is omitted, the newest `VERIFIED` revision is preferred, otherwise the latest available revision is returned transparently.
- Explicit specification: exact manufacturer, exact model, exact revision and `USER_INPUT` provenance are mandatory.

Compatibility calculation has no equipment-record mutation and no production/database side effect.

## Typed Results

Each result includes:
- exact equipment A/B identity and revision
- `overall_status`: `PASS | WARNING | BLOCKED | UNVERIFIED`
- checks with actual value, required min/max, unit, margin and margin percent
- formula/method
- input source evidence and assumptions
- confidence
- machine-readable blocker/warning code
- verification level
- calculation timestamp and engine version

Aggregation:
1. any `BLOCKED` → overall `BLOCKED`
2. otherwise any required `UNVERIFIED` → overall `UNVERIFIED`
3. otherwise any `WARNING` → overall `WARNING`
4. otherwise → `PASS`

## Module ↔ Inverter Checks

Implemented:
1. cold-condition maximum DC voltage
2. hot-condition minimum MPPT voltage
3. cold-condition maximum MPPT voltage
4. separate full-power MPPT range check
5. startup voltage
6. recommended minimum/maximum modules per string
7. operating current per MPPT
8. short-circuit current per MPPT
9. physical input count
10. independent MPPT count
11. strings per MPPT
12. mixed orientation/tilt warning
13. parallel string-length mismatch warning
14. module-model consistency guard
15. absolute maximum DC input power
16. configurable preferred DC/AC ratio
17. source/verification quality checks

### Voltage formulas

Datasheet linear coefficient:
```text
V(T) = Vref × [1 + beta_fraction_per_C × (T - Tref)]
```

For percent coefficients:
```text
beta_fraction_per_C = beta_percent_per_C / 100
```

For voltage coefficients:
```text
V(T) = Vref + beta_V_per_C × (T - Tref)
```

String checks:
```text
Voc_string_cold = Ns × Voc(Tcold)
Vmp_string_hot  = Ns × Vmp(Thot)
Vmp_string_cold = Ns × Vmp(Tcold)
```

Recommended range:
```text
Nmin = ceil(MPPT_min / Vmp_hot)
Nmax = min(
    floor(Vdc_max / Voc_cold),
    floor(MPPT_max / Vmp_cold)
)
```

Current checks:
```text
Imp_MPPT = parallel_strings_on_MPPT × Imp_module
Isc_MPPT = parallel_strings_on_MPPT × Isc_module
```

DC/AC:
```text
DC_AC_ratio = installed_DC_kWp / rated_AC_kW
```

The preferred DC/AC range is caller-configurable and is not treated as a universal hard limit.
## Environmental Design Conditions

Typed `DesignConditions` includes:
- minimum ambient temperature
- maximum ambient temperature
- minimum design cell temperature
- maximum design cell temperature
- altitude
- source type/reference
- confidence

If cold cell temperature is absent but minimum ambient temperature exists, the engine may use cold cell temperature ≈ minimum ambient temperature only as an explicit `ENGINEERING_DEFAULT` assumption with reduced confidence and an `ESTIMATED_TEMPERATURE_CONDITION` warning.

No default hot-cell temperature is fabricated.

## Battery ↔ Inverter Checks

Implemented:
1. minimum battery-stack voltage
2. maximum battery-stack voltage
3. nominal stack voltage reporting
4. charge-current capability
5. continuous discharge-current capability
6. continuous power capability
7. peak power
8. peak duration
9. maximum charge power
10. charge C-rate
11. discharge C-rate
12. series connection limit
13. parallel connection limit
14. battery chemistry restriction
15. physical BMS communication interface
16. manufacturer approved compatibility list
17. explicit manufacturer incompatibility
18. firmware/protocol dependency foundation

Stack voltage:
```text
Vstack_min = battery_Vmin × series_count
Vstack_nom = battery_Vnom × series_count
Vstack_max = battery_Vmax × series_count
```

Parallel current:
```text
Iavailable = battery_current_limit × parallel_count
```

C-rate:
```text
C_rate = inverter_battery_current / total_parallel_capacity_Ah
```

When battery-side continuous inverter power is not supplied but rated AC power and an explicit inverter efficiency are available:
```text
Pdc_required ≈ Pac_rated / efficiency
```
This derivation is recorded as an assumption, not hidden.

Battery energy/capacity sizing remains outside equipment compatibility. A battery may be electrically compatible while being undersized for the application.

## BMS and Manufacturer Evidence

A common physical interface such as CAN/RS485/Modbus proves only interface overlap. It does **not** prove protocol/manufacturer compatibility.

Decision hierarchy:
- explicit manufacturer incompatibility → `BLOCKED / MANUFACTURER_INCOMPATIBLE`
- explicit approved counterpart list → strong positive evidence
- electrical/interface compatibility without approved-list evidence → `WARNING / MISSING_APPROVED_COMPATIBILITY_LIST`

Firmware minimums and protocol-version fields are modeled, but semantic firmware/version compatibility remains foundation-only and produces a warning when dependency data is present but cannot yet be evaluated.

## Provenance Rules

Each check carries evidence. Catalog records map existing equipment source and parameter-provenance records into compatibility evidence.

Critical parameter absence is never silently filled with a guessed electrical value.

Source-quality behavior:
- VERIFIED specifications with sufficient evidence can support PASS.
- unverified specifications add `UNVERIFIED_DATASHEET`
- third-party sources add `THIRD_PARTY_SPEC_SOURCE`
- engineering-default design conditions add `ESTIMATED_TEMPERATURE_CONDITION`

Explicit input must carry `USER_INPUT` provenance and an exact equipment revision.

## Blocker Codes

Current machine-readable blocker registry:
- `NO_VALID_STRING_LENGTH`
- `MODULE_STRING_VOC_EXCEEDS_INVERTER_MAX_DC`
- `STRING_VMP_BELOW_MPPT_MIN`
- `STRING_VMP_ABOVE_MPPT_MAX`
- `STRING_VOLTAGE_BELOW_STARTUP`
- `INSUFFICIENT_MPPT_INPUTS`
- `MPPT_CURRENT_EXCEEDED`
- `MPPT_ISC_EXCEEDED`
- `PV_DC_POWER_EXCEEDS_INVERTER_MAX`
- `BATTERY_VOLTAGE_OUT_OF_RANGE`
- `BATTERY_SERIES_LIMIT_EXCEEDED`
- `BATTERY_PARALLEL_LIMIT_EXCEEDED`
- `BATTERY_CHARGE_CURRENT_INSUFFICIENT`
- `BATTERY_CONTINUOUS_CURRENT_INSUFFICIENT`
- `BATTERY_CONTINUOUS_POWER_INSUFFICIENT`
- `BATTERY_PEAK_POWER_INSUFFICIENT`
- `BATTERY_PEAK_DURATION_INSUFFICIENT`
- `BATTERY_CHARGE_POWER_INSUFFICIENT`
- `BATTERY_CHARGE_C_RATE_EXCEEDED`
- `BATTERY_DISCHARGE_C_RATE_EXCEEDED`
- `BATTERY_CHEMISTRY_UNSUPPORTED`
- `BMS_PROTOCOL_UNSUPPORTED`
- `MANUFACTURER_INCOMPATIBLE`
## Warning Codes

Current warning registry:
- `MISSING_CRITICAL_SPEC`
- `UNVERIFIED_DATASHEET`
- `THIRD_PARTY_SPEC_SOURCE`
- `ESTIMATED_TEMPERATURE_CONDITION`
- `LOW_VOLTAGE_MARGIN`
- `OUTSIDE_FULL_POWER_MPPT_RANGE`
- `MIXED_ORIENTATION_SAME_MPPT`
- `STRING_LENGTH_MISMATCH_SAME_MPPT`
- `MIXED_MODULE_MODELS_UNVERIFIED`
- `HIGH_DC_AC_RATIO`
- `LOW_DC_AC_RATIO`
- `BATTERY_NOMINAL_VOLTAGE_MISMATCH`
- `MISSING_APPROVED_COMPATIBILITY_LIST`
- `FIRMWARE_COMPATIBILITY_UNVERIFIED`

## API

Read-only calculation endpoints:
```text
POST /v1/compatibility/module-inverter
POST /v1/compatibility/battery-inverter
POST /v1/compatibility/system
```

No compatibility endpoint inserts, updates or deletes equipment records.

## Catalog Schema Integration

Equipment catalog remains SQLite v2; migration counter is now **3** for Phase 6 field additions.

Added/extended fields include:
- module Vmp temperature coefficient
- inverter total input count
- full AC foundation: voltage, phase, frequency, rated AC current, grid connection
- inverter battery charge/discharge power and surge duration
- battery chemistry support lists
- approved/incompatible battery lists
- battery charge/discharge current and charge power
- compatible/incompatible inverter lists
- firmware/protocol foundation fields

Read paths execute local schema migration before decoding a record, so an existing local SQLite catalog is not assumed to already contain Phase 6 columns.

## AC Grid Foundation

`GridConnectionSpec` and inverter AC voltage/phase/frequency/current/grid fields exist.

Status: **FOUNDATION_ONLY**

Not yet implemented:
- project/grid authoritative connection record
- jurisdiction-specific voltage/frequency/code rules
- AC breaker/cable/protection coordination
- grid-code compliance solver

## Motor Starting Foundation

`MotorSurgeRequirement` exists with starting kVA, duration, phase and optional starting power factor. Inverter surge and battery peak power/duration fields are already compatible with a future chain:

```text
Motor starting kVA
→ inverter surge requirement
→ battery peak power/current
```

Status: **FOUNDATION_ONLY**. The motor-starting engine itself belongs to Phase 7.

## Tests

Baseline before Phase 6:
```text
247 passed
0 failed
1 warning
```

Final full local regression:
```text
276 passed
0 failed
1 warning
```

The remaining warning is the existing Starlette TestClient / `anyio.abc.BlockingPortal` deprecation.

Phase 6 tests cover:
- valid string PASS
- cold Voc over max DC BLOCKED
- hot Vmp below MPPT minimum BLOCKED
- cold Vmp above MPPT maximum BLOCKED
- operating-current and Isc violations
- physical input overflow
- mixed orientation warning
- DC/AC preferred-range warning
- missing critical coefficient UNVERIFIED
- unverified-source warning
- fraction/%/V-per-C coefficient normalization
- equality at voltage/MPPT/current limits
- zero/NaN/invalid-unit/duplicate assignment validation
- valid HV battery PASS
- Vmin/Vmax violations
- charge/discharge current
- continuous/peak power
- peak duration
- series/parallel limits
- chemistry
- physical BMS interface
- approved-list warning / explicit incompatibility block
- firmware dependency warning
- read-only API behavior
- catalog mode latest-VERIFIED revision policy

No real verified default equipment catalog was present locally during this phase. Real-equipment examples were therefore **not fabricated**; validation uses explicitly labeled synthetic `TEST FIXTURE` data.

## Known Limitations

- No official manufacturer compatibility database is bundled.
- No current manufacturer catalog ingestion exists yet.
- No semantic firmware/BMS protocol compatibility matrix exists.
- CAN/RS485/Modbus interface overlap alone is not protocol approval.
- Module compatibility supports one electrical module specification per request; mixed model assignments are not electrically cross-solved and therefore cannot silently PASS.
- Temperature-aware voltage uses verified/caller-provided datasheet linear coefficients. A full CEC/PVsyst/single-diode voltage solver is not inferred without sufficient parameter data.
- Site design conditions are caller/catalog inputs; no weather extreme-value design service is implemented here.
- MPPT irradiance mismatch is represented only through assignment metadata/warnings, not a physical mismatch-loss solver.
- Grid AC compatibility and motor starting are foundation-only.
- Compatibility is distinct from system sizing and optimization.

## Future Work

1. Phase 5.1 official-source/PDF/table/OCR and manufacturer import adapters.
2. richer multi-module MPPT electrical mismatch evaluation.
3. manufacturer BMS protocol/firmware compatibility matrices with version semantics.
4. authoritative grid-connection model and jurisdictional AC rules.
5. Phase 7 Universal Load Catalog / Load Profile / Motor Starting Engine.

## Safety / Release State

No deploy, push to main, merge to main, Render live modification, production database modification, research-repository deletion or unknown-file deletion was performed.
