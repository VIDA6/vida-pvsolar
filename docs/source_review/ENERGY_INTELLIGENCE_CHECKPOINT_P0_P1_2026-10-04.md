# Energy Intelligence Checkpoint — P0/P1 Foundation

Date: 2026-10-04

## Repository state

- Canonical backend: `D:\vida-pvsolar`
- Branch: `vida-v1.1.0-rc2-hardening`
- Baseline HEAD: `2e24c479a37716cb4de8f7fa9e942bf28c1948aa`
- Working tree remains intentionally dirty; pre-existing RC2 hardening/Auth/Postgres/3D/shading work was preserved.
- No reset, clean, merge, push, deployment, production migration, plugin change, or donor execution was performed.

## Environment

- Validation interpreter: `.venv-pc06\Scripts\python.exe`
- Python: 3.12.10
- `pip check`: PASS at baseline
- Host Python 3.14.7 was not used as the project validation baseline.

## Baseline regression

Before Energy Intelligence implementation:

- 580 passed
- 1 Starlette/AnyIO deprecation warning

After the P0/P1 increment:

- **614 passed**
- **1 Starlette/AnyIO deprecation warning**
- Full-suite runtime: 124.38 s pytest / 126.50 s process

Net new test coverage in this checkpoint: 34 tests.

## Implemented in this checkpoint

### P0 — Common Energy Intelligence foundation

- Solver-neutral `EnergyProvenance`
- Stable study/scenario metadata
- Solver-neutral `EnergyAsset` / `EnergyAssetPortfolio`
- Installed / available / dependable / firm capacity representation
- Explicit storage MW vs MWh distinction
- Portfolio capacity summary with completeness flags
- Extended `CalculationValidation` basis:
  - ANALYTICAL_GOLDEN
  - REFERENCE_SOLVER
  - BENCHMARK_DATASET
  - PEER_REVIEWED_CASE
  - MANUFACTURER_DATA
  - FIELD_DATA

### P1 — Resource adequacy

- Deterministic chronological adequacy:
  - peak deficit
  - energy deficit
  - EUE
  - LOLE event-periods
  - deterministic LOLP fraction
  - LOLD
  - contiguous adequacy-event count
  - deficit duration
  - firm-capacity gap when inputs are complete
- System-scale storage adequacy:
  - explicit MW/MWh
  - SOC bounds
  - charge/discharge limits
  - charge/discharge efficiency
  - availability chronology
  - caller-supplied capacity-retention derate
  - before/after adequacy comparison
  - cross-check against existing Vida BESS dispatch
- Probabilistic small-fleet adequacy:
  - exact independent two-state capacity-state enumeration
  - expected LOLE event-periods
  - expected EUE
  - period LOLP
  - explicit gate on stochastic fleet size
  - no fake sequential Monte Carlo claim

### P1 — Production-cost screening

- Vida-native solver-neutral dispatch contracts
- Chronological merit-order screening dispatch
- MUST_TAKE generation and proportional curtailment
- explicit marginal cost
- explicit unserved-energy penalty
- optional heat-rate fuel burn
- stable machine warning codes
- `ProductionCostSolver` protocol boundary for future external solvers

## Explicitly NOT implemented yet

- GridPath execution/adapter
- Unit commitment binaries
- startup/shutdown cost and startup fuel
- minimum up/down enforcement
- minimum stable generation enforcement
- ramp constraints
- operating/spinning reserves
- transmission/network constraints
- hydro energy budgets
- multi-storage optimization
- emissions constraints
- sequential forced-outage failure/repair process
- common-mode outages
- large-fleet Monte Carlo adequacy
- ELCC/EFC
- RTS-GMLC cross-solver production benchmark

## Source usage

Primary reference library:
`D:\vida-pvsolar\downloads\_sources\new\VIDA_PVSOLAR_MASTER_CURATED_LIBRARY_2026-10-04`

Historical/audit workspace:
`D:\Vida_PVSolar_AI_Files`

Current WIP delta:
`D:\Vida_PVSolar_AI_Files\VIDA_PVSOLAR_ROOT_USEFUL_DELTA_2026-10-04`

Sources studied in this checkpoint include:

- powerplantmatching
- technology-data
- PyPSA
- GridPath
- PRAS / PRASCore
- existing Vida BESS dispatch
- BLAST-Lite / PyBaMM licenses as future degradation references

No donor implementation was copied into Vida Core.

## Current capability truth

- `screening_production_cost_dispatch`: IMPLEMENTED
- `deterministic_resource_adequacy`: IMPLEMENTED
- `storage_resource_adequacy`: IMPLEMENTED
- `probabilistic_resource_adequacy`: IMPLEMENTED within bounded small-fleet scope
- external GridPath production-cost adapter: NOT_IMPLEMENTED

The generated feature registry is synchronized at 111 domain capabilities and 317 numbered legacy requirements.

## Next engineering step

Continue with the same architecture by adding a validated external production-cost adapter behind the existing Vida-native `ProductionCostSolver` boundary, beginning with import/export contracts and benchmark fixtures before installing or executing an external solver.
