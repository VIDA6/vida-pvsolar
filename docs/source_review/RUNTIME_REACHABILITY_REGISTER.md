# Runtime Reachability Register

## Reconciled result

Static import-graph output was manually reconciled against explicit runtime call-sites. Package-level imports were under-counted by the first graph pass; those false positives are corrected here.

| Classification | Modules |
|---|---:|
| LIVE_REACHABLE | 80 |
| TEST_ONLY | 28 |
| CLI_ONLY | 3 |
| REFERENCE_ONLY | 0 |
| ORPHANED | 0 |
| DEAD_CODE_CANDIDATE | 1 |

- REST endpoint rows: 99.
- MCP tools: 53 / 53 callable.
- Manual false-positive corrections: 24 modules.
- Remaining DEAD_CODE_CANDIDATE: app.services.postgres_common only.

## Remaining dead-code candidate

app.services.postgres_common is a compatibility shim around canonical app.postgres. No call-site was found in app, tests, scripts, or docs. It is not deleted. Safe removal requires deprecation review, packaged-release search, historical plugin/client search, and a clean regression.

## Manually confirmed live modules

| Module | Runtime evidence |
|---|---|
| app.adapters | Package imported as parent of live app.adapters.ocr. |
| app.adapters.ocr | Imported by live bill_analysis OCR configuration path. |
| app.services.bess | Imported/called by MCP bess_sizing. |
| app.services.bill_analysis | Imported/called by REST bill analysis/status routes. |
| app.services.bill_common | Imported by live bill_storage and consumption_history. |
| app.services.bill_storage | Imported/called by REST bill persistence/read/correction routes. |
| app.services.catalog_search | Imported/called by catalog REST and MCP tools. |
| app.services.design_qa | Imported/called by MCP validate_pv_design. |
| app.services.earth_engine | Imported/called by REST/MCP Earth Engine status/init. |
| app.services.gis | Imported/called by MCP GIS tools and site API. |
| app.services.google_solar | Imported/called by REST/MCP Google Solar tools. |
| app.services.integration_service | Imported/called by integration REST ingress/conversion. |
| app.services.integration_storage | Imported/called by integration REST and MCP inbox/detail/draft. |
| app.services.market_daily | Imported/called by market REST and MCP report/update orchestration. |
| app.services.market_storage | Imported/called by market REST and MCP read paths. |
| app.services.pv_finance | Imported/called by MCP and workflow finance. |
| app.services.pv_sizing | Imported/called by MCP system sizing. |
| app.services.pv_yield | Imported/called by MCP and workflow yield. |
| app.services.pvgis | Imported/called by MCP PVGIS resource. |
| app.services.pvsyst_catalog | Imported/called by MCP PVsyst catalog preparation. |
| app.services.site_intelligence | Imported/called by site REST and MCP. |
| app.services.solar_resource | Imported/called by site API/site intelligence resource path. |
| app.services.sqlite_common | Imported by live persistence services. |
| app.services.telemetry | Imported/called by REST and MCP telemetry normalization. |

## Module register

| Module | Classification | Channels | Tests | Scripts |
|---|---|---|---:|---:|
| app | LIVE_REACHABLE | MCP_GRAPH, STARTUP_GRAPH, CLI_REFERENCE, TEST | 16 | 6 |
| app.adapters | LIVE_REACHABLE | MANUAL_RUNTIME_EVIDENCE | 0 | 0 |
| app.adapters.ocr | LIVE_REACHABLE | MANUAL_RUNTIME_EVIDENCE | 0 | 0 |
| app.adapters.pdf_text | TEST_ONLY | TEST | 1 | 0 |
| app.auth | LIVE_REACHABLE | MCP_GRAPH, STARTUP_GRAPH, TEST | 2 | 0 |
| app.build_info | LIVE_REACHABLE | MCP_GRAPH, STARTUP_GRAPH, TEST | 1 | 0 |
| app.catalog_api | LIVE_REACHABLE | REST, STARTUP_GRAPH | 0 | 0 |
| app.config | LIVE_REACHABLE | MCP_GRAPH, STARTUP_GRAPH, TEST | 4 | 0 |
| app.engineering_models | LIVE_REACHABLE | MCP_GRAPH, STARTUP_GRAPH, TEST | 2 | 0 |
| app.integration_api | LIVE_REACHABLE | REST, STARTUP_GRAPH, INTEGRATION | 0 | 0 |
| app.main | LIVE_REACHABLE | REST, STARTUP_GRAPH, TEST | 14 | 0 |
| app.market_api | LIVE_REACHABLE | REST, STARTUP_GRAPH | 0 | 0 |
| app.mcp_server | LIVE_REACHABLE | MCP_GRAPH, STARTUP_GRAPH, TEST | 2 | 0 |
| app.pars_tida_api | LIVE_REACHABLE | STARTUP_GRAPH, INTEGRATION | 0 | 0 |
| app.persistence | LIVE_REACHABLE | MCP_GRAPH, STARTUP_GRAPH | 0 | 0 |
| app.platform | TEST_ONLY | TEST | 1 | 0 |
| app.platform.analytics | LIVE_REACHABLE | MCP_GRAPH, STARTUP_GRAPH, CLI_REFERENCE, TEST | 1 | 1 |
| app.platform.bills | LIVE_REACHABLE | STARTUP_GRAPH, TEST | 4 | 0 |
| app.platform.bos | TEST_ONLY | TEST | 1 | 0 |
| app.platform.capabilities | LIVE_REACHABLE | MCP_GRAPH, STARTUP_GRAPH, CLI_REFERENCE, TEST | 7 | 3 |
| app.platform.catalog_search | LIVE_REACHABLE | MCP_GRAPH, STARTUP_GRAPH, TEST | 3 | 0 |
| app.platform.compatibility | LIVE_REACHABLE | STARTUP_GRAPH, TEST | 5 | 0 |
| app.platform.constraints | LIVE_REACHABLE | STARTUP_GRAPH, TEST | 1 | 0 |
| app.platform.crm | TEST_ONLY | TEST | 1 | 0 |
| app.platform.datasheets | TEST_ONLY | TEST | 4 | 0 |
| app.platform.document_intelligence | LIVE_REACHABLE | STARTUP_GRAPH, TEST | 3 | 0 |
| app.platform.equipment | LIVE_REACHABLE | STARTUP_GRAPH, TEST | 6 | 0 |
| app.platform.evidence | LIVE_REACHABLE | MCP_GRAPH, STARTUP_GRAPH, TEST | 2 | 0 |
| app.platform.foundations | LIVE_REACHABLE | STARTUP_GRAPH, TEST | 2 | 0 |
| app.platform.gis | LIVE_REACHABLE | MCP_GRAPH, STARTUP_GRAPH, TEST | 2 | 0 |
| app.platform.graph | LIVE_REACHABLE | MCP_GRAPH, STARTUP_GRAPH, TEST | 2 | 0 |
| app.platform.integrations | LIVE_REACHABLE | MCP_GRAPH, STARTUP_GRAPH, TEST | 5 | 0 |
| app.platform.layout3d | LIVE_REACHABLE | MCP_GRAPH, STARTUP_GRAPH, TEST | 1 | 0 |
| app.platform.lifecycle_records | TEST_ONLY | TEST | 1 | 0 |
| app.platform.loads | LIVE_REACHABLE | STARTUP_GRAPH, TEST | 5 | 0 |
| app.platform.losses | LIVE_REACHABLE | STARTUP_GRAPH, TEST | 1 | 0 |
| app.platform.market | LIVE_REACHABLE | STARTUP_GRAPH, TEST | 2 | 0 |
| app.platform.maturity_catalog | CLI_ONLY | CLI_REFERENCE, TEST | 1 | 3 |
| app.platform.models | LIVE_REACHABLE | MCP_GRAPH, STARTUP_GRAPH, CLI_REFERENCE, TEST | 5 | 2 |
| app.platform.optimization | LIVE_REACHABLE | MCP_GRAPH, STARTUP_GRAPH, TEST | 1 | 0 |
| app.platform.package | LIVE_REACHABLE | MCP_GRAPH, STARTUP_GRAPH, TEST | 2 | 0 |
| app.platform.professional | TEST_ONLY | TEST | 1 | 0 |
| app.platform.pvlib_physics | LIVE_REACHABLE | STARTUP_GRAPH, TEST | 1 | 0 |
| app.platform.ray3d | LIVE_REACHABLE | STARTUP_GRAPH | 0 | 0 |
| app.platform.requirements | CLI_ONLY | CLI_REFERENCE, TEST | 2 | 2 |
| app.platform.shading3d | LIVE_REACHABLE | MCP_GRAPH, STARTUP_GRAPH | 0 | 0 |
| app.platform.simulation | LIVE_REACHABLE | MCP_GRAPH, STARTUP_GRAPH, TEST | 1 | 0 |
| app.platform.site_intelligence | LIVE_REACHABLE | MCP_GRAPH, STARTUP_GRAPH, TEST | 3 | 0 |
| app.platform.solar_geometry_3d | LIVE_REACHABLE | STARTUP_GRAPH, TEST | 1 | 0 |
| app.platform.solar_physics | LIVE_REACHABLE | STARTUP_GRAPH, CLI_REFERENCE, TEST | 1 | 1 |
| app.platform.solar_resource | LIVE_REACHABLE | STARTUP_GRAPH, TEST | 1 | 0 |
| app.platform.tracker_bifacial | LIVE_REACHABLE | MCP_GRAPH, STARTUP_GRAPH, TEST | 1 | 0 |
| app.platform.units | TEST_ONLY | TEST | 2 | 0 |
| app.platform.workflow | LIVE_REACHABLE | MCP_GRAPH, STARTUP_GRAPH, CLI_REFERENCE, TEST | 3 | 1 |
| app.platform.yield_engine | LIVE_REACHABLE | STARTUP_GRAPH | 0 | 0 |
| app.plugin_compatibility | LIVE_REACHABLE | STARTUP_GRAPH, CLI_REFERENCE, TEST | 1 | 1 |
| app.postgres | CLI_ONLY | CLI_REFERENCE | 0 | 1 |
| app.run | LIVE_REACHABLE | STARTUP_GRAPH | 0 | 0 |
| app.schemas | LIVE_REACHABLE | STARTUP_GRAPH | 0 | 0 |
| app.security | LIVE_REACHABLE | MCP_GRAPH, STARTUP_GRAPH, TEST | 2 | 0 |
| app.services | LIVE_REACHABLE | MCP_GRAPH, STARTUP_GRAPH, TEST | 18 | 0 |
| app.services.bess | LIVE_REACHABLE | MANUAL_RUNTIME_EVIDENCE | 0 | 0 |
| app.services.bill_analysis | LIVE_REACHABLE | MANUAL_RUNTIME_EVIDENCE | 0 | 0 |
| app.services.bill_common | LIVE_REACHABLE | MANUAL_RUNTIME_EVIDENCE | 0 | 0 |
| app.services.bill_ingestion | TEST_ONLY | TEST | 1 | 0 |
| app.services.bill_normalization | TEST_ONLY | TEST | 1 | 0 |
| app.services.bill_parser | TEST_ONLY | TEST | 1 | 0 |
| app.services.bill_profile_calibration | TEST_ONLY | TEST | 1 | 0 |
| app.services.bill_storage | LIVE_REACHABLE | MANUAL_RUNTIME_EVIDENCE | 0 | 0 |
| app.services.bill_validation | TEST_ONLY | TEST | 2 | 0 |
| app.services.catalog_population | TEST_ONLY | TEST | 4 | 0 |
| app.services.catalog_search | LIVE_REACHABLE | MANUAL_RUNTIME_EVIDENCE | 0 | 0 |
| app.services.compatibility_service | TEST_ONLY | TEST | 3 | 0 |
| app.services.consumption_history | TEST_ONLY | TEST | 1 | 0 |
| app.services.datasheet_pipeline | TEST_ONLY | TEST | 1 | 0 |
| app.services.design_qa | LIVE_REACHABLE | MANUAL_RUNTIME_EVIDENCE | 0 | 0 |
| app.services.earth_engine | LIVE_REACHABLE | MANUAL_RUNTIME_EVIDENCE | 0 | 0 |
| app.services.engineering_common | LIVE_REACHABLE | STARTUP_GRAPH | 0 | 0 |
| app.services.equipment_catalog | TEST_ONLY | TEST | 4 | 0 |
| app.services.equipment_ingestion | TEST_ONLY | TEST | 1 | 0 |
| app.services.forecast | TEST_ONLY | TEST | 1 | 0 |
| app.services.gis | LIVE_REACHABLE | MANUAL_RUNTIME_EVIDENCE | 0 | 0 |
| app.services.google_solar | LIVE_REACHABLE | MANUAL_RUNTIME_EVIDENCE | 0 | 0 |
| app.services.integration_security | LIVE_REACHABLE | STARTUP_GRAPH, INTEGRATION | 0 | 0 |
| app.services.integration_service | LIVE_REACHABLE | INTEGRATION, MANUAL_RUNTIME_EVIDENCE | 0 | 0 |
| app.services.integration_storage | LIVE_REACHABLE | INTEGRATION, MANUAL_RUNTIME_EVIDENCE | 0 | 0 |
| app.services.kml | TEST_ONLY | TEST | 1 | 0 |
| app.services.load_catalog | TEST_ONLY | TEST | 2 | 0 |
| app.services.load_profile | TEST_ONLY | TEST | 1 | 0 |
| app.services.market_daily | LIVE_REACHABLE | MANUAL_RUNTIME_EVIDENCE | 0 | 0 |
| app.services.market_storage | LIVE_REACHABLE | MANUAL_RUNTIME_EVIDENCE | 0 | 0 |
| app.services.master_catalog_import | TEST_ONLY | TEST | 1 | 0 |
| app.services.motor_starting | TEST_ONLY | TEST | 2 | 0 |
| app.services.postgres_common | DEAD_CODE_CANDIDATE | - | 0 | 0 |
| app.services.pv_electrical | LIVE_REACHABLE | STARTUP_GRAPH, CLI_REFERENCE | 0 | 1 |
| app.services.pv_finance | LIVE_REACHABLE | MANUAL_RUNTIME_EVIDENCE | 0 | 0 |
| app.services.pv_sizing | LIVE_REACHABLE | MANUAL_RUNTIME_EVIDENCE | 0 | 0 |
| app.services.pv_yield | LIVE_REACHABLE | MANUAL_RUNTIME_EVIDENCE | 0 | 0 |
| app.services.pvgis | LIVE_REACHABLE | MANUAL_RUNTIME_EVIDENCE | 0 | 0 |
| app.services.pvsyst | TEST_ONLY | TEST | 1 | 0 |
| app.services.pvsyst_catalog | LIVE_REACHABLE | MANUAL_RUNTIME_EVIDENCE | 0 | 0 |
| app.services.roof | TEST_ONLY | TEST | 1 | 0 |
| app.services.shading_3d | LIVE_REACHABLE | STARTUP_GRAPH, TEST | 1 | 0 |
| app.services.site_intelligence | LIVE_REACHABLE | MANUAL_RUNTIME_EVIDENCE | 0 | 0 |
| app.services.solar_resource | LIVE_REACHABLE | MANUAL_RUNTIME_EVIDENCE | 0 | 0 |
| app.services.sqlite_common | LIVE_REACHABLE | MANUAL_RUNTIME_EVIDENCE | 0 | 0 |
| app.services.tariff_extraction | TEST_ONLY | TEST | 1 | 0 |
| app.services.telemetry | LIVE_REACHABLE | MANUAL_RUNTIME_EVIDENCE | 0 | 0 |
| app.services.tracker_bifacial | LIVE_REACHABLE | MCP_GRAPH, STARTUP_GRAPH, TEST | 1 | 0 |
| app.services.tsetmc | LIVE_REACHABLE | MCP_GRAPH, STARTUP_GRAPH, TEST | 1 | 0 |
| app.shading_api | LIVE_REACHABLE | REST, STARTUP_GRAPH | 0 | 0 |
| app.site_api | LIVE_REACHABLE | REST, STARTUP_GRAPH | 0 | 0 |

## REST entry points

| Methods | Path | Module.function |
|---|---|---|
| GET | /capabilities | app.main.capabilities |
| GET,HEAD | /docs | fastapi.applications.swagger_ui_html |
| GET,HEAD | /docs/oauth2-redirect | fastapi.applications.swagger_ui_redirect |
| GET | /health | app.main.health |
| GET,HEAD | /openapi.json | fastapi.applications.openapi |
| GET | /ready | app.main.readiness |
| GET,HEAD | /redoc | fastapi.applications.redoc_html |
| POST | /v1/bifacial/infinite-sheds | app.shading_api.bifacial |
| POST | /v1/bifacial/near-shading | app.shading_api.bifacial_near_shading |
| POST | /v1/bills/analyze | app.main.bills_analyze |
| GET | /v1/bills/ocr/status | app.main.bills_ocr_status |
| POST | /v1/bills/parse | app.main.bills_parse |
| POST | /v1/bills/persist | app.main.bills_persist |
| GET | /v1/bills/status | app.main.bills_status |
| POST | /v1/bills/validate | app.main.bills_validate |
| GET | /v1/bills/{bill_id} | app.main.bills_get |
| POST | /v1/bills/{bill_id}/correct | app.main.bills_correct |
| GET | /v1/bills/{bill_id}/fields | app.main.bills_fields |
| GET | /v1/bills/{bill_id}/tariff | app.main.bills_tariff |
| GET | /v1/catalog/batteries/search | app.catalog_api.batteries_search |
| GET | /v1/catalog/batteries/{catalog_id} | app.catalog_api.battery_detail |
| POST | /v1/catalog/custom/validate | app.catalog_api.custom_validate |
| GET | /v1/catalog/health | app.catalog_api.catalog_health |
| GET | /v1/catalog/inverters/search | app.catalog_api.inverters_search |
| GET | /v1/catalog/inverters/{catalog_id} | app.catalog_api.inverter_detail |
| GET | /v1/catalog/loads/search | app.catalog_api.loads_search |
| GET | /v1/catalog/loads/taxonomy | app.catalog_api.loads_taxonomy |
| GET | /v1/catalog/loads/{catalog_id} | app.catalog_api.load_detail |
| GET | /v1/catalog/modules/search | app.catalog_api.modules_search |
| GET | /v1/catalog/modules/{catalog_id} | app.catalog_api.module_detail |
| POST | /v1/catalog/selection/pin | app.catalog_api.selection_pin |
| POST | /v1/compatibility/battery-inverter | app.main.compatibility_battery_inverter |
| POST | /v1/compatibility/module-inverter | app.main.compatibility_module_inverter |
| POST | /v1/compatibility/system | app.main.compatibility_system |
| POST | /v1/consumption/calibrate-profile | app.main.consumption_calibrate_profile |
| POST | /v1/consumption/history | app.main.consumption_history_build |
| GET | /v1/consumption/summary | app.main.consumption_summary |
| POST | /v1/earth-engine/initialize | app.main.ee_initialize |
| GET | /v1/earth-engine/status | app.main.ee_status |
| GET | /v1/equipment/resolve | app.main.equipment_resolve |
| GET | /v1/equipment/search | app.main.equipment_search |
| GET | /v1/equipment/status | app.main.equipment_status |
| POST | /v1/export/kml | app.main.export_kml |
| POST | /v1/forecast/ridge | app.main.ridge |
| POST | /v1/gis/geometry/buffer | app.site_api.geometry_buffer |
| POST | /v1/gis/geometry/metrics | app.site_api.geometry_metrics |
| POST | /v1/gis/geometry/operate | app.site_api.geometry_operate |
| POST | /v1/gis/geometry/transform | app.site_api.geometry_transform |
| POST | /v1/gis/geometry/validate | app.site_api.geometry_validate |
| POST | /v1/google-solar/building-insights | app.main.google_solar_building |
| POST | /v1/google-solar/data-layers | app.main.google_solar_layers |
| GET | /v1/google-solar/status | app.main.google_solar_status |
| POST | /v1/integrations/pars-energy/requests | app.integration_api.pars_energy_request |
| GET | /v1/integrations/requests | app.integration_api.integration_inbox |
| GET | /v1/integrations/requests/{request_id} | app.integration_api.integration_request_detail |
| POST | /v1/integrations/requests/{request_id}/convert | app.integration_api.integration_convert |
| GET | /v1/integrations/requests/{request_id}/project-draft | app.integration_api.integration_project_draft |
| POST | /v1/integrations/solarsanj/requests | app.integration_api.solarsanj_request |
| POST | /v1/layout/pack | app.main.layout_pack |
| POST | /v1/layout/project-3d | app.shading_api.layout_project_3d |
| POST | /v1/load-profile/aggregate | app.main.load_profile_aggregate |
| POST | /v1/load-profile/calibrate | app.main.load_profile_calibrate |
| POST | /v1/load-profile/generate | app.main.load_profile_generate |
| POST | /v1/load-profile/measured | app.main.load_profile_measured |
| POST | /v1/load-profile/summary | app.main.load_profile_summary |
| GET | /v1/loads/categories | app.main.loads_categories |
| GET | /v1/loads/resolve | app.main.loads_resolve |
| GET | /v1/loads/search | app.main.loads_search |
| GET | /v1/loads/status | app.main.loads_status |
| GET | /v1/market/history | app.market_api.market_history_query |
| GET | /v1/market/history/{instrument} | app.market_api.market_history_legacy |
| GET | /v1/market/instruments | app.market_api.market_instruments |
| GET | /v1/market/latest | app.market_api.market_latest |
| GET | /v1/market/providers/status | app.market_api.provider_status |
| POST | /v1/market/refresh | app.market_api.market_refresh |
| GET | /v1/market/report/latest | app.market_api.market_report_latest |
| GET | /v1/market/status | app.market_api.market_status |
| POST | /v1/market/tsetmc/fetch | app.market_api.tsetmc_fetch |
| POST | /v1/market/tsetmc/update | app.market_api.tsetmc_update |
| GET | /v1/market/watchlist | app.market_api.market_watchlist |
| POST | /v1/motor-start/aggregate | app.main.motor_start_aggregate |
| POST | /v1/motor-start/calculate | app.main.motor_start_calculate |
| POST | /v1/motor-start/compatibility | app.main.motor_start_compatibility |
| GET | /v1/plugin/context | app.main.plugin_context |
| POST | /v1/pvsyst/parse-text | app.main.parse_pvsyst |
| POST | /v1/roof/fit-plane | app.main.fit_plane |
| POST | /v1/shading/direct | app.shading_api.shading_direct |
| POST | /v1/shading/obstacle-scene | app.shading_api.shading_obstacle_scene |
| POST | /v1/shading/obstacle/extrude | app.shading_api.shading_extrude_obstacle |
| POST | /v1/shading/select-layout | app.shading_api.shading_select_layout |
| POST | /v1/shading/series | app.shading_api.shading_series |
| POST | /v1/site/intelligence | app.site_api.site_intelligence_build |
| GET | /v1/site/providers/status | app.site_api.site_providers_status |
| POST | /v1/site/suitability | app.site_api.site_suitability |
| POST | /v1/site/usable-area | app.site_api.site_usable_area |
| POST | /v1/solar-resource/query | app.site_api.solar_resource_query |
| POST | /v1/telemetry/normalize | app.main.normalize_telemetry |
| POST | /v1/tracker/bifacial | app.shading_api.tracker_bifacial_irradiance |
| POST | /v1/tracker/orientation | app.shading_api.tracker |

## MCP entry points

| Tool | Callable found |
|---|---|
| get_backend_status | YES |
| get_capabilities | YES |
| parse_pvsyst | YES |
| fit_roof_plane | YES |
| pack_pv_modules | YES |
| export_kml | YES |
| forecast_pv_ridge | YES |
| normalize_telemetry | YES |
| earth_engine_status | YES |
| earth_engine_initialize | YES |
| google_solar_status | YES |
| google_solar_building_insights | YES |
| google_solar_data_layers | YES |
| pv_system_sizing | YES |
| pv_string_sizing | YES |
| inverter_compatibility | YES |
| bess_sizing | YES |
| pvgis_solar_resource | YES |
| pv_yield_estimate | YES |
| pv_financial_model | YES |
| validate_pv_design | YES |
| design_pv_system | YES |
| simulate_pv_bess_8760 | YES |
| optimize_pv_system | YES |
| analyze_design_change | YES |
| generate_engineering_report | YES |
| review_pv_performance | YES |
| explain_design_decision | YES |
| catalog_health | YES |
| catalog_search_modules | YES |
| catalog_search_inverters | YES |
| catalog_search_batteries | YES |
| catalog_search_loads | YES |
| catalog_load_taxonomy | YES |
| catalog_pin_selection | YES |
| gis_validate_geometry | YES |
| gis_geometry_metrics | YES |
| gis_usable_area | YES |
| site_intelligence_build | YES |
| site_suitability_evaluate | YES |
| integration_inbox | YES |
| integration_request_detail | YES |
| integration_project_draft | YES |
| market_store_status | YES |
| market_latest | YES |
| market_history | YES |
| market_report_latest | YES |
| tsetmc_fetch_daily_snapshots | YES |
| pvsyst_prepare_catalog_record | YES |
| layout_project_3d | YES |
| shading_obstacle_scene_3d | YES |
| tracker_singleaxis | YES |
| bifacial_infinite_sheds | YES |

## CLI / reference scripts

| Script | Classification | Main guard |
|---|---|---|
| scripts\acceptance.py | CLI_ONLY | YES |
| scripts\apply_postgres_schema.py | CLI_ONLY | YES |
| scripts\download_repos.py | CLI_ONLY | YES |
| scripts\final_audit.py | CLI_ONLY | YES |
| scripts\generate_postgres_schema.py | CLI_ONLY | YES |
| scripts\generate_release_assets.py | CLI_ONLY | YES |
| scripts\migrate_postgres.py | CLI_ONLY | YES |
| scripts\package_release.py | CLI_ONLY | YES |
| scripts\professional_audit.py | CLI_ONLY | YES |
| scripts\verify_live_provenance.py | CLI_ONLY | YES |
| scripts\verify_oidc_metadata.py | CLI_ONLY | YES |
| scripts\verify_plugin_backend_sync.py | CLI_ONLY | YES |
| scripts\verify_postgres_schema.py | CLI_ONLY | YES |

## Background-job note

- app.market_api contains markers: scheduler. Marker presence does not prove a deployed scheduler.
- app.platform.capabilities contains markers: scheduler. Marker presence does not prove a deployed scheduler.
- app.platform.professional contains markers: schedule.. Marker presence does not prove a deployed scheduler.
- app.platform.workflow contains markers: schedule.. Marker presence does not prove a deployed scheduler.
- app.services.load_profile contains markers: schedule.. Marker presence does not prove a deployed scheduler.
- app.services.market_daily contains markers: scheduler. Marker presence does not prove a deployed scheduler.

## Safety rule

Reachability classification is not deletion authorization. No ORPHANED or DEAD_CODE_CANDIDATE item is removed during audit.
