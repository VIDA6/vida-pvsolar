# Energy Intelligence Full Regression - 2026-10-04

Repository: D:\vida-pvsolar
Branch: vida-v1.1.0-rc2-hardening
Historical working HEAD: 2e24c479a37716cb4de8f7fa9e942bf28c1948aa
Environment: Python 3.12.10, project .venv

## P0 regression before new runtime dependencies

Result:
- collected/passed: 726 / 726
- failed: 0
- skipped: 0
- warnings: 1
- duration: 142.89 s
- warning: Starlette TestClient AnyIO BlockingPortal deprecation only

Status: PASS.

## CoolProp runtime quality gate

Dependency: CoolProp==8.0.0
Targeted result: 20 passed
pip check: PASS
git diff --check: no content errors; pre-existing LF/CRLF warnings only

## pandapower + SimBench runtime quality gate

Dependencies:
- pandapower==3.5.5
- simbench==1.6.3
- transitive pandas resolution: 2.3.3 required by pandapower 3.5.5

Targeted grid result: 17 passed
Golden network: 1-LV-rural1--0-sw

Full regression after grid dependency/runtime changes:
- passed: 748
- failed: 0
- skipped: 0
- warnings: 1
- duration: 133.28 s
- pip check: PASS
- git diff --check: no content errors; pre-existing LF/CRLF warnings only

Status: PASS.

No deploy, push, merge, production migration, secret change, billing expansion, or account work was performed.

## pandapipes isolated runtime quality gate

Runtime isolation is required because:
- Vida electrical-grid runtime: pandapower==3.5.5
- pandapipes==0.15.0 requires pandapower==3.3.3

Isolated dependency file: requirements-pandapipes.txt

Targeted gas result:
- 11 passed
- methane pipe pressure-drop case
- explicit source + external boundary mass balance
- compressor pressure gain and power
- disconnected sink invalid-topology handling
- unsupported fluid fail-closed
- bidirectional mode remains not validated
- no maximum-deliverability claim from a fixed operating point

No pandapipes dependency was added to the main Vida environment.

Full regression after pandapipes runtime and registry synchronization:
- passed: 755
- failed: 0
- warnings: 1
- duration: 128.87 s
- main pip check: PASS
- isolated pandapipes pip check: PASS

## TESPy runtime quality gate

Dependency: TESPy==0.11.2
CoolProp property backend retained: CoolProp==8.0.0

Targeted thermal/property/exergy result:
- 29 passed
- Pump design solve and power/efficiency/pressure-ratio validation
- Compressor design solve and outlet-state validation
- explicit SimpleHeatExchanger cooling case
- per-component mass and energy balance residual checks
- direct CoolProp enthalpy cross-check
- unsupported component and OFFDESIGN fail-closed gates
- no implicit equipment correlation or efficiency

Full regression after TESPy runtime:
- passed: 764
- failed: 0
- warnings: 1
- duration: 135.64 s
- pip check: PASS

## SALib runtime quality gate

Dependency: SALib==1.6.0

Targeted sensitivity result:
- 13 passed
- Ishigami Sobol first/total-order benchmark
- optional Sobol second-order normalization
- linear Morris effect recovery and ranking
- seed reproducibility
- non-finite output, model exception and zero-variance failure gates
- model evaluation remains Vida-owned/caller-controlled

## SALib promoted full regression on PC-06

- passed: 771
- failed: 0
- warnings: 1
- duration: 242.39 s
- main pip check: PASS
- isolated pandapipes pip check: PASS

## oemof-solph / HiGHS planning runtime quality gate

Dependencies:
- oemof.solph==0.6.5
- highspy==1.15.1

Targeted result:
- 15 passed
- analytical 40 MW peak-gap -> exact 40 MW build
- objective and dispatch-energy closure
- retirement-at-start behavior
- insufficient-capacity precheck
- fractional availability, storage, transfer, policy, discounting, construction delay and irregular chronology gates

Broad multi-period capacity expansion remains FOUNDATION_ONLY.

## oemof-solph promoted full regression on PC-06

- passed: 781
- failed: 0
- warnings: 1
- duration: 146.34 s

## Vida-native Pyomo/HiGHS unit commitment quality gate

Dependencies:
- Pyomo==6.10.1
- highspy==1.15.1

Targeted result:
- 15 passed including existing GridPath contract tests
- binary commitment/startup/shutdown
- minimum stable load and minimum up/down
- ramp-limited unserved-energy golden case
- spinning and load-following-down reserve headroom/shortfall
- initial minimum-down obligation
- objective component reconciliation
- startup-trajectory and regulation reserve fail-closed gates

GridPath remains an external/reference boundary and is not installed in the main Vida runtime.

## Reconciled annual oemof-solph runtime and flexibility response window

oemof-solph targeted validation:
- 21 passed
- 8 upstream FutureWarnings from oemof.solph Flow max/maximum compatibility
- full-calendar-year hourly UTC runtime
- exact peak-gap build, dispatch-energy closure, retirement, explicit availability profile
- independent annuity identity, explicit fuel/efficiency cost and fixed OPEX
- infeasible portfolio returns INFEASIBLE rather than fake unserved energy

Flexibility targeted validation:
- 9 passed
- raw reserve headroom/footroom retained
- optional reserve response window limits each resource by its own ramp capability
- response-limited reserve fails closed when ramp data is incomplete

## Flexibility response-window upgrade

Validated behavior:
- raw reserve headroom/footroom remains MW
- ramp capability remains MW/min
- optional reserve_response_minutes limits each resource before aggregation
- incomplete ramp data blocks response-limited reserve rather than treating missing data as zero
- targeted flexibility result: 9 passed

## Probabilistic ELCC / EFC quality gate

Pre-change full regression after UC/flex/oemof reconciliation:
- 798 passed
- 0 failed
- 9 warnings
- duration: 199.12 s

Capacity-credit targeted validation:
- 16 passed
- deterministic ELCC/EFC compatibility retained
- exact probabilistic one-unit FOR hand calculation
- 20 MW probabilistic ELCC
- 20 MW probabilistic EFC
- deterministic comparison remains about 70 MW on the same available-capacity chronology
- probabilistic mode requires explicit portfolios

Method boundary:
- PRASCapacityCredits.jl MIT reference
- no PRAS Julia code copied
- Vida probabilistic mode is exact independent two-state small-fleet enumeration, not sequential Monte Carlo

## Pinch runtime quality gate

Targeted result:
- 17 passed across P3 foundations + pinch runtime
- four-stream analytical heat cascade
- QHmin = 40 kW
- QCmin = 10 kW
- maximum heat recovery = 300 kW
- shifted pinch temperature = 363.15 K
- hot/cold process pinch temperatures = 373.15 K / 353.15 K
- energy balance residual closes to numerical zero

Scope remains constant sensible-heat CP only; no HEN synthesis or phase-change model.

## M&V adjusted-baseline savings calculator

Targeted result:
- 17 passed across P3 foundations + savings calculator
- adjusted baseline minus reporting-period observed savings
- positive and negative savings preserved
- zero adjusted baseline produces no fake savings percentage
- weather normalization is declared, never inferred
- verified_savings_claim_allowed remains false

## VOLL / CENS hardening

Targeted result:
- 23 passed across P3 foundation and reliability-cost hardening
- event CENS = unserved MWh x explicit VOLL
- expected interruption cost distinguishes EENS x VOLL from probability x event cost
- production-impact event value remains event-specific unless extrapolation is explicitly allowed
- price base year, confidence, data quality and provenance are carried in result metadata
- annualized expected cost is emitted only on an explicit annual basis
- zero VOLL is warned; negative VOLL and mixed currencies are rejected
- missing credible value/method remains DATA_METHOD_GAP

Broad universal VOLL maturity remains FOUNDATION_ONLY.

## Advanced exergy core

Targeted result:
- 27 passed across exergy foundation, advanced core and CoolProp runtime
- strict physical exergy uses explicit T0, p0, fluid, property backend and reference source
- state and dead-state h/s use the same CoolProp backend
- component EF = EP + EL + ED balance
- component exergy efficiency = product/fuel
- reported destruction is independently cross-checked
- system component-destruction closure uses an explicit tolerance
- advanced avoidable/unavoidable, endogenous/exogenous and exergoeconomic stages remain FOUNDATION_ONLY

## UC storage and exergoeconomic foundation

UC storage targeted result:
- 17 passed across legacy UC and storage UC runtime
- explicit charge/discharge MW and energy MWh
- chronological SOC with charge/discharge efficiency
- availability and SOC bounds
- FREE/MIN_INITIAL/EQUAL_INITIAL/FIXED terminal policy
- binary charge/discharge mode prevents simultaneous operation
- storage throughput cost reconciles to MILP objective
- storage reserve is not claimed

Exergoeconomic foundation targeted result:
- 14 passed with advanced exergy tests
- readiness only
- no cost-balance solve or invented cost correlations

## UC gap closure + TESPy turbine

Targeted UC result:
- 29 passed across base UC, storage, DC-network foundation and piecewise generation-cost tests
- storage chronology and terminal policy validated
- DC transmission schema reuses GridNetwork and remains fail-closed
- convex piecewise generation cost is executed without scalar-cost reduction

TESPy turbine:
- 13 passed with existing TESPy runtime tests
- 10 bar / 500 K to 1 bar expansion
- eta_s = 0.85
- TESPy shaft power sign validated; positive output convenience field provided
- component mass and energy balances close

## Pinch + M&V hardening

Pinch targeted result:
- 26 passed across runtime, input-hardening and P3 foundations
- duplicate stream IDs rejected
- non-finite inputs rejected
- current runtime explicitly limited to CONSTANT_SENSIBLE_CP
- shifted temperatures must remain physically positive
- stream source quality/confidence and explicit units are carried into results

M&V targeted result:
- 27 passed across P3, savings calculator and hardening tests
- non-overlapping timezone-aware baseline/reporting periods
- timestamp alignment/order/uniqueness
- duplicate adjustment/evidence guards
- finite observed/predicted/savings inputs
- adjustment units must match savings units
- uncertainty value requires declared method
- source quality/confidence retained
- verified_savings_claim_allowed remains false

## DC transmission-constrained unit commitment

Targeted UC bundle:
- 32 passed
- nodal active-power balance
- one explicit angle-reference external grid
- linear DC branch flow from GridLine reactance and nominal voltage
- explicit branch MW limits
- nodal unserved load reporting
- generator/storage bus mapping
- connected same-voltage line-network gates
- AC reactive power, voltage magnitude, losses, transformers and N-1 remain outside UC

## TESPy vapor-compression heat-pump/chiller cycle

Targeted thermal bundle:
- 24 passed
- R134a screening cycle at 3 bar evaporation / 10 bar condensation
- compressor eta_s = 0.8
- compressor power ~= 31.812 kW at 1 kg/s
- condenser heat rejection ~= 175.311 kW
- evaporator heat absorption ~= 143.499 kW
- heating COP ~= 5.5108
- cooling COP ~= 4.5108
- COP_H = COP_C + 1 for the closed energy balance
- doubling mass flow doubles power/heat and preserves COP
- generic HEAT_PUMP/CHILLER component execution remains fail-closed

