# Vida PVSolar MCP tools

Backend version: **1.1.0-rc2**. Local release candidate only.
Official Python MCP SDK 2.2.0, Streamable HTTP `/mcp`, FastAPI lifespan-managed
session manager, configurable Host/Origin allowlists and CORS are preserved.
Original tool count: **21**. Added tools: **43**. Exact final count: **64**.

## Original backward-compatible names

- `get_backend_status`
- `get_capabilities`
- `parse_pvsyst`
- `fit_roof_plane`
- `pack_pv_modules`
- `export_kml`
- `forecast_pv_ridge`
- `normalize_telemetry`
- `earth_engine_status`
- `earth_engine_initialize`
- `google_solar_status`
- `google_solar_building_insights`
- `google_solar_data_layers`
- `pv_system_sizing`
- `pv_string_sizing`
- `inverter_compatibility`
- `bess_sizing`
- `pvgis_solar_resource`
- `pv_yield_estimate`
- `pv_financial_model`
- `validate_pv_design`

## Added operational orchestration tools

- `design_pv_system`
- `simulate_pv_bess_8760`
- `optimize_pv_system`
- `analyze_design_change`
- `generate_engineering_report`
- `review_pv_performance`
- `explain_design_decision`
- `catalog_health`
- `catalog_search_modules`
- `catalog_search_inverters`
- `catalog_search_batteries`
- `catalog_search_loads`
- `catalog_load_taxonomy`
- `catalog_pin_selection`
- `gis_validate_geometry`
- `gis_geometry_metrics`
- `gis_usable_area`
- `site_intelligence_build`
- `site_suitability_evaluate`
- `integration_inbox`
- `integration_request_detail`
- `integration_project_draft`
- `market_store_status`
- `market_latest`
- `market_history`
- `market_report_latest`
- `tsetmc_fetch_daily_snapshots`
- `pvsyst_prepare_catalog_record`
- `layout_project_3d`
- `shading_obstacle_scene_3d`
- `tracker_singleaxis`
- `bifacial_infinite_sheds`
- `get_map_bbox`
- `roof_polygon_from_points`
- `measure_polygon`
- `measure_distance`
- `coordinate_to_local_xy`
- `true_scale_layout`
- `analyze_rooftop`
- `document_analyze`
- `datasheet_extract`
- `diagram_generate`
- `engineering_pipeline_run`

## New tool contracts

- `design_pv_system`: typed catalog/project requirements, units and explicit
  evidence; bounded candidates with electrical/layout pruning. When explicit
  weather and complete component physics are supplied, the compiler consumes the
  authoritative local solar-physics AC profile rather than duplicating formulas. Summaries of
  feasible, incomplete and rejected candidates; no silent success on unknown
  hard checks. Page offset >=0, limit 1–100 (default 20).
- `simulate_pv_bess_8760`: aware constant-timestep timestamps and net AC average
  kW PV/load, optional explicit AC battery. CALENDAR_YEAR enforces the requested
  complete local calendar at the declared timestep; PARTIAL is never annualized.
  Default 24 interval rows, maximum 100/page.
- `optimize_pv_system`: <=200 supplied candidate metric records and explicit
  MIN/MAX objectives; returns Pareto IDs, no arbitrary weights. Feasibility
  supplied to this standalone tool is caller-declared, not independently audited.
- `analyze_design_change`: typed acyclic dependency graph and changed IDs;
  returns a new stale-marked graph and recalculation requirements.
- `generate_engineering_report`: same DesignRequirements/core workflow;
  default package manifest, named existing section or `JSON` for full package.
  List sections paginate up to 100 rows; unknown/empty sections are rejected.
- `review_pv_performance`: aligned measured/expected kWh intervals and explicit
  tolerance; MAE/RMSE/bias and anomalies with evidence, maximum 100/page.
- `explain_design_decision`: canonical package plus calculation ID; copies the
  register and evidence lineage, no invented explanation or new formula.
- Master Catalog MCP tools expose health, bounded module/inverter/battery/load
  search, taxonomy and revision-pinned selection without mutating catalog rows.
- GIS/Site MCP tools expose CRS-safe validation/metrics/usable-area plus
  evidence-driven site intelligence and suitability classification.
- Integration MCP tools expose only read paths for the shared SolarSanj/Pars
  Energy inbox, request detail and existing ProjectIntakeDraft. Authenticated
  webhook writes remain HTTP-only.
- Market MCP tools expose persisted status/latest/history/report reads plus a
  public TSETMC fetch that does not persist data or place orders.
- `pvsyst_prepare_catalog_record` converts PAN/OND text into a provenance-bearing
  UNVERIFIED catalog record without writing to the catalog database.

New responses are bounded to 1 MiB. Large JSON packages must be requested by
section; the standalone Python EngineeringPackage supports stable full JSON
serialization and round trips up to 16 MiB. Nothing is stored remotely by these
tools, and repeated section requests recompile deterministically. Generation
timestamps change; engineering values/input hashes do not.

## Compatibility and capability semantics

`get_capabilities` retains its original keys and adds the authoritative registry,
operational-only feature names, the five-state capability vocabulary and separate
runtime-readiness metadata. FOUNDATION_ONLY, HOST_REQUIRED,
EXTERNAL_CREDENTIAL_REQUIRED and NOT_IMPLEMENTED entries are explicitly labelled
and never included as locally operational features. Original function input signatures are frozen in
`fixtures/mcp_original_contracts.json`; all 21 have transport regression calls.
Existing voltage equality behavior remains in the old tool; the new compiler's
strict cold-Voc check is explicit in ENGINEERING_METHODS.md.

## Transport and authentication

`MCP_ALLOWED_HOSTS` defaults to loopback. `MCP_ALLOWED_ORIGINS` inherits configured
CORS origins when unset. Explicit empty origins reject browser Origin headers;
server-to-server requests without Origin retain the SDK behavior. Stateless and
stateful initialize/list/call, security rejection, lifespan and session deletion
are tested. For stateful mode use one replica/worker or sticky routing.

The original authentication contract remains: VIDA_API_TOKEN protects `/v1/*`;
`/mcp` is unauthenticated. A restricted deployment requires ingress authentication.
This local release makes no production connector URL or plugin configuration
changes. Provider readiness does not claim live connectivity. External provider
tests use mocks, not live availability.

Run `python -m pytest -q` and `python scripts/acceptance.py` locally. Refer to
[methods](ENGINEERING_METHODS.md), [security](SECURITY.md), and
[deployment documentation](DEPLOYMENT.md) for the supported boundaries.
