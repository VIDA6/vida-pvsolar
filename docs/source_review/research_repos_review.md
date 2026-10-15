# Research repository audit — Vida PVSolar

Audit date: 2026-10-02. This review covers every directory under `vida/vida-pvsolar/vida-pvsolar-full-repos`. It is based on local source, manifests, licenses, examples and Git metadata. No downloaded scripts were executed, dependencies installed, simulations run, or application files changed. The only file created by this review is this report.

## Conclusion

The collection contains eight populated source checkouts and one incomplete clone. Its strongest immediate assets are **pvlib-python** for solar physics and independent validation, **PySAM** for detailed PV/BESS/financial comparison, and **one optimization framework, preferably Pyomo or alternatively CVXPY**, for tariff-aware scheduling. SAM, PyPSA, Calliope and ResStock have useful roles but should not all become web-service dependencies.

These files are research assets, not currently integrated product capabilities. The application dependency manifest contains none of these eight packages, and the current Docker image copies `app` plus its normal dependencies rather than these source collections. The current application's own capability declarations explicitly identify several of the gaps these assets could address.

## Inventory and provenance

Paths below are relative to `vida/vida-pvsolar/vida-pvsolar-full-repos/`. File counts exclude `.git`; size includes Git objects and is rounded in MiB. Counts are the observed snapshot, not a claim that every upstream component is present.

| Repository | Source files | Total MiB | Observed local HEAD | Disposition |
|---|---:|---:|---|---|
| pvlib-python | 466 | 113.5 | `ddcc776134f56067e185302c54b15dfc5d01621e` | P1: solar physics adapter and benchmark corpus |
| pysam | 551 | 93.9 | `fa7ec34c4d0f9398db8f04a26ca0fd739be2d2ab` | P1: isolated model comparison / advanced PV and BESS adapter |
| pyomo | 3,566 | 63.7 | `170f6533fc21ca0d2aefa9dbbc0475943a2f2cdd` | P2: candidate optimization backend |
| cvxpy | 1,158 | 35.9 | `5a53ac6d5becbb63af3a6fce32a91fee6c63dbb6` | P2: alternative optimization backend |
| SAM | 4,888 | 1,366.8 | `3cd4af6142cca586ec04d8f4e11c13be6d347b88` | P2: reference cases, input schemas, equipment libraries and UI examples |
| PyPSA | 750 | 27.6 | `ae2ce7f73dea3c86502f64155af7859c213f9bf5` | P3: microgrid, network and portfolio research |
| calliope | 397 | 6.7 | `892075e808a6d60d815535ea5b190997d2464930` | P3: energy-system scenario planning |
| resstock | 3,187 | 753.8 | `dd25369f41a83a0767aefeeac0b6f8a0b0edd649` | P3: load-profile methodology and examples |
| ComStock | 0 | 197.9 | No resolvable HEAD | INCOMPLETE: reacquire or validate a separate archive before use |

P1 means strongest next integration/validation candidate; P2 means useful after a concrete feature requirement; P3 means retain as a focused research reference. These priorities do not indicate tested runtime readiness.

Total: **14,963 source files, approximately 2,032.6 MiB excluding Git metadata**. The source checkouts reflect distinct Git commits, predominantly from late September / early October 2026. They should be pinned and validated before adoption; a directory name or recent commit does not establish a stable release.

## Repository-by-repository classification

### 1. pvlib-python — solar physics and benchmark data

**Useful content:** `pvlib/modelchain.py`, `solarposition.py`, `irradiance.py`, `temperature.py`, `tracking.py`, `inverter.py`, `pvsystem.py`, `bifacial/`, `iotools/pvgis.py`, and model tests/data. This is the best match to the current deterministic but simplified solar chain.

**Concrete evidence:** `pvlib/modelchain.py:1582` defines the weather-driven model chain, requires DNI/GHI/DHI, and exposes solar position, irradiance, cell temperature, DC and AC results. `pvlib/irradiance.py:278` provides total plane-of-array irradiance. `pvlib/tracking.py:14` provides single-axis tracking. `pvlib/temperature.py:57` provides SAPM cell temperature. `pvlib/inverter.py:336` implements PVWatts inverter conversion. `pvlib/iotools/pvgis.py:46` and `:434` provide hourly and TMY readers.

**Fit to Vida:** use an optional explicit adapter feeding the existing authoritative AC profile and provenance structure; use identical weather/equipment inputs to benchmark `app/platform/solar_physics.py`. That file's lines 229–240 disclose NOAA fractional-year position, isotropic transposition, NOCT without wind correction, linear DC power and constant inverter efficiency, plus missing IAM/tracker/bifacial/near-shading features.

**Important caveat:** `modelchain.py:1604` documents automatic 20 °C air temperature and 0 m/s wind defaults when omitted. Vida should reject missing required weather or disclose these as explicit assumptions; silently accepting defaults would undermine its current evidence model. `pvsystem.py:3166` also exposes default loss factors that should not be applied on top of an already net AC profile.

**Compatibility/license:** local `pyproject.toml:12–22` requires Python >=3.11, adds pandas/SciPy/h5py/requests, and declares BSD-3-Clause. This is compatible at the declared Python-version level with Vida's Python 3.12 Docker base; dependency resolution, numerical behavior and packaging were not tested.

### 2. pysam — advanced PV, battery, tariffs and financial comparison

**Useful content:** Python interfaces to `Pvsamv1`, `Pvwattsv8`, `Battery`, `BatteryStateful`, `Singleowner`, `Cashloan`, `Utilityrate5`, `Utilityrateforecast`; helpers `BatteryTools.py`, `LoadTools.py`, `Pvsamv1Tools.py`; hybrid examples.

**Concrete evidence:** `Examples/ResidentialPVBatteryWithCustomDispatch.py:29–58` connects PV and battery models, sets a custom power schedule and reports battery-cycle/efficiency outputs. `Examples/SAMsimPVWattsCommercialExample.py:23–26` imports PV, grid, tariff and cash-flow models, with execution order at lines 61–66 and NPV output at line 74. `PySAM/BatteryTools.py:10` sizes battery models, `:161` calculates thermal parameters, and `PySAM/LoadTools.py:8` calculates monthly peaks. `PySAM/Battery.pyi:185–190` exposes calendar-degradation parameters; `:264–274` exposes dispatch/grid-charge controls.

**Fit to Vida:** independent comparison for yield and cash flows; future advanced battery degradation and tariff scheduling. Relevant current gaps are declared in `app/platform/capabilities.py:98–107`: no SAM execution/equivalence, no multiple-bank/DC-coupled dispatch, no tariff optimization, and no advanced battery degradation/LCOS. Preserve current currency, tariff, sign, AC/DC, timestep and loss boundaries when mapping inputs.

**Readiness caveat:** this is source, not an immediately usable installed runtime. `setup.py:2–6` requires staging native libraries/defaults; `:27` links `SAM_api` and `ssc`; `PySAM/PySSC.py:14–20` loads platform-specific libraries. The root `PySAM` directory has interfaces/stubs and helpers, but no observed `.pyd`, `.dll` or `.so` runtime files. Linux shared libraries were found under `docs/PySAM`, which does not establish a usable Windows installation. Use a verified package/build in an isolated worker rather than importing this checkout into production.

**Compatibility/license:** `pyproject.toml:6–19` names `NLR-PySAM`, requires Python >=3.9 and declares BSD-3-Clause; `PySAM/version.py:1` says 8.0.0. The metadata also contains an `Inactive` development classifier. Treat that as inconsistent local package metadata to resolve during version selection, not proof about current external maintenance. `pvlib-python/pyproject.toml:52` still names optional `nrel-pysam`, so distribution-name/version compatibility needs explicit checking.

### 3. pyomo — integer and constrained optimization

**Useful content:** modeling primitives, constraint/objective expressions, mixed-integer examples, persistent solver adapters, infeasibility/termination handling and optimization tests.

**Concrete evidence:** `README.md:14–31` describes LP/QP/NLP/MILP and stochastic capabilities. `pyomo/contrib/appsi/solvers/highs.py:150` contains the HiGHS interface; `:171–175` returns unavailable if the `highspy` dependency is absent; `:281` is the solve entry point. `pyproject.toml:19–22` declares BSD-3-Clause and Python >=3.10.

**Fit to Vida:** a potential backend for optimal battery size, tariff-aware dispatch, discrete equipment choices and operational constraints. Current `app/platform/simulation.py:187` explicitly says peak reduction is an import-target heuristic rather than tariff optimization. Model local prices, outages, charge/discharge efficiency, power/SOC bounds and export rules as caller-supplied assumptions.

**Caveat:** Pyomo is a modeling framework, not a ready-made solar optimizer, and a solver must be supplied and validated. Recommended over simultaneously adopting multiple frameworks if mixed discrete design and scheduling constraints are the near-term need. Timeouts, solver status, optimality gap and infeasibility must be explicit outputs; a timed-out feasible solution must not be labelled globally optimal.

### 4. cvxpy — alternative convex optimization backend

**Useful content:** convex/DCP modeling, parameterized repeated solves, solver interfaces, numerical examples and diagnostics. Suitable for an explicitly formulated convex dispatch or calibration problem.

**Concrete evidence:** `README.md:24` defines its purpose; `:61–65` explains that solvers are separate components. `cvxpy/problems/problem.py:592` is the public solve entry point. `pyproject.toml:82–97` declares solver/numerical dependencies, NumPy >=2.0, SciPy >=1.13, HiGHS >=1.14, Python >=3.11 and Apache-2.0.

**Fit to Vida:** an alternative to Pyomo for repeated tariff dispatch/calibration with a justified convex formulation. It is not necessary to introduce CVXPY, Pyomo, PyPSA and Calliope together. Choose based on the actual mathematical model and evidence requirements.

**Caveat:** existing Vida NumPy 2.3.3 meets the declared minimum, but this does not verify solver binaries, precision, or dependency compatibility. Some optional solver licenses and runtime requirements differ; only the chosen solver path should be packaged and tested.

### 5. SAM — engineering reference, equipment libraries and desktop workflows

**Useful content:** model-input UI/schema examples, sample projects, CEC module/inverter library history, loss/shading inputs and financial scenario presentation. `samples/CEC Module and Inverter Libraries/readme.md:3–5` identifies library-generation scripts and historical libraries. `samples/Python Scripts/End Use Load Profiles` offers load-data workflow references.

**Concrete evidence:** `README.md:12` explicitly places the numerical model algorithms in the separate SSC repository. `README.md:26` describes this repository as the desktop UI that sets inputs, orders modules and displays results, including 3D shading interfaces. This matters: possessing SAM's checkout does not by itself provide a complete headless engine.

**Fit to Vida:** reference/validation cases and selected metadata imports; use PySAM/SSC adapters for calculation instead of building the desktop application into the web server. Equipment records should carry source/version/date and be checked against project datasheets; they are not proof of current availability or price.

**Compatibility/license:** C++/wxWidgets desktop build with multiple external components, unlike Vida's Python service. Main license is BSD-3-Clause, but `README.md:28` and `:45–47` explicitly identify bundled Sandia stepwise/LHS libraries under LGPL. Do not treat the complete tree as having one uniform license.

### 6. PyPSA — future microgrid/network and capacity planning

**Useful content:** network components, generators, stores/storage units, nodal balance, capacity expansion, power-flow and stochastic scenarios; supplied example networks can teach schema and scenario design.

**Concrete evidence:** `README.md:48` onward describes dispatch and network-planning features. `pypsa/optimization/constraints.py:1344` defines nodal balance, `:1584` Kirchhoff voltage constraints and `:2131` storage-unit constraints. `pypsa/optimization/optimize.py:697` creates the model and `:936` solves it.

**Fit to Vida:** later microgrid/portfolio functionality, matching `app/platform/capabilities.py:97`'s current lack of generic microgrid EMS. It is broader than the current single-site, single AC battery-bank model and does not itself supply physical panel/roof/shading engineering.

**Compatibility/license:** local `pyproject.toml:30–49` requires Python >=3.11, pandas >=3.0, linopy >=0.9 and HiGHS plus several plotting/geospatial dependencies. `LICENSE:1` says MIT. Keep as a separate optional worker/research layer until the larger model is actually needed.

### 7. calliope — scenario-driven energy-system planning

**Useful content:** reusable YAML/CSV model organization, energy technologies, system costs, storage and urban/national scenario examples.

**Concrete evidence:** `README.md:32–38` describes the model/data separation, energy planning and CSV/NetCDF output. `src/calliope/model.py:262` builds and `:304` solves the model. `src/calliope/example_models/national_scale/model_config/techs.yaml:58–69` provides a battery technology with power/capacity/efficiency assumptions; the urban example's `techs.yaml:84` includes a sample area-per-kWp assumption.

**Fit to Vida:** long-term campus, multi-site or multi-energy scenario comparison; useful model organization ideas for a scenario registry. Example constants such as panel area-per-kWp are examples, not project engineering inputs.

**Compatibility/license:** `pyproject.toml:98–124` requires Python >=3.12, NumPy >=2.0, pandas >=2.1.3, Pyomo >=6.8.2 and HiGHS >=1.15; Apache-2.0. `src/calliope/_version.py:1` is 0.7.0. Adds overlap with Pyomo and broader model infrastructure; defer direct integration until a concrete multi-energy requirement exists.

### 8. resstock — residential demand profiles and building simulation methodology

**Useful content:** load-profile generation methodology, statistical building characteristics, OpenStudio/HPXML measures, reporting/output schemas and schedule samples.

**Concrete evidence:** `README.md:9–22` identifies U.S. residential building stock, OpenStudio/EnergyPlus, conditional probability distributions and buildstockbatch execution. `resources/hpxml-measures/ReportSimulationOutput/README.md:9–23` describes annual/time-series output with CSV/JSON options; `:194–231` describes output frequency and total/fuel/end-use consumption series.

**Fit to Vida:** import or adapt explicitly labelled load-profile scenarios as inputs to `SimulationInput`; reference for hourly demand and seasonal peak analysis. Calibration to the actual building, climate, occupancy and local billing is required before engineering conclusions. U.S. national assumptions are not Iranian project observations.

**Compatibility/license:** substantial Ruby/OpenStudio/EnergyPlus workflow, not a normal Python dependency. `LICENSE.md:3–9` contains custom terms, including source availability for redistribution by research entities and naming restrictions for modifications. Preserve and review that actual license rather than labelling the repository generically MIT/BSD.

### 9. ComStock — incomplete local acquisition

The directory contains only `.git` metadata and an approximately 198 MiB pack, with `shallow.lock`, no source checkout, no top-level README/license and no resolvable Git HEAD. There is nothing executable or inspectable as application source in this directory. Do not count it as an available integration or infer the license of this local acquisition.

A separate `vida/vida-pvsolar/vida-pvsolar-engineering-source-zips/NatLabRockies__ComStock.zip` exists and is a candidate for independent integrity/content review; it was not validated by this scoped audit. Its existence does not repair this incomplete checkout automatically.

## Overlap with the other source collections

All nine repository names also have matching project-name ZIPs in `vida/vida-pvsolar/vida-pvsolar-engineering-source-zips/`:

- `pvlib__pvlib-python.zip`, `NatLabRockies__pysam.zip`, `NatLabRockies__SAM.zip`
- `Pyomo__pyomo.zip`, `cvxpy__cvxpy.zip`, `PyPSA__PyPSA.zip`
- `calliope-project__calliope.zip`, `NatLabRockies__resstock.zip`, `NatLabRockies__ComStock.zip`

`pvlib-python` also appears as a ZIP in the 3D collection and as an extracted repository in `downloads/_sources/`; PyPSA also has an extracted copy under `downloads/_sources/`. These are confirmed project-name overlaps, **not verified byte-identical duplicates**. Deduplication should compare upstream identity and revision/archive content before choosing a canonical copy.

Two acquisition files are demonstrably invalid: `vida/download_research_repos.sh:1` and `vida/vida-pvsolar/download_repos.py:1` each contain only `404: Not Found`. They are failed-download responses, not working scripts, and should be excluded from any runnable-tool catalog.

## Proposed adoption sequence

1. Catalog/pin one canonical source or approved release per selected dependency, record the license and provenance, and keep downloaded repositories out of normal runtime imports.
2. Add a pvlib comparison harness around identical explicit weather/equipment inputs. Compare solar position, POA, cell temperature, DC/AC power and annual/monthly energy. Preserve the present model as an identified method until the alternate chain is validated.
3. Add an isolated PySAM comparison adapter with a verified native runtime. Establish common input/output boundaries before comparing annual energy, battery SOC/energy balance and NPV.
4. Choose one optimizer for a precisely defined tariff/dispatch use case; include solver termination, feasibility, energy balance and evidence of the input tariff. Keep infeasible/unknown status explicit.
5. Retain SAM libraries/examples, PyPSA, Calliope and ResStock as focused research references. Promote only the selected assets when there is a real product requirement and a validation case.

The review establishes source usefulness and observed limitations. It does not certify numerical correctness, complete builds, current online project status, runtime compatibility, legal suitability for a particular distribution, or engineering equivalence with SAM/PVsyst/HOMER.
