# Vida PVSolar consolidated local RC acceptance (1.1.0-rc2)

Target version: **1.1.0-rc2**. Local release gate: **PASS**. Deployment validation gate: **NOT_EXECUTED**.

## Repository state

- Branch: `vida-v1.1.0-rc2-hardening`
- Git status: `M  app/integration_api.py
M  app/mcp_server.py
AM app/pars_tida_api.py
A  docs/3D_PV_LAYOUT_ENGINE_RESEARCH.md
 M release/ACCEPTANCE_REPORT.md
 M release/FINAL_AUDIT.json
 M release/FINAL_AUDIT.md
 M release/acceptance.json
 M release/manifest.json
 M release/source-checksums.sha256
 M release/test-results.xml
A  scripts/download_repos.py
M  scripts/download_research_repos.sh
A  tests/test_pars_tida_integration.py`
- Python: `3.12.10 (tags/v3.12.10:0cc8128, Apr  8 2025, 12:21:36) [MSC v.1943 64 bit (AMD64)]`

The supplied consolidated package is Route-A-authoritative. Route B/C are donor/reference trees and are not runtime import paths.

## Consolidation decisions

- Route A compiler, evidence/provenance, dependency graph, optimization and EngineeringPackage remain authoritative.
- Local screening solar physics was implemented in Route A because the named Route-B `solar_physics.py` is absent from the supplied donor tree.
- Donor `compare_design_variants` and `audit_pv_design` were not exposed because they duplicate authoritative optimization/QA behavior rather than add distinct engineering capability.

## MCP

Static authoritative surface: **49 tools**, including **21/21 legacy tools**.
Names: `get_backend_status, get_capabilities, parse_pvsyst, fit_roof_plane, pack_pv_modules, export_kml, forecast_pv_ridge, normalize_telemetry, earth_engine_status, earth_engine_initialize, google_solar_status, google_solar_building_insights, google_solar_data_layers, pv_system_sizing, pv_string_sizing, inverter_compatibility, bess_sizing, pvgis_solar_resource, pv_yield_estimate, pv_financial_model, validate_pv_design, design_pv_system, simulate_pv_bess_8760, optimize_pv_system, analyze_design_change, generate_engineering_report, review_pv_performance, explain_design_decision, catalog_health, catalog_search_modules, catalog_search_inverters, catalog_search_batteries, catalog_search_loads, catalog_load_taxonomy, catalog_pin_selection, gis_validate_geometry, gis_geometry_metrics, gis_usable_area, site_intelligence_build, site_suitability_evaluate, integration_inbox, integration_request_detail, integration_project_draft, market_store_status, market_latest, market_history, market_report_latest, tsetmc_fetch_daily_snapshots, pvsyst_prepare_catalog_record`

## Engineering additions/hardening

- Screening solar position -> isotropic POA -> NOCT temperature -> temperature-corrected DC -> clipped constant-efficiency inverter AC, with explicit missing-input boundaries.
- Constant-timestep PV/load/BESS/grid simulation with 8760/8784 support, strict timestamps, energy conservation, peak reduction, explicit outage resilience and no silent resampling.
- BESS sizing/connection evidence separated from dispatch; DC-coupled/multiple-bank claims remain unavailable.
- Canonical package consumes authoritative physics/simulation/yield/finance outputs; no report-side engineering formulas.
- Registry/matrix semantic tests prevent deferred foundations from becoming operational by documentation drift.

## Feature status

- IMPLEMENTED: **64**
- FOUNDATION_ONLY: **26**
- NOT_IMPLEMENTED: **8**

## Gates

| Gate | Status | Evidence / reason |
|---|---|---|
| release_assets | PASS | Generated registry documentation: 98 domain features, 317 numbered items, 145 master-engineering items, 256 professional-maturity items, 49 tools  |
| runtime_environment | PASS |  |
| full_pytest | PASS | 470 passed, 1 warning in 112.63s (0:01:52) |
| core_pytest | PASS | 50 executed tests support core_pytest |
| solar_physics | PASS | 12 executed tests support solar_physics |
| electrical_design | PASS | 5 executed tests support electrical_design |
| simulation_8760_8784_energy_balance | PASS | 13 executed tests support simulation_8760_8784_energy_balance |
| bess_dispatch | PASS | 4 executed tests support bess_dispatch |
| reliability | PASS | 4 executed tests support reliability |
| loss_engine | PASS | 2 executed tests support loss_engine |
| finance_regression | PASS | 3 executed tests support finance_regression |
| optimization_constraints | PASS | 4 executed tests support optimization_constraints |
| compiler_qa_package | PASS | 3 executed tests support compiler_qa_package |
| evidence_provenance | PASS | 3 executed tests support evidence_provenance |
| dependency_invalidation | PASS | 2 executed tests support dependency_invalidation |
| engineering_package_consistency | PASS | 2 executed tests support engineering_package_consistency |
| golden_tests | PASS | 15 executed tests support golden_tests |
| e2e_tests | PASS | 11 executed tests support e2e_tests |
| feature_semantics | PASS | 10 executed tests support feature_semantics |
| security_tests | PASS | 16 executed tests support security_tests |
| legacy_contract_static_test | PASS | 1 executed tests support legacy_contract_static_test |
| deployment_config_tests | PASS | 13 executed tests support deployment_config_tests |
| professional_maturity_workflows | PASS | 34 executed tests support professional_maturity_workflows |
| engineering_lifecycle_records | PASS | 6 executed tests support engineering_lifecycle_records |
| maturity_catalog_completeness | PASS | 2 executed tests support maturity_catalog_completeness |
| compileall | PASS |  |
| pip_check | PASS | No broken requirements found.  |
| git_diff_check | PASS | warning: in the working copy of 'release/ACCEPTANCE_REPORT.md', LF will be replaced by CRLF the next time Git touches it  |
| mcp_static_contract | PASS | AST tool surface + frozen 21 legacy input signatures |
| local_http_mcp_smoke | PASS |  |
| representative_mcp_calls | PASS | 14/14 representative MCP calls passed |
| version_sync | PASS | active version synchronized to 1.1.0-rc2 with no stale prior-candidate references |
| render_readiness | PASS | Render/Docker source configuration is structurally ready; deployment itself not performed |
| professional_audit | PASS | {   "software_version": "1.1.0-rc2",   "status": "PASS",   "principle": "Every IMPLEMENTED capability carries a burden of proof.",   "findings": [     {       "check": "master_145_complete",       "status": "PASS",       "detail": "exact IDs 1..145"     },     {       "check": "professional_256_complete",       "status": "PASS",       "detail": "exact IDs 1..256"     },     {       "check": "implemented_burden_of_proof",       "status": "PASS",       "detail": {         "missing_proof": []       |
| final_release_audit | PASS | {   "software_version": "1.1.0-rc2",   "status": "PASS",   "audits": {     "code_audit": "PASS",     "formula_audit": "PASS",     "test_audit": "PASS",     "cross_discipline_audit": "PASS",     "red_team_audit": "PASS"   } }  |
| docker_build | NOT_EXECUTED | Docker daemon unavailable: failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine; check if the path is correct and if the daemon is running: open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified. |
| container_health | NOT_EXECUTED | Docker daemon unavailable: failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine; check if the path is correct and if the daemon is running: open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified. |
| container_mcp | NOT_EXECUTED | Docker daemon unavailable: failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine; check if the path is correct and if the daemon is running: open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified. |

Docker and MCP transport are never reported PASS when their required local runtime is absent. Host `pip check` failures caused by unrelated preinstalled packages remain failures of this environment, not silently converted to project success.

## Remaining critical boundaries

AOI/IAM, anisotropic diffuse, horizon/3D shading, bifacial, tracker/backtracking, DC-coupled or multiple-bank storage, tariff-optimal EMS, electrochemical degradation/LCOS, structural approval, power-flow/short-circuit/protection/harmonics/grounding/lightning approval and automated datasheet OCR remain FOUNDATION_ONLY or NOT_IMPLEMENTED according to the registry.

No push, merge to main, Render deployment, production plugin change, production MCP URL change or production credential mutation was performed. No final `1.1.0` promotion is performed by this local audit.
