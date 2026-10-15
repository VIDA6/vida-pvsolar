# Energy Intelligence Architecture Map

Date: 2026-10-04

The existing Vida architecture remains authoritative. Energy Intelligence is added inside the existing `app/platform`, `app/services`, API, MCP and persistence layers rather than as a second parallel application.

| Domain | Current state | Current / target location | Decision |
|---|---|---|---|
| PV | EXISTING | `app/platform/solar_physics.py`, `pvlib_physics.py`, services | Extend, do not duplicate |
| BESS | PARTIAL | `app/platform/models.py`, `simulation.py`, `app/services/bess.py` | Reuse existing battery contracts |
| Geometry | EXISTING/WIP | `app/platform/layout3d.py`, `shading3d.py`, tracker modules | Preserve Phase H WIP |
| Grid | FOUNDATION_ONLY ADAPTER READY | app/platform/grid.py; app/adapters/pandapower.py; legacy foundations retained | Vida-native network schema + fail-closed pandapower payload; runtime/SimBench validation pending |
| Telemetry | PARTIAL | `app/services/telemetry.py`, professional SCADA models | Future SunSpec/Modbus read-only adapter |
| Demand | EXISTING | `app/platform/loads.py`, `app/services/load_profile.py` | Reuse; no second demand engine |
| Supply/assets | PARTIAL -> IMPLEMENTED FOUNDATION | `app/platform/energy_intelligence.py` | Solver-neutral EnergyAsset model |
| Dispatch | IMPLEMENTED SCREENING + existing PV/BESS dispatch | app/platform/dispatch.py, app/services/dispatch.py, app/platform/simulation.py | Vida-native screening merit-order core; future GridPath adapter remains separate |
| Adequacy | IMPLEMENTED BOUNDED CORE | app/platform/adequacy.py; app/services/adequacy.py | Deterministic, storage and bounded exact probabilistic core; PRAS/RTS large-fleet validation pending |
| Reliability | FOUNDATION_ONLY | professional FMEA/RAM + Energy Intelligence | Add explicit adequacy reliability metrics |
| Gas | FOUNDATION_ONLY ADAPTER READY | app/platform/gas.py; app/adapters/pandapipes.py | Vida-native gas schema + fail-closed pandapipes payload; runtime pending |
| Thermal | FOUNDATION_ONLY ADAPTER READY | app/platform/thermal.py; app/adapters/tespy.py; app/services/thermophysical.py | TESPy/CoolProp boundaries exist; dependencies/runtime validation pending |
| Industry | IMPLEMENTED BALANCE/IMBALANCE CORE | app/platform/industrial.py; app/services/industrial_intelligence.py | Multi-carrier balance, normalized deficit taxonomy and evidence-based root-cause attribution |
| Planning | MISSING | future solver-neutral planning schema | Select one initial external solver later |
| Economics | EXISTING/PARTIAL | `app/services/pv_finance.py`, professional lifecycle TCO | Reconcile, never duplicate |
| Risk/uncertainty | PARTIAL | existing uncertainty/Monte Carlo + future SALib adapter | Vida orchestration remains authoritative |
| Validation | EXISTING -> EXTENDED | `app/platform/professional.py` | Reuse CalculationValidation; add validation basis |

## New P0 module

`app/platform/energy_intelligence.py` is a domain module inside the existing platform layer, not a new parallel package. It currently owns:

- source/provenance classification for Energy Intelligence inputs;
- study/scenario metadata;
- country-neutral energy asset/location contracts;
- installed/available/dependable/firm capacity representation;
- storage MW vs MWh separation;
- portfolio capacity summaries with explicit completeness flags.

No external solver concepts are exposed as the canonical Vida model.
