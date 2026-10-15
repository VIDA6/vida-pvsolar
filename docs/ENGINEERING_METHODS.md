# Engineering methods and boundaries

The deterministic services and `app/platform` calculate authoritative values.
MCP functions and package renderers only orchestrate, paginate or copy results.
All calculations are preliminary engineering assistance. No structural,
geotechnical, grid, protection, code, manufacturer or bank approval is inferred.

## Units and conventions

External quantities carry units in their field names or explicit `unit` fields.
Internal electrical values use V, A, W/kW, kWh and SI geometry. These practical
energy/power units are converted explicitly, never guessed. `units.convert`
rejects dimensional mismatch, nonfinite quantities, absolute temperatures below
zero kelvin and currency conversions. Absolute V/°C coefficients cannot be
converted to relative %/°C without the reference voltage. Fractions differ from
percentages by 100. mm² differs from m² by one million.

Azimuth is clockwise from true north (north=0°, east=90°), tilt is degrees from
horizontal. The existing PVGIS tool explicitly uses PVGIS aspect (south=0°,
east=-90°, west=90°); conversion to that adapter is caller-explicit. Module
footprint rotation is clockwise from north; it describes footprint orientation,
not a verified module surface normal. `metric` geometry requires supplied local
metre coordinates. EPSG:4326 polygons use a local UTM working projection;
latitude is limited to [-80°,84°]. Projection distortion, multi-zone sites and
input survey quality remain limitations. Roof XYZ uses east/north/up and metres.

## Electrical module, strings and MPPT

The preserved engine `pv_electrical.corrected` uses either:

`V(T) = Vref × [1 + beta_percent/100 × (T - Tref)]`, or
`V(T) = Vref + beta_V_per_C × (T - Tref)`.

Temperatures are **cell temperatures**. Both supplied temperature endpoints are
evaluated, so a positive coefficient is not silently assumed negative. Missing
Vmp coefficients are never replaced by Voc coefficients. Voltages must remain
positive and Vmp below Voc. No irradiance/current uplift, bifacial gain, tolerance
or temperature effect on current is invented. Caller-supplied Imp/Isc must
already reflect any required engineering factors.

Series voltages multiply module voltage by modules/string. Parallel current
multiplies module current by strings in the explicitly supplied limit scope.
The legacy tool allows equality at its DC-voltage ceiling, preserving its existing
contract. **The new compiler requires string Voc strictly below the ceiling**.
MPPT operating voltage bounds allow equality. Startup voltage is conservatively
checked against the minimum corrected operating Vmp; this is not a dynamic
startup model. Input, MPPT, DC power and current limits come only from supplied
specifications. DC/AC ratio is nameplate Pdc/Pac; caller-selected bounds are soft
preferences, not a universal ratio rule.

## Geometry

Plane fit is least squares `z = ax + by + c`, requiring finite, horizontally
noncollinear points. Tilt is `atan(sqrt(a²+b²))`; downslope azimuth uses (-a,-b).
Layout reuses `roof.pack_modules`: setback buffering, exclusion subtraction,
rotated rectangular grid placement and polygon containment. It is a bounded
grid heuristic, not a proof of optimal packing or a row-shadow/terrain solver.
Invalid boundaries retain the legacy `buffer(0)` repair behavior; topology may
change during repair. Exclusions must be valid polygons. The search rejects more
than two million grid positions. The compiler allows at most 5000 panels/layout.
Walkways/access zones are supplied exclusion polygons; no local safety rule is
invented. Explicit-geometry direct-beam 3D shading, single-axis tracking and bifacial
infinite-sheds calculations are implemented in their dedicated runtimes. Automatic
horizon/terrain reconstruction, diffuse-scene reconstruction and the integrated full
3D layout/shading optimizer remain foundation/deferred capabilities.

## Resistive BOS cables

For supplied resistivity rho (ohm·mm²/m), one-way length L (m), section A (mm²),
reference temperature Tref and coefficient alpha (1/°C):

`R = rho × L/A × [1 + alpha × (T - Tref)]` per conductor.

DC two-wire and resistive single-phase circuits use `drop = 2IR` and
`loss = 2I²R`. Balanced resistive three-phase circuits use `drop = sqrt(3)IR`
and `loss = 3I²R` with line-to-line voltage. Energy loss is W/1000 × supplied
constant-current operating hours. Reactance, power factor effects, thermal
equilibrium, neutral currents and fault duty are outside this model.

Ampacity can be evaluated only with explicit reference ampacity, ambient and
grouping factors, installation method and standards reference:
`Iallow = Iref × ambient_factor × grouping_factor`. No built-in ampacity table
or legal compliance conclusion exists. The result remains preliminary.

## Local solar physics and PV AC chain

When explicit weather components and complete component physics are supplied,
`app/platform/solar_physics.py` provides a deterministic PV chain with an explicit
physics-engine selector. `VIDA_SCREENING` remains the backward-compatible default;
`PVLIB` delegates solar position and POA transposition to the pinned
`pvlib==0.16.1` adapter in `app/platform/pvlib_physics.py`. Neither path infers
missing DNI/DHI/GHI or datasheet fields. Azimuth is clockwise from true north and
timestamps must be timezone-aware.

The screening engine uses the documented NOAA fractional-year approximation and
isotropic-sky POA:

`POA = DNI*cos(AOI)_+ + DHI*(1+cos(beta))/2 + GHI*albedo*(1-cos(beta))/2`.

The pvlib engine uses `get_solarposition(..., method="nrel_numpy")` and explicit
`get_total_irradiance` inputs. Transposition is selectable as `isotropic`,
`haydavies` or `perez`; the selected library version and model are returned in
the result provenance. pvlib ModelChain defaults are not silently adopted.

Cell temperature uses a caller-supported NOCT value:

`Tcell = Tamb + (NOCT - 20) * POA / 800`.

DC power uses nominal array power and the explicit relative Pmax temperature
coefficient:

`Pdc = Pnom * (POA/1000) * [1 + gamma_pmax*(Tcell-25)]`, bounded at zero.

The screening inverter converts DC with caller-supplied efficiency, respects the
rated-AC clipping ceiling, and returns zero at night. Startup/MPPT/DC-voltage
checks are evaluated only when the required values exist. An unknown electrical
limit is NOT_CHECKED rather than treated as passing.

Explicit fractional losses use a two-boundary model. Categories such as soiling,
shading, mismatch and DC wiring are routed to `PRE_INVERTER_DC`; their derated
DC power is passed through the inverter so clipping interaction is retained.
Availability, transformer/AC wiring, auxiliaries and curtailment are routed to
`POST_INVERTER_AC`. Unknown categories require an explicit boundary. Orientation,
tilt, temperature, inverter efficiency and clipping are rejected as generic loss
factors because they are already represented by the active physics chain.

This is not a claim of PVsyst/Sandia/CEC equivalence. Dedicated IAM, horizon/3D
shading, spectral, bifacial, tracker/backtracking and terrain-reflection solvers
remain outside the operational chain.

## Constant-timestep AC-bus PV/BESS simulation

Inputs are net AC PV and load **average kW over an explicit constant timestep**.
The PV profile may be caller-supplied, or may come from the authoritative local
solar-physics chain above when its required inputs are complete. The one-bank AC
coupling model explicitly includes PCS losses in charge/discharge efficiencies.
Grid connectivity and dispatch strategy are required. Missing availability means
grid is available when connected; missing import/export limits mean unlimited.
These assumptions appear in every result.

Each interval serves load from PV, charges storage with PV surplus, discharges
storage against deficit, imports residual demand, exports permitted surplus and
curtails the remainder. Critical load is served first. There is no grid charging
or simultaneous charge/discharge. Reserve is maintained except BACKUP_RESERVE
releases it during unavailable-grid intervals. ZERO_EXPORT overrides export
limit to zero. OFF_GRID_LOAD_FOLLOWING rejects a connected grid. PEAK_REDUCTION
dispatches available battery energy toward an explicit caller-supplied grid-import
target; it is not a tariff optimizer.

With timestep `dt` hours, stored energy S, capacity C, maximum SOC and applicable
minimum SOC:

`Echarge_AC <= min(Pcharge*dt, (C*SOCmax - S)/eta_charge)`;
`S_after_charge = S + Echarge_AC*eta_charge`;
`Edischarge_AC <= min(Pdischarge*dt, (S-C*SOCfloor)*eta_discharge)`;
`S_after_discharge = S_after_charge - Edischarge_AC/eta_discharge`.

Optional C-rate is a DC stored-energy rate limit in 1/h; it is converted to the
AC-side charge/discharge limits through the respective efficiencies. Battery
nominal energy, initial SOC, min/max SOC, reserve, efficiencies and power limits
are required. BMS/PCS unknown remains NOT_CHECKED; explicit false rejects a
connected simulation. A supplied true is caller evidence, not manufacturer
approval. Battery sizing remains the existing `services.bess` engine.

Every interval checks:

`PV + import + unserved = load + export + curtailment + conversion_loss + delta_S`.

All terms are interval energy in kWh after multiplying average kW by `dt` where
applicable. Unserved is unmet demand, not a physical generator. Conversion loss
includes charge and discharge losses; delta_S accounts for initial/final stored
energy. Tolerance scales with interval magnitudes; annual/period totals use stable
summation. Tests independently check interval and aggregate identities. Simulation
yield is PV available minus curtailment before BESS conversion losses. This is
PV generated at the AC bus, **not billing savings**.

Battery capacity is fixed during each simulation. Calendar/cycle/temperature
degradation, DC coupling, multiple banks, generator dispatch, tariff-optimal
control, flexible-load scheduling and electrical network studies are not
implemented. Explicit metadata does not make those models operational.

## Weather/time and reliability

Every timestamp must be aware, ordered, unique and consecutive by exactly the
declared timestep in UTC. Local DST repeats remain distinct when their offsets
differ. Missing, duplicate, out-of-order or irregular intervals fail validation;
no energy interval is silently dropped or interpolated. CALENDAR_YEAR spans local
Jan 1 midnight to next Jan 1 midnight and therefore supports both ordinary and
leap years at valid constant timesteps. PARTIAL produces period totals and is
never annualized. Monthly grouping uses the declared IANA zone. The pinned
`tzdata` dependency supplies cross-platform IANA timezone data.

Typed ResourceDataset/WeatherRecord foundations preserve missing GHI/DNI/DHI as
None. Provider/TMY fetching and arbitrary resampling remain outside the local
weather model. The local solar-physics chain consumes explicit weather components
and refuses to fabricate missing components.

Energy LPSP = unserved/total load energy. Served energy = load-unserved. Critical
coverage = 1-critical_unserved/critical_load; zero denominator is undefined
(None), not perfect reliability. Depletion events are transitions to the
applicable SOC floor. When explicit grid-availability and critical-load series are
supplied, contiguous outage events report duration, served/unserved critical
energy, minimum SOC and survival duration to the first critical-energy shortfall.
No outage probability, generic autonomy distribution or generic resilience score
is inferred.

## Yield, losses and uncertainty

The legacy yield model labels caller net yield ESTIMATED and validated PVGIS
production SIMULATED, retaining its documented conventions. The simulation-yield
adapter sums authoritative AC simulation output at the declared timestep and
labels it SIMULATED. The local solar-physics yield adapter copies the authoritative
physics result without re-running formulas and reports period/monthly energy;
annual metrics are produced only for a complete CALENDAR_YEAR. Measured
performance analytics labels MEASURED. Compiler inputs cannot mix mutually
inconsistent PV profile sources.

The generic standalone loss tree remains ordered and multiplicative:
`Eout_i = Ein_i * (1-f_i)`; duplicate categories are rejected and already-net
yield/PVGIS/AC inputs must not be processed again.

Inside the local physics chain, `staged_loss_boundary_model_v2` canonicalizes the
physical order independently of the caller's list order. PRE_INVERTER_DC factors
are applied sequentially to DC power and re-evaluated through inverter conversion
and clipping at every interval. Their waterfall reports both DC-energy loss and
AC-equivalent counterfactual loss. POST_INVERTER_AC factors then apply
multiplicatively to AC energy. Total loss is `reference AC before explicit
losses - final net AC`, so percentages from unlike boundaries are never simply
summed. Factors remain explicit supplied assumptions, not inferred physical
snow/soiling/shading/spectral models.

For explicit independent zero-mean normal relative contributors sigma_i:
`sigma_energy = P50 * sqrt(sum(sigma_i^2))`;
`P_exceedance = P50 + inverse_normal(1-exceedance) * sigma_energy`.
Negative percentile results reject model applicability. No correlated or
multi-year distribution is inferred. Monte Carlo separately samples an explicit
nonnegative uniform multiplier with 100–10000 samples and a supplied seed;
percentiles use sorted linearly interpolated sample quantiles. A reproducible
simulation is not proof of the chosen distribution or bank approval.

## Finance

The existing unlevered finance service is reused. CAPEX is year zero; operating
flows and supplied replacement/residual values occur at year end. Degradation
starts after the first operating year: `E_y = E1 × (1-d)^(y-1)`. Revenue and OPEX
escalation use the same first-year convention. NPV discounts end-year net flows;
IRR uses a stable log-rate bisection only for a single sign change. Multiple IRRs
are not asserted. Simple/discounted payback interpolate the first cumulative
crossing; later replacement costs may reverse recovery. LCOE is discounted
lifecycle cost excluding tax/financing divided by discounted energy. Zero energy
makes LCOE undefined. A single supplied replacement event is supported.

Optional simplified tax applies to positive revenue minus OPEX; absent tax
explicitly excludes those flows. This is not a jurisdictional tax model.
Single currency is retained verbatim. Rial (IRR currency) and TOMAN are not
converted. IRR **metric** is a dimensionless rate, distinct from IRR currency.
Tariff, FX, inflation, discount, EPC and tax values are never fetched or guessed.
Caller must keep nominal/real rate conventions consistent; typed future models
do not add an operational inflation/debt/FX/tax solver. LCOS is deferred.

The compiler replaces the legacy finance input's annual_generation_kwh with its
authoritative annual yield, and records the actual normalized finance inputs.
Its valuation applies the supplied constant value to all PV generated on the
stated boundary; it does not infer self-consumption savings, TOU or demand
charges. With a partial simulation it skips annual yield/finance. CAPEX is the
same supplied project value unless a caller explicitly evaluates alternatives;
no component price is inferred from the BOM.

## Constraints, compilation and optimization

Constraint records contain domain, hard/soft, severity, actual, operator, limit,
unit, source and affected component. Missing actual/limit is NOT_EVALUATED;
explicit inapplicability is NOT_APPLICABLE. A violated hard constraint makes a
candidate infeasible; a violated soft constraint preserves feasibility with a
warning. Empty or incomplete hard checks do not establish feasibility.

The compiler enumerates supplied module/inverter/string/MPPT options, respects
module/inverter locks, limits to 200 evaluated candidates and prunes electrical
or layout violations before simulation. One inverter per candidate is the
supported architecture. It reuses legacy geometry/electrical/finance, the shared simulation service and,
when explicitly supplied, the local solar-physics chain. No storage catalog
enumeration or inferred site weather is available. Truncation is explicitly PARTIAL; no global optimum is
claimed. Candidate IDs hash component revisions and configurations.

Optimization performs bounded exhaustive single/multiobjective dominance
comparisons on known feasible metrics. A candidate dominates if no objective is
worse and at least one is strictly better. There are no arbitrary weights. Ties
and Pareto tradeoffs return no selected candidate. Supported compiler rankings
are target capacity distance, NPV, LCOE, supplied CAPEX, LPSP and unserved energy.
Self-consumption ranking is available from authoritative simulation metrics when present. Tariff-optimal dispatch remains deferred because initial BESS energy and
mixed-source attribution are not inferred. ZERO_EXPORT/BACKUP/OFF_GRID intents
require corresponding explicit simulation settings. Generic metrics optimization
accepts caller-declared feasibility; it is not an independent engineering audit.

## Evidence, revisions, packages and performance

Evidence values retain source, source reference, units, revision and optional
dates. Conflicting assertions of the same source_reference are unresolved;
even different units remain a conflict without an explicit normalization/source
policy. SHA256 of canonical JSON identifies inputs and immutable revision
payloads. Frozen means immutable comparison snapshot, not approved design.
Design/as-built diffs preserve both original snapshots. Schema version 1.0 is
independent of software version; incompatible versions and duplicate JSON
fields are rejected. Automatic migrations are deferred.

KnowledgeGraph DEPENDS_ON edges point result -> input. Cycles/dangling links
are rejected. A changed upstream input marks transitive outputs stale; the
original graph remains unchanged. Current package export rejects stale nodes.
Safe recalculation currently means full workflow recomputation, not incremental
cache reuse. Trace links resolve calculations to component/evidence sources.
No graph database or persistent project service is introduced.

Packages copy authoritative results, normalized input snapshots, schedules,
QA, calculation register, evidence and topology. BOM groups topology component
quantities; BOQ only derives explicit cable lengths and remains absent if none
exist. Empty sections are omitted. No DOCX/PDF/XLSX renderer or stamped drawing
is produced. CSV escapes formula-leading string cells. Generation timestamps
are metadata; deterministic engineering results and input hashes exclude that
clock-dependent package metadata.

Observed/expected energy residuals calculate MAE, RMSE and signed bias. Explicit
tolerance defines evidence-bearing anomalies. Specific yield and PR are only
computed with supplied capacity/POA (reference irradiance 1 kW/m²). An anomaly is
not hardware fault diagnosis, failure probability or contractual acceptance.

## Validation references

Equations above define the supported mathematical methods (Ohm/Joule resistive
circuits, electrical series/parallel laws, least squares, energy conservation,
discounted cash flow, independent normal combination and Pareto dominance).
Golden cases are analytic/synthetic, not external certification. PVGIS metadata
identifies the provider's method; no Vida/PVsyst/SAM/HOMER equivalence is claimed.
No IEC/IEEE/NEC rule is applied without an explicit edition/jurisdiction/source;
study adapters remain typed foundations without solver execution.
