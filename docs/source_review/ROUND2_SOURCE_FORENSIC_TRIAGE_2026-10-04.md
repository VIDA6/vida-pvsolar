# Vida PVSolar Round 2 Source Forensic Triage

Generated: 2026-10-04T08:09:03.503094+00:00

## Scope and provenance

- Bundle root: D:\vida-pvsolar\downloads\VIDA_PVSOLAR_ROUND2_SOURCES_2026-10-04
- Round 2 bundle manifest SHA-256: 4ed121dc30bf410766610522a25afaee41e004448ce225d7746930db6c7c9780
- No donor package, setup script, notebook or binary was executed.
- No donor source was copied into Vida Core.
- The VERIFIED manifest in this bundle is the earlier acquisition snapshot; it does not verify these six source trees as acquired items.
- Round 2 provenance is therefore anchored by ROUND2_BUNDLE_MANIFEST.md plus the actual inspected source trees.

## Final triage summary

| Source | Classification | Files | License | Vida target |
|---|---|---:|---|---|
| pysam | ADAPT_AND_INTEGRATE_FOR_VALIDATION | 551 | BSD-3-Clause | Future app/adapters/sam_validation.py or offline validation harness only. |
| solar-data-tools | ADAPT_SELECTIVELY | 400 | BSD-2-Clause | Future app/services/pv_data_quality.py or optional analytics worker. |
| pvcaptest | ADAPT_SELECTIVELY | 421 | MIT | Future app/services/capacity_test.py or offline commissioning analytics package. |
| PyBaMM | REFERENCE_OR_EXTERNAL_BESS_SOLVER | 1296 | BSD-3-Clause style | Offline/reference validation worker for future app/services/battery_degradation.py. |
| trimesh | REFERENCE_VALIDATION_ONLY | 565 | MIT | External validation harness for app/services/shading_3d.py and app/platform/solar_geometry_3d.py. |
| power-grid-model | EXTERNAL_SOLVER_LICENSE_REVIEW_REQUIRED | 1870 | MPL-2.0 | Future app/adapters/power_grid_model.py behind explicit grid-study interface. |

## pysam

- Final classification: ADAPT_AND_INTEGRATE_FOR_VALIDATION
- Useful modules/files: modules/Pvsamv1.c, modules/Pvwattsv8.c, modules/Battery.c, modules/BatteryStateful.c, tests/test_Pvsamv1Tools.py, tests/test_BatteryTools.py, tests/test_stateful.py, tests/test_dispatch_optimization.py
- Useful algorithms: SAM/SSC execution bindings for PVSAM, PVWatts, battery, dispatch and financial models.
- Useful datasets: Bundled hybrid/PV/battery/weather fixtures and resource files.
- Useful tests/golden cases: Use selected PVSAM, PVWatts and battery tests as external golden references.
- Dependency burden: Moderate-to-high due generated C extension bindings and SAM/SSC ABI coupling.
- License/provenance: BSD-3-Clause.
- Overlap with Vida: Vida already has pvlib-based PV physics, yield, battery sizing and finance. PySAM must not become a second default implementation.
- Target Vida module/boundary: Future app/adapters/sam_validation.py or offline validation harness only.
- Validation method: Pinned PySAM/SAM version; deterministic fixtures; compare Vida versus SAM with model-appropriate tolerances.

## solar-data-tools

- Final classification: ADAPT_SELECTIVELY
- Useful modules/files: solardatatools/data_handler.py, solardatatools/data_quality.py, solardatatools/daytime.py, solardatatools/time_axis_manipulation.py, solardatatools/algorithms/clipping.py, solardatatools/algorithms/soiling.py, solardatatools/algorithms/shade.py, solardatatools/algorithms/loss_factor_analysis.py
- Useful algorithms: PV time-series quality, daylight inference, time-shift correction, clipping, soiling/shade separation and loss attribution.
- Useful datasets: Small upstream examples/test data; primary value is algorithms and tests rather than catalog data.
- Useful tests/golden cases: Use upstream synthetic/time-series expected flags for clipping, quality, daylight and time-shift cases.
- Dependency burden: High for full package: scipy, pandas, scikit-learn, pvlib, cvxpy, plotting/Jupyter and optimization solvers.
- License/provenance: BSD-2-Clause with third-party license directory.
- Overlap with Vida: Vida has telemetry and PV physics but lacks this breadth of time-series data-quality analytics.
- Target Vida module/boundary: Future app/services/pv_data_quality.py or optional analytics worker.
- Validation method: Synthetic injected faults plus upstream expected flags; independent pvlib/hand checks for daylight and clipping.

## pvcaptest

- Final classification: ADAPT_SELECTIVELY
- Useful modules/files: src/captest/capdata.py, src/captest/captest.py, src/captest/filters.py, src/captest/calcparams.py, src/captest/prtest.py, src/captest/prep.py, tests/test_CapData.py, tests/test_captest.py, tests/test_filter_classes.py, tests/test_provenance.py
- Useful algorithms: PV capacity-test filtering, reporting irradiance selection, regression/prediction and PR calculations.
- Useful datasets: 45 discovered test/example datasets including PVsyst-related fixtures.
- Useful tests/golden cases: Use upstream capacity-test fixtures and provenance tests for future commissioning analytics.
- Dependency burden: Moderate/high: pandas, statsmodels, patsy, scikit-learn, bokeh, param and related stack.
- License/provenance: MIT.
- Overlap with Vida: Vida has yield/finance/QA but no complete audited capacity-test workflow.
- Target Vida module/boundary: Future app/services/capacity_test.py or offline commissioning analytics package.
- Validation method: Replicate upstream regression/filter outputs and compare with hand regression and documented test cases.

## PyBaMM

- Final classification: REFERENCE_OR_EXTERNAL_BESS_SOLVER
- Useful modules/files: packages/pybamm/src/pybamm/models/submodels/interface/sei/sei_growth.py, packages/pybamm/src/pybamm/models/full_battery_models/lithium_ion/electrode_soh.py, packages/pybamm/src/pybamm/simulation/simulation.py, packages/pybamm/tests/unit/test_models/test_full_battery_models/test_lithium_ion/test_electrode_soh.py, packages/pybamm/tests/unit/test_experiments/test_simulation_with_experiment.py
- Useful algorithms: Physics-based electrochemical simulation, SEI growth, SOH and degradation/thermal experiments.
- Useful datasets: Bundled parameter sets and model/test fixtures.
- Useful tests/golden cases: Use selected SOH/degradation experiment cases as external benchmark for future simplified Vida degradation models.
- Dependency burden: Very high relative to Vida core; large scientific solver/model/parameter surface.
- License/provenance: BSD-3-Clause-style project license; preserve subcomponent notices.
- Overlap with Vida: Vida has battery sizing/SOC foundations but no validated advanced degradation/LCOS engine.
- Target Vida module/boundary: Offline/reference validation worker for future app/services/battery_degradation.py.
- Validation method: Chemistry-specific parameter sets; compare temperature, C-rate and SOC aging cases.

## trimesh

- Final classification: REFERENCE_VALIDATION_ONLY
- Useful modules/files: trimesh/ray/ray_triangle.py, trimesh/ray/ray_util.py, trimesh/triangles.py, trimesh/creation.py, trimesh/scene/scene.py, tests/test_ray.py, tests/test_ray_upstream.py
- Useful algorithms: Mesh construction, ray-triangle intersection, transforms and robust geometry utilities.
- Useful datasets: Geometry/test fixtures for adversarial ray and mesh cases.
- Useful tests/golden cases: Use vertex/edge/duplicate-hit and batched-ray cases to validate Vida shading.
- Dependency burden: Low core dependency but optional features pull a wider ecosystem; unnecessary as a second production engine.
- License/provenance: MIT.
- Overlap with Vida: Vida already has operational bounded direct 3D shading/ray-triangle logic.
- Target Vida module/boundary: External validation harness for app/services/shading_3d.py and app/platform/solar_geometry_3d.py.
- Validation method: Cross-check deterministic ray intersections/shade fractions against trimesh without runtime dependency.

## power-grid-model

- Final classification: EXTERNAL_SOLVER_LICENSE_REVIEW_REQUIRED
- Useful modules/files: src/power_grid_model/_core/power_grid_model.py, src/power_grid_model/validation/_validation.py, tests/unit/validation/test_input_validation.py, tests/unit/test_power_grid_model.py, tests/data/short_circuit/, docs/examples/Short Circuit Example.ipynb
- Useful algorithms: Distribution power flow, short circuit, state estimation and symmetric/asymmetric grid modeling.
- Useful datasets: Extensive short-circuit, power-flow and state-estimation test datasets.
- Useful tests/golden cases: Use upstream short-circuit datasets and examples as external validation targets.
- Dependency burden: Moderate/high; Python API wraps compiled C/C++ engine and requires Python 3.12 plus NumPy 2.x.
- License/provenance: MPL-2.0; deliberate file-level provenance and external-solver boundary required.
- Overlap with Vida: Vida grid/interconnection studies remain foundation-only, so this fills a genuine gap.
- Target Vida module/boundary: Future app/adapters/power_grid_model.py behind explicit grid-study interface.
- Validation method: Pinned external solver; compare against upstream fixtures, SimBench networks and simple hand-calculated feeders.

## Integration boundary

None of these sources is approved for immediate code copy into Vida Core. Future promotion requires a separate implementation decision, license/provenance review, dependency review, golden validation and regression evidence.

## Highest-value immediate uses without integration

1. PySAM: external SAM/PVSAM/PVWatts/Battery validation.
2. power-grid-model: external short-circuit/power-flow benchmark and future adapter design.
3. PyBaMM: degradation/SOH benchmark for a future simplified BESS model.
4. trimesh: adversarial ray/mesh golden validation of Vida's existing 3D shading engine.
5. solar-data-tools: time-series quality/clipping/soiling algorithm study.
6. pvcaptest: commissioning/capacity-test methodology and fixtures.
