# PHASE A2 — Donor Source Forensic Triage

Generated: 2026-10-04T07:27:14.543493+00:00

## Safety boundary

- No donor code was executed or installed for this triage.
- No donor code is authorized to enter Vida Core from this report alone.
- Existing valid Vida implementations remain canonical; a donor is not allowed to create a second implementation merely because it is sophisticated.
- DIRECT_REUSE means use through a pinned dependency/wrapper after compatibility approval. ADAPT means an explicit adapter/worker or selectively re-derived bounded model. REFERENCE means source/test/golden evidence only.

## Final classification summary

| Donor | Final class | Primary Vida use |
|---|---|---|
| bifacial_radiance | **ADAPT** | Optional external validation adapter/harness around app/services/shading_3d.py and app/services/tracker_bifacial.py; not a replacement core. |
| pandapower | **ADAPT** | Future isolated app/adapters/pandapower.py plus typed app/platform/grid_studies.py/service boundary; preferably separate solver environment/worker. |
| simbench | **REFERENCE** | External/golden validation fixtures for the future grid-study adapter; do not copy database wholesale into Vida Core without dataset-license handling. |
| pvanalytics | **DIRECT_REUSE** | Optional wrapper in app/services/pv_data_quality.py or app/platform/analytics.py delegating to the library, with feature flags and evidence metadata. |
| BLAST-Lite | **ADAPT** | Future app/platform/battery_degradation.py contract with either selected re-derived equations or an isolated BLAST worker; never silently replace existing dispatch. |
| PVDegradationTools | **ADAPT** | Reference/adapter material for future app/platform/pv_degradation.py and advanced_weather_loss_models; select only bounded models with provenance. |
| rdtools | **DIRECT_REUSE** | Optional advanced analytics wrapper, separate from core deterministic yield; expose model/version/data-quality evidence. |
| pvlib-python | **REFERENCE** | Reference and golden-test source only for existing app/platform/pvlib_physics.py and app/services/tracker_bifacial.py. |
| solarfactors | **REFERENCE** | Reference benchmark only unless a future explicit higher-fidelity 2D row model is approved. |
| PyPSA | **ADAPT** | Future isolated optimization worker/adaptor behind typed microgrid EMS/study contracts. |
| self-shadowing-analysis | **REFERENCE** | Reference-only for edge-case ideas and possible 2D golden examples. |
| REopt.jl | **REFERENCE** | Reference/golden model for future microgrid_ems and battery_degradation design decisions. |
| reV | **REFERENCE** | Reference for future batch/resource-scale workflows and SAM comparison only. |
| reVX | **REFERENCE** | Reference only for future hybrid-statistics or transmission-cost study modules. |
| SAM | **REFERENCE** | External validation and interoperability reference for SAM/PySAM adapters and datasheet/model mapping. |
| ssc | **REFERENCE** | Reference/golden source only until legal/packaging review; future external SSC/PySAM adapter if explicitly approved. |
| PVMismatch | **ADAPT** | Future bounded app/platform/electrical_mismatch.py or isolated adapter, preserving current loss-boundary semantics. |
| htmldialog-examples | **REFERENCE** | SketchUp HtmlDialog patterns only; future UI bridge, not backend solver. |
| plugin-samples-main | **REFERENCE** | Composite copied bundle with mixed origins/licenses; never absorb wholesale. |
| pvsyst_tools | **REFERENCE** | Vida already has PAN/OND parsing. No standalone repository license was found in the local snapshot; use only as parser/fixture research. |
| ruby-api-docs | **REFERENCE** | Documentation/terms reference; no standalone repo license observed. |
| ruby-api-stubs | **REFERENCE** | MIT developer stubs; useful for IDE/static work only, not runtime implementation. |
| sketchup-ai-skill | **REFERENCE** | Community guidance/checklists, not authoritative runtime code. |
| sketchup-ruby-api-tutorials | **REFERENCE** | MIT extension tutorials; patterns only. |
| solar-north | **ADAPT** | Small MIT SketchUp north-angle/orientation adapter candidate for a future explicit SketchUp bridge. |
| topo-tessellate | **REFERENCE** | Terrain/OSM preprocessing concepts only; GPL-3.0 makes Core copying inappropriate and assumptions are 3D-print oriented. |

## 1. bifacial_radiance — ADAPT

**Repository/source:** NatLabRockies/bifacial_radiance

1. Exact useful modules/files:
   - bifacial_radiance/main.py
   - bifacial_radiance/mismatch.py
   - tests/test_bifacial_radiance.py
   - docs/tutorials/2 - Single Axis Tracking Yearly Simulation.py
2. Useful algorithms:
   - RadianceObj scene/sky/octree orchestration
   - SceneObj/AnalysisObj front/back sensor-ray analysis
   - single-axis scene generation and annual Radiance workflows
3. Useful datasets:
   - small tutorial/weather inputs and Radiance support data; no Vida production dataset should be copied automatically
4. Useful tests/golden cases:
   - tests/test_bifacial_radiance.py end-to-end fixed-tilt/tracker/scene/scan cases
5. Dependency burden: High for web-core use: pandas, scipy, pvlib, pyradiance plus a working Radiance toolchain/executables. Current Vida already has pvlib 0.16.1 and its own bounded direct 3D shading + tracker/bifacial paths.
6. License/provenance: BSD-3-Clause top-level; bundled support assets have their own notices/licenses.
7. Overlap with existing Vida: Strong overlap. Vida already implements direct 3D ray occlusion and pvlib single-axis/infinite-sheds bifacial. Do not create a second native solver.
8. Final classification: **ADAPT**
9. Target Vida module/boundary: Optional external validation adapter/harness around app/services/shading_3d.py and app/services/tracker_bifacial.py; not a replacement core.
10. Validation method: Golden flat-row and obstacle scenes: compare shade fractions/front-rear irradiance against Radiance outputs with explicit tolerance and model-boundary notes.

## 2. pandapower — ADAPT

**Repository/source:** e2nIEE/pandapower

1. Exact useful modules/files:
   - pandapower/run.py
   - pandapower/shortcircuit/calc_sc.py
   - pandapower/shortcircuit/currents.py
   - pandapower/shortcircuit/kappa.py
   - pandapower/protection/protection_devices/ocrelay.py
   - pandapower/protection/protection_devices/fuse.py
   - pandapower/test/protection/test_oc_relay.py
   - pandapower/test/protection/test_fuse.py
   - pandapower/test/loadflow/test_runpp.py
2. Useful algorithms:
   - AC/DC power flow via runpp/rundcpp
   - IEC/DIN EN 60909 short-circuit calculation
   - peak/thermal current factors
   - overcurrent relay and fuse protection checks
3. Useful datasets:
   - example/protection grids and pandapower test networks; combine with SimBench only under its dataset license
4. Useful tests/golden cases:
   - load-flow regression tests; short-circuit/protection tests; relay/fuse test grids
5. Dependency burden: Heavy and version-sensitive. Requires pandas~=2.3, scipy>=1.15, numpy>=1.26,<2.5 and networkx; optional solver/file/converter stacks are larger. Current audit environment has pandas 3.0.6, so direct co-install is not currently compatible.
6. License/provenance: BSD-3-Clause.
7. Overlap with existing Vida: Vida only has typed grid-study foundations and explicitly says no power-flow/short-circuit/protection solver. This fills a real gap rather than duplicating a valid implementation.
8. Final classification: **ADAPT**
9. Target Vida module/boundary: Future isolated app/adapters/pandapower.py plus typed app/platform/grid_studies.py/service boundary; preferably separate solver environment/worker.
10. Validation method: Start with hand-checkable 2-bus/3-bus power-flow cases; IEC 60909 reference cases; then SimBench LV/MV networks; compare protection outputs with pandapower upstream tests and documented tolerances.

## 3. simbench — REFERENCE

**Repository/source:** e2nIEE/simbench

1. Exact useful modules/files:
   - simbench/networks/simbench_code.py
   - simbench/networks/profiles.py
   - simbench/converter/csv_pp_converter.py
   - simbench/networks/1-complete_data-mixed-all-0-sw/
   - simbench/test/converter/test_network/
2. Useful algorithms:
   - SimBench code parsing/selection
   - CSV-to-pandapower conversion
   - profile application and network extraction
3. Useful datasets:
   - LV/MV/HV-style benchmark network CSVs, load/RES/storage profiles, study cases, transformer/line data
4. Useful tests/golden cases:
   - converter round-trip tests, profile tests, SimBench-code tests
5. Dependency burden: Depends on pandapower>=3.4.0 and its stack. Not suitable as an implicit core dependency.
6. License/provenance: Code under BSD-3-Clause; database under ODbL-1.0 and individual database contents under DbCL-1.0.
7. Overlap with existing Vida: No equivalent benchmark grid dataset exists in Vida. Useful primarily for external validation, not runtime calculations.
8. Final classification: **REFERENCE**
9. Target Vida module/boundary: External/golden validation fixtures for the future grid-study adapter; do not copy database wholesale into Vida Core without dataset-license handling.
10. Validation method: Use named SimBench networks as reproducible regression cases and compare solver results across adapter versions; retain source/version/license metadata for every fixture.

## 4. pvanalytics — DIRECT_REUSE

**Repository/source:** pvlib/pvanalytics

1. Exact useful modules/files:
   - pvanalytics/features/clipping.py
   - pvanalytics/features/daytime.py
   - pvanalytics/quality/irradiance.py
   - pvanalytics/quality/outliers.py
   - pvanalytics/system.py
   - pvanalytics/data/irradiance_RMIS_NREL.csv
   - pvanalytics/data/snow_data.csv
2. Useful algorithms:
   - clipping detection by levels/threshold methods
   - QCRad irradiance quality checks
   - outlier/stale-data quality checks
   - daytime inference
   - fixed-vs-tracking inference
   - snow categorization support
3. Useful datasets:
   - NREL/RMIS irradiance and weather samples, AC power examples, tracker data, snow examples
4. Useful tests/golden cases:
   - features/test_clipping.py, quality/test_irradiance.py, quality/test_outliers.py, test_system.py
5. Dependency burden: Moderate: numpy, pandas, pvlib, scipy, statsmodels. Current pvlib/numpy/scipy environment is compatible in principle; statsmodels would be new and must remain optional until dependency review.
6. License/provenance: MIT.
7. Overlap with existing Vida: Vida has basic performance_analytics and resource validation but no dedicated clipping/outlier/QCRad/snow analytics. Reuse should extend analytics rather than duplicate existing aligned-energy metrics.
8. Final classification: **DIRECT_REUSE**
9. Target Vida module/boundary: Optional wrapper in app/services/pv_data_quality.py or app/platform/analytics.py delegating to the library, with feature flags and evidence metadata.
10. Validation method: Run selected upstream tests/golden CSVs through wrapper; compare masks/labels exactly where deterministic; verify timezone/index handling and fail-closed behavior for missing data.

## 5. BLAST-Lite — ADAPT

**Repository/source:** NatLabRockies/BLAST-Lite

1. Exact useful modules/files:
   - blast/models/degradation_model.py
   - blast/models/lfp_gr_SonyMurata3Ah_2018.py
   - blast/models/nmc622_gr_DENSO50Ah_2021.py
   - blast/utils/functions.py
   - examples/application profiles/Residential PV-BESS (CA, mild).csv
   - examples/application profiles/Commercial PV-BESS (NREL).csv
2. Useful algorithms:
   - chemistry-specific calendar/cycle aging state updates
   - temperature/SOC/stress-dependent degradation
   - profile periodicization/scaling and aging simulation workflow
3. Useful datasets:
   - PV-BESS/EV/FCR application profiles and climate examples; chemistry model parameterizations
4. Useful tests/golden cases:
   - No standard automated test suite was discovered in the checked-out snapshot. Examples are not equivalent to tests.
5. Dependency burden: Core conflict: BLAST-Lite pins numpy<2.0.0 while Vida currently uses numpy 2.3.3. Also pandas/matplotlib/scipy. Direct install in the web runtime is therefore unsuitable.
6. License/provenance: BSD-3-Clause top-level plus NOTICE/data provenance terms that must be retained.
7. Overlap with existing Vida: Vida advanced_battery_degradation_lcos is NOT_IMPLEMENTED, so this addresses a real BESS gap. Existing SOC/dispatch logic should remain canonical and feed degradation as a post/iterative model.
8. Final classification: **ADAPT**
9. Target Vida module/boundary: Future app/platform/battery_degradation.py contract with either selected re-derived equations or an isolated BLAST worker; never silently replace existing dispatch.
10. Validation method: Use bundled PV-BESS profiles as scenario baselines; cross-check chemistry-specific capacity fade against published/example outputs and independent SSC/REopt trends; add monotonicity and temperature/SOC sensitivity tests.

## 6. PVDegradationTools — ADAPT

**Repository/source:** NatLabRockies/PVDegradationTools

1. Exact useful modules/files:
   - pvdeg/degradation.py
   - pvdeg/humidity.py
   - pvdeg/temperature.py
   - pvdeg/letid.py
   - pvdeg/standards.py
   - tests/test_degradation.py
   - tests/test_humidity.py
   - tests/test_letid.py
2. Useful algorithms:
   - Arrhenius and van't Hoff degradation acceleration
   - humidity/dew/diffusivity exposure models
   - module/cell temperature transforms
   - LETID kinetics
   - standards/standoff calculations
3. Useful datasets:
   - weather-year/day fixtures, PVGIS/PSM3 samples, LETID lab/outdoor datasets, spectra and standoff golden files
4. Useful tests/golden cases:
   - 19+ test modules including degradation, humidity, LETID, temperature, weather, standards, spectral and Monte Carlo cases
5. Dependency burden: High: pvlib>=0.12, scipy, dask[dataframe], dask-jobqueue, matplotlib, numba, pandas, xarray and more. Too broad for unconditional Vida Core installation.
6. License/provenance: BSD-3-Clause.
7. Overlap with existing Vida: Vida has no dedicated physical PV degradation/snow/spectral/site-specific weather-loss model. This is additive, but not required to implement current basic loss factors.
8. Final classification: **ADAPT**
9. Target Vida module/boundary: Reference/adapter material for future app/platform/pv_degradation.py and advanced_weather_loss_models; select only bounded models with provenance.
10. Validation method: Port/reuse only one model at a time and reproduce upstream fixture outputs; add unit/temperature/humidity edge cases and independent dimensional checks.

## 7. rdtools — DIRECT_REUSE

**Repository/source:** NatLabRockies/rdtools

1. Exact useful modules/files:
   - rdtools/degradation.py
   - rdtools/soiling.py
   - rdtools/normalization.py
   - rdtools/filtering.py
   - rdtools/analysis_chains.py
   - rdtools/test/degradation_test.py
   - rdtools/test/soiling_test.py
2. Useful algorithms:
   - year-on-year degradation estimation
   - OLS/classical decomposition degradation
   - SRR/CODS soiling analysis
   - PVWatts/expected-power normalization
   - availability/filtering analysis chains
3. Useful datasets:
   - test fixtures generated in conftest and analysis-chain tests; repository has limited standalone dataset files
4. Useful tests/golden cases:
   - degradation_test.py, soiling_test.py, soiling_cods_test.py, normalization tests, availability tests, analysis_chains_test.py
5. Dependency burden: Moderate/high optional analytics stack: matplotlib, numpy, pandas, statsmodels, scipy, plotly, pvlib>=0.13.1. Current pvlib 0.16.1 is compatible; visualization dependencies should not be forced into core request paths.
6. License/provenance: MIT.
7. Overlap with existing Vida: Vida performance_analytics is basic. rdtools can supply advanced long-term degradation/soiling/availability analytics without replacing existing simple metrics.
8. Final classification: **DIRECT_REUSE**
9. Target Vida module/boundary: Optional advanced analytics wrapper, separate from core deterministic yield; expose model/version/data-quality evidence.
10. Validation method: Reproduce selected upstream degradation/soiling tests, then run synthetic known-slope/known-soiling series and verify confidence intervals and missing-data behavior.

## 8. pvlib-python — REFERENCE

**Repository/source:** pvlib/pvlib-python local source snapshot

1. Exact useful modules/files:
   - pvlib/tracking.py
   - pvlib/bifacial/infinite_sheds.py
   - pvlib/bifacial/ants2d.py
   - pvlib/shading.py
   - pvlib/irradiance.py
   - tests/test_tracking.py
   - tests/bifacial/test_ants2d.py
2. Useful algorithms:
   - solar position/irradiance transposition
   - single-axis tracking/backtracking
   - infinite-sheds and ANTS 2D bifacial models
   - row shading/masking
   - spectral mismatch utilities
3. Useful datasets:
   - large upstream test datasets and model parameter fixtures
4. Useful tests/golden cases:
   - solarposition, tracking, irradiance, bifacial, shading, temperature and modelchain suites
5. Dependency burden: Already a production dependency as pvlib==0.16.1. Local source snapshot is not the canonical runtime package identity and should not be vendored.
6. License/provenance: BSD-3-Clause.
7. Overlap with existing Vida: Very high: Vida already wraps installed pvlib for solar position, tracker/backtracking and bifacial infinite-sheds.
8. Final classification: **REFERENCE**
9. Target Vida module/boundary: Reference and golden-test source only for existing app/platform/pvlib_physics.py and app/services/tracker_bifacial.py.
10. Validation method: Pin tests to the installed pvlib 0.16.1 behavior; do not validate against an unversioned local source tree as if it were the runtime wheel.

## 9. solarfactors — REFERENCE

**Repository/source:** pvlib/solarfactors local source snapshot

1. Exact useful modules/files:
   - pvfactors/engine.py
   - pvfactors/irradiance/models.py
   - pvfactors/viewfactors/calculator.py
   - pvfactors/geometry/pvarray.py
   - pvfactors/tests/test_engine.py
   - pvfactors/tests/test_viewfactors/test_calculator.py
2. Useful algorithms:
   - 2D ordered-row view factors
   - front/rear irradiance with interreflection
   - Perez/isotropic diffuse handling
   - AOI-aware view-factor calculations
3. Useful datasets:
   - minimal test fixtures; mostly synthetic geometry/time-series cases
4. Useful tests/golden cases:
   - engine, geometry, irradiance and view-factor suites including 8760 fast-mode cases
5. Dependency burden: pvlib>=0.9, matplotlib, numpy, pandas. Additional solver implementation beside current pvlib infinite-sheds.
6. License/provenance: BSD-3-Clause.
7. Overlap with existing Vida: Substantial overlap with Vida tracker_bifacial. Provides higher-fidelity 2D row interreflection but not arbitrary 3D obstacles.
8. Final classification: **REFERENCE**
9. Target Vida module/boundary: Reference benchmark only unless a future explicit higher-fidelity 2D row model is approved.
10. Validation method: Compare a small set of canonical row geometries against current pvlib infinite-sheds to quantify model delta before any adapter decision.

## 10. PyPSA — ADAPT

**Repository/source:** PyPSA local source snapshot

1. Exact useful modules/files:
   - pypsa/optimization/optimize.py
   - pypsa/optimization/constraints.py
   - pypsa/optimization/global_constraints.py
   - pypsa/network/power_flow.py
   - test/test_lopf_activity_mask.py
   - test/test_lopf_multiinvest.py
2. Useful algorithms:
   - linear optimization of generation/storage/network assets
   - storage operational constraints
   - multi-investment-period optimization
   - network power flow and post-optimization consistency
3. Useful datasets:
   - example/test networks and timeseries fixtures
4. Useful tests/golden cases:
   - optimization, storage activity, multi-investment, power-flow and IO tests
5. Dependency burden: Heavy: pandas>=3.0, linopy>=0.9, highspy, scipy, matplotlib, geopandas, networkx and related stack. Should be isolated from ordinary API runtime.
6. License/provenance: MIT.
7. Overlap with existing Vida: Vida microgrid_ems is NOT_IMPLEMENTED and existing optimization is narrower. PyPSA can serve as a study/optimization worker without replacing deterministic screening paths.
8. Final classification: **ADAPT**
9. Target Vida module/boundary: Future isolated optimization worker/adaptor behind typed microgrid EMS/study contracts.
10. Validation method: Start with tiny hand-solvable energy-balance/storage cases; verify objective and constraints; then compare with PyPSA reference networks. Keep solver status and infeasibility explicit.

## 11. self-shadowing-analysis — REFERENCE

**Repository/source:** local MIT source snapshot

1. Exact useful modules/files:
   - raytrace.py
   - solar_calc.py
   - cad_utils.py
   - output.py
2. Useful algorithms:
   - 2D projected solar-vector interval illumination
   - DXF/CSV line extraction and ray intersection on a structural cross-section
3. Useful datasets:
   - No dedicated golden dataset discovered.
4. Useful tests/golden cases:
   - No standard automated tests discovered.
5. Dependency burden: Desktop-oriented stack with numpy/pandas/matplotlib and GUI/CAD-related dependencies; geometry assumptions are 2D.
6. License/provenance: MIT.
7. Overlap with existing Vida: Vida already has a stronger bounded 3D direct-ray occlusion implementation. This source should not create a parallel shading solver.
8. Final classification: **REFERENCE**
9. Target Vida module/boundary: Reference-only for edge-case ideas and possible 2D golden examples.
10. Validation method: If concepts are reused, create independent analytic shadow cases and compare to Vida 3D ray solver; do not copy GUI/runtime stack.

## 12. REopt.jl — REFERENCE

**Repository/source:** NatLabRockies/REopt.jl

1. Exact useful modules/files:
   - src/core/energy_storage/electric_storage.jl
   - src/constraints/storage_constraints.jl
   - src/constraints/battery_degradation.jl
   - src/outagesim/backup_reliability.jl
   - src/mpc/model.jl
   - test/runtests.jl
2. Useful algorithms:
   - storage sizing/dispatch constraints
   - battery degradation constraints
   - outage/reliability simulation
   - MPC optimization structures
3. Useful datasets:
   - large test scenario/input collection and outage/storage fixtures
4. Useful tests/golden cases:
   - test/runtests.jl and scenario-specific result checks
5. Dependency burden: Separate Julia/JuMP ecosystem. Introducing Julia into the Python web runtime would create a new operational stack.
6. License/provenance: Apache-2.0 with NOTICE.
7. Overlap with existing Vida: Useful conceptual reference for microgrid EMS, outage resilience and BESS degradation; no need to duplicate the full optimizer.
8. Final classification: **REFERENCE**
9. Target Vida module/boundary: Reference/golden model for future microgrid_ems and battery_degradation design decisions.
10. Validation method: Use published/test scenario outputs as external benchmarks for small equivalent cases; do not execute in production until an explicit external-solver architecture is approved.

## 13. reV — REFERENCE

**Repository/source:** NatLabRockies/reV

1. Exact useful modules/files:
   - reV/SAM/generation.py
   - reV/SAM/SAM.py
   - reV/generation/generation.py
   - reV/supply_curve/points.py
   - tests/test_gen_pv.py
2. Useful algorithms:
   - large-scale SAM/PySAM generation orchestration
   - resource-to-generation batch processing
   - supply-curve aggregation and LCOE workflows
3. Useful datasets:
   - extensive tests/resources and generation fixtures
4. Useful tests/golden cases:
   - PV generation, supply curve, scheduled loss, economics and resource tests
5. Dependency burden: Very high: NLR-PySAM~=8.0.0, numpy>=2.4.2,<3 and broader rex/geospatial stack. Current Vida numpy is 2.3.3, so direct installation conflicts.
6. License/provenance: BSD-3-Clause.
7. Overlap with existing Vida: Vida has single-project solar-resource/yield services; reV targets large-scale resource/supply-curve workflows. Not a core replacement.
8. Final classification: **REFERENCE**
9. Target Vida module/boundary: Reference for future batch/resource-scale workflows and SAM comparison only.
10. Validation method: Use a few PV generation fixtures to cross-check SAM/PySAM results externally; no direct runtime dependency.

## 14. reVX — REFERENCE

**Repository/source:** NatLabRockies/reVX

1. Exact useful modules/files:
   - reVX/hybrid_stats/hybrid_stats.py
   - reVX/hybrid_stats/temporal_agg.py
   - reVX/exclusions/base.py
   - reVX/least_cost_xmission/least_cost_paths.py
   - tests/
2. Useful algorithms:
   - hybrid-resource correlations/stability statistics
   - temporal aggregation
   - geospatial exclusions/rasterization
   - least-cost transmission routing/cost layers
3. Useful datasets:
   - test HDF5/GeoTIFF/config fixtures and supply-curve examples
4. Useful tests/golden cases:
   - hybrid stats, exclusions, transmission-layer and geospatial tests
5. Dependency burden: Heavy geospatial/reV-oriented stack; current snapshot requires numpy>=2.4.2 and pandas>=3.0.5. Vida uses numpy 2.3.3.
6. License/provenance: BSD-3-Clause.
7. Overlap with existing Vida: Some conceptual overlap with GIS/site intelligence, but reVX is utility-scale transmission/supply-curve tooling and would duplicate/overgrow current scope.
8. Final classification: **REFERENCE**
9. Target Vida module/boundary: Reference only for future hybrid-statistics or transmission-cost study modules.
10. Validation method: If a bounded statistic is adopted, reproduce upstream test vectors independently. Do not import the reVX stack into Core.

## 15. SAM — REFERENCE

**Repository/source:** NatLabRockies/SAM

1. Exact useful modules/files:
   - api/modules/SAM_Pvsamv1.cpp
   - api/include/SAM_Pvsamv1.h
   - api/modules/SAM_Battery.cpp
   - samples/
   - test/
2. Useful algorithms:
   - SAM application/API parameter mapping and orchestration around SSC
   - PV/battery/financial configuration defaults and sample workflows
3. Useful datasets:
   - SAM sample files, defaults JSONs, weather/load examples, test result CSVs
4. Useful tests/golden cases:
   - C++/Python test harnesses and sample-result comparisons
5. Dependency burden: Large C++20 desktop/application build with wxWidgets and SSC linkage. Not a Python-library dependency.
6. License/provenance: BSD-3-Clause top-level; bundled resources may have additional notices.
7. Overlap with existing Vida: Vida already exposes SAM desktop integration capability and independent engineering models. SAM source should remain a validation/reference system, not copied implementation.
8. Final classification: **REFERENCE**
9. Target Vida module/boundary: External validation and interoperability reference for SAM/PySAM adapters and datasheet/model mapping.
10. Validation method: Compare selected Vida cases to official SAM/SSC outputs using frozen input files and explicit version metadata.

## 16. ssc — REFERENCE

**Repository/source:** NatLabRockies/ssc

1. Exact useful modules/files:
   - ssc/cmod_pvsamv1.cpp
   - ssc/cmod_battery.cpp
   - test/ssc_test/cmod_pvsamv1_test.cpp
   - test/shared_test/lib_battery_lifetime_nmc_test.cpp
   - test/shared_test/lib_battery_powerflow_test.cpp
2. Useful algorithms:
   - SSC PV performance modules
   - battery dispatch/power-flow/lifetime models
   - financial/utility-rate computational modules
3. Useful datasets:
   - test input-case headers and weather/PV/battery fixtures
4. Useful tests/golden cases:
   - extensive C++ PVWatts/PVSAM/battery stateful, lifetime and power-flow tests
5. Dependency burden: Large C++20 native build with bundled solver subprojects. Operational integration should use an approved external API/PySAM/SSC boundary, not source inclusion.
6. License/provenance: Top-level BSD-3-Clause, but bundled lpsolve and nlopt trees carry LGPL-2.1 license text; verified acquisition correctly flagged license review.
7. Overlap with existing Vida: Potential validation source for PV/BESS physics but broad overlap with SAM/PySAM and existing Vida models. Direct vendoring creates both duplicate algorithms and licensing complexity.
8. Final classification: **REFERENCE**
9. Target Vida module/boundary: Reference/golden source only until legal/packaging review; future external SSC/PySAM adapter if explicitly approved.
10. Validation method: Use upstream pvsamv1/PVWatts/battery test cases as external golden outputs; keep exact SSC version/build metadata.

## 17. PVMismatch — ADAPT

**Repository/source:** SunPower/PVMismatch

1. Exact useful modules/files:
   - pvmismatch/pvmismatch_lib/pvcell.py
   - pvmismatch/pvmismatch_lib/pvmodule.py
   - pvmismatch/pvmismatch_lib/pvstring.py
   - pvmismatch/pvmismatch_lib/pvsystem.py
   - pvmismatch/tests/test_pvcell.py
   - pvmismatch/tests/test_pvmodule.py
   - pvmismatch/tests/test_setsuns.py
2. Useful algorithms:
   - cell IV model
   - series/parallel module/string aggregation
   - bypass-diode/topology behavior
   - nonuniform irradiance mismatch propagation
3. Useful datasets:
   - Mostly synthetic test vectors; no large independent dataset discovered.
4. Useful tests/golden cases:
   - cell/module temperature/sun-setting/mismatch behavior tests
5. Dependency burden: Old/light stack: numpy, scipy, matplotlib, future; old package assumptions require Python/current-numpy compatibility testing before use.
6. License/provenance: BSD-3-Clause.
7. Overlap with existing Vida: Vida explicitly lacks a dedicated electrical mismatch model; existing loss engine only accepts explicit mismatch factors. This is a genuine gap.
8. Final classification: **ADAPT**
9. Target Vida module/boundary: Future bounded app/platform/electrical_mismatch.py or isolated adapter, preserving current loss-boundary semantics.
10. Validation method: Reproduce upstream synthetic IV/mismatch cases; add hand-checkable identical-cell and one-shaded-cell cases; verify energy-loss integration does not double-count explicit mismatch loss.

## Supplemental donor/reference trees

- htmldialog-examples: **REFERENCE** — SketchUp HtmlDialog patterns only; future UI bridge, not backend solver.
- plugin-samples-main: **REFERENCE** — Composite copied bundle with mixed origins/licenses; never absorb wholesale.
- pvsyst_tools: **REFERENCE** — Vida already has PAN/OND parsing. No standalone repository license was found in the local snapshot; use only as parser/fixture research.
- ruby-api-docs: **REFERENCE** — Documentation/terms reference; no standalone repo license observed.
- ruby-api-stubs: **REFERENCE** — MIT developer stubs; useful for IDE/static work only, not runtime implementation.
- sketchup-ai-skill: **REFERENCE** — Community guidance/checklists, not authoritative runtime code.
- sketchup-ruby-api-tutorials: **REFERENCE** — MIT extension tutorials; patterns only.
- solar-north: **ADAPT** — Small MIT SketchUp north-angle/orientation adapter candidate for a future explicit SketchUp bridge.
- topo-tessellate: **REFERENCE** — Terrain/OSM preprocessing concepts only; GPL-3.0 makes Core copying inappropriate and assumptions are 3D-print oriented.

## Classification drift resolved

- pandapower: verified acquisition said EXTERNAL_SOLVER; canonical A2 class is ADAPT because integration must be an explicit isolated solver adapter, not a Core copy.
- pvanalytics: canonical A2 class is DIRECT_REUSE through an optional pinned dependency/wrapper; no algorithm vendoring.
- simbench: canonical A2 class is REFERENCE because the dataset has ODbL/DbCL obligations and is best used as external golden data.
- reVX: canonical A2 class is REFERENCE; its heavy utility-scale geospatial/transmission stack and numpy>=2.4.2 requirement do not justify integration into current Core.
- ssc: canonical A2 class is REFERENCE with mandatory license review because bundled LGPL solver components make source vendoring inappropriate.
- PVMismatch: canonical A2 class is ADAPT because Vida has a real electrical-mismatch gap, but the old package stack requires compatibility work.

## Evidence-path integrity
- Missing declared evidence paths: 0.
