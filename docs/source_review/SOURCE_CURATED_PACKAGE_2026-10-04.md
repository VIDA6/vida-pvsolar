# Curated Useful Source Package

ZIP: D:\vida-pvsolar\artifacts\VIDA_PVSOLAR_CURATED_USEFUL_SOURCES_2026-10-04.zip
SHA-256: ef60652a2be92067bf24daf191995979748830e8c6ae4f83d41a51edd14f5e72
Selected sources: 36
Selected files: 4353
Uncompressed selected bytes: 1158536399
ZIP bytes: 215843462

## Categories

| Category | Sources | Files |
|---|---:|---:|
| 01_PV_PHYSICS_AND_SAM_VALIDATION | 4 | 1130 |
| 02_3D_SHADING_BIFACIAL | 4 | 165 |
| 03_ELECTRICAL_GRID_STUDIES | 4 | 1554 |
| 04_BESS_DEGRADATION_LCOS | 3 | 275 |
| 05_PV_ANALYTICS_COMMISSIONING | 5 | 141 |
| 06_PV_MISMATCH_ELECTRICAL_LOSS | 1 | 42 |
| 07_RESOURCE_OPTIMIZATION | 2 | 217 |
| 08_CAD_PVSYST_SKETCHUP | 7 | 626 |
| 09_PLATFORM_INFRASTRUCTURE | 4 | 152 |
| 99_REFERENCE_ONLY_LICENSE_RISK | 2 | 51 |

## Source classifications

| Source | Classification | Included files | Target |
|---|---|---:|---|
| pvlib-python | REFERENCE_VALIDATION | 53 | app/platform/pvlib_physics.py and solar physics golden tests |
| pysam | ADAPTER_VALIDATION | 24 | future app/adapters/sam_validation.py / offline validation |
| SAM | REFERENCE_VALIDATION | 336 | release validation and engineering golden comparisons |
| ssc | EXTERNAL_SOLVER_REFERENCE | 717 | future SSC adapter / SAM validation only |
| bifacial_radiance | REFERENCE_EXTERNAL_VALIDATION | 70 | Phase H/K validation harness |
| self-shadowing-analysis | REFERENCE_ONLY | 4 | geometry/shading golden cases |
| solarfactors | REFERENCE_VALIDATION | 74 | bifacial and row-shading comparison tests |
| trimesh | REFERENCE_VALIDATION | 17 | app/services/shading_3d.py and app/platform/solar_geometry_3d.py validation |
| pandapower | EXTERNAL_SOLVER_CANDIDATE | 177 | future app/adapters/pandapower.py behind grid-study interface |
| power-grid-model | EXTERNAL_SOLVER_MPL_BOUNDARY | 1018 | future app/adapters/power_grid_model.py |
| PyPSA | EXTERNAL_PLANNING_REFERENCE | 241 | future planning/optimization worker |
| simbench | REFERENCE_DATA_GOLDEN | 118 | grid-study golden datasets |
| BLAST-Lite | ADAPT_SELECTIVELY | 56 | future app/services/battery_degradation.py |
| PyBaMM | REFERENCE_EXTERNAL_SCIENTIFIC_SOLVER | 21 | offline BESS degradation benchmark |
| REopt.jl | REFERENCE_OPTIMIZATION | 198 | future microgrid/dispatch optimization architecture |
| pvanalytics | ADAPT_SELECTIVELY | 56 | future app/services/pv_data_quality.py |
| pvcaptest | ADAPT_SELECTIVELY | 9 | future app/services/capacity_test.py |
| PVDegradationTools | REFERENCE_ADAPT | 13 | future reliability/degradation analytics |
| rdtools | ADAPT_SELECTIVELY | 20 | future performance/reliability analytics |
| solar-data-tools | ADAPT_SELECTIVELY | 43 | future SCADA/performance analytics worker |
| PVMismatch | ADAPT_SELECTIVELY | 42 | future electrical mismatch layer |
| reV | REFERENCE_EXTERNAL_WORKFLOW | 102 | resource/planning batch workflows |
| reVX | REFERENCE_EXTERNAL_WORKFLOW | 115 | resource/geospatial planning |
| htmldialog-examples | INSPIRATION_ONLY | 33 | future SketchUp bridge/plugin UX |
| pvsyst_tools | REFERENCE_PROVENANCE_REVIEW | 169 | PVsyst import/export compatibility |
| ruby-api-docs | REFERENCE_ONLY | 8 | SketchUp API lookup |
| ruby-api-stubs | DEVELOPER_REFERENCE | 319 | SketchUp extension development |
| sketchup-ai-skill | INSPIRATION_ONLY | 3 | SketchUp developer guidance |
| sketchup-ruby-api-tutorials | INSPIRATION_ONLY | 79 | future SketchUp extension |
| solar-north | ADAPT_REFERENCE | 15 | SketchUp/site orientation bridge |
| cerbos | REFERENCE_EXTERNAL_AUTHZ | 118 | future external policy-engine evaluation |
| minio-py | ADAPTER_CANDIDATE | 11 | future object-storage adapter |
| sqladmin | REFERENCE_ADMIN_UI | 10 | future admin UI design reference |
| taskiq | BACKGROUND_WORKER_CANDIDATE | 13 | future background worker/scheduler boundary |
| plugin-samples-main | COMPOSITE_DUPLICATE_REFERENCE | 48 | historical/reference only |
| topo-tessellate | REFERENCE_ONLY_GPL | 3 | terrain/tessellation concept reference only |

No donor code was executed and no donor source was integrated into Vida Core while creating this package.
