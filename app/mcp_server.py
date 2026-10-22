from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from mcp.server import MCPServer
from mcp.server.auth.settings import AuthSettings
from mcp.server.transport_security import TransportSecuritySettings

from . import __version__
from .build_info import current_build_info
from .config import settings
from .auth import MCPHTTPAuthorizationMiddleware, MCPToolScopeMiddleware, OIDCTokenVerifier, SCOPE_MCP_READ
from .persistence import persistence_status_payload
from .security import security_status
from .platform.capabilities import (
    ADDED_TOOLS,
    CAPABILITY_STATUSES,
    ORIGINAL_TOOLS,
    operational,
    registry,
)
from .platform.models import DesignRequirements, SimulationInput
from .platform.catalog_search import (
    BatterySearchRequest,
    CatalogSelectionRequest,
    InverterSearchRequest,
    LoadSearchRequest,
    ModuleSearchRequest,
)
from .platform.gis import (
    DistanceMeasureRequest, GeometryValidationRequest, LocalXYRequest, MapBBoxRequest,
    RoofPolygonRequest, TrueScaleLayoutRequest, UsableAreaRequest,
)
from .platform.api_surface import DatasheetExtractRequest, DiagramGenerateRequest, DocumentAnalyzeRequest
from .platform.engineering_pipeline import UnifiedEngineeringPipelineRequest
from .platform.rooftop import RooftopStudyRequest
from .platform.integrations import IntegrationSource, RequestStatus
from .platform.site_intelligence import SiteIntelligenceRequest, SiteSuitabilityRequest
from .platform.layout3d import Layout3DProjectionRequest, project_layout_to_plane
from .services.cloud_3d_pipeline import run_cloud_3d_pipeline as _run_cloud_3d_pipeline
from .platform.shading3d import (
    FoundationSceneShadingRequest,
    evaluate_foundation_scene_shading,
)
from .platform.tracker_bifacial import (
    BifacialIrradianceInput,
    SingleAxisTrackerInput,
)
from .services.tracker_bifacial import (
    bifacial_infinite_sheds as calculate_bifacial_infinite_sheds,
    single_axis_tracker,
)
from .platform.optimization import OptimizationInput, optimize
from .platform.graph import KnowledgeGraph
from .platform.package import EngineeringPackage
from .platform.analytics import PerformanceInput, performance
from .platform.workflow import compile_design
from .platform.simulation import simulate
from .platform.evidence import canonical_json
from .engineering_models import (
    BessSizingInput,
    DesignValidationInput,
    FinancialInput,
    InverterCompatibilityInput,
    PVGISInput,
    StringSizingInput,
    SystemSizingInput,
    YieldInput,
)
from .services import (
    api_surface,
    bess,
    catalog_search,
    design_qa,
    earth_engine,
    forecast,
    google_solar,
    gis,
    integration_storage,
    kml,
    market_daily,
    market_storage,
    pv_electrical,
    pv_finance,
    pv_sizing,
    pv_yield,
    pvgis,
    pvsyst,
    pvsyst_catalog,
    roof,
    rooftop_intelligence,
    site_intelligence,
    telemetry,
)
from .services.cloud_3d_export import layout_to_obj
from .services.tsetmc import TSETMCProvider
from .services.engineering_pipeline import run_engineering_pipeline as run_unified_engineering_pipeline


_mcp_token_verifier: OIDCTokenVerifier | None = None


def _build_mcp_server() -> MCPServer:
    global _mcp_token_verifier
    middleware = [MCPToolScopeMiddleware()]
    if settings.auth_mode != "oidc":
        _mcp_token_verifier = None
        return MCPServer("vida-pvsolar", middleware=middleware)

    auth = AuthSettings(
        issuer_url=settings.oidc_issuer,
        resource_server_url=settings.mcp_resource_url,
        required_scopes=[SCOPE_MCP_READ],
        validate_token_resource=True,
    )
    _mcp_token_verifier = OIDCTokenVerifier(
        settings,
        audience=settings.mcp_resource_url,
        resource=settings.mcp_resource_url,
    )
    return MCPServer(
        "vida-pvsolar",
        token_verifier=_mcp_token_verifier,
        auth=auth,
        middleware=middleware,
    )


mcp = _build_mcp_server()


PVSYST_DESKTOP_INTEGRATION = {
    "name": "PVsyst 8.1.4",
    "target_version": "8.1.4",
    "integration_mode": "host-assisted-desktop",
    "capability_status": "HOST_REQUIRED",
    "app_selector_uri": "plugin://computer-use@openai-bundled?app=%7B6D809377-6AF0-444B-8957-A3773F02200E%7D%5CPVsyst8.1.4%5CPVsyst.exe",
    "backend_native_execution": False,
    "state": "HOST_CAPABILITY_REQUIRED",
    "supported_host_paths": ["computer-use", "remote-desktop-commander"],
    "note": "The cloud MCP exposes the engineering workflow and routing metadata. Native PVsyst execution is only valid when an authorized host can actually inspect and operate the installed desktop application.",
}


SKETCHUP_DESKTOP_INTEGRATION = {
    "name": "SketchUp 2026",
    "target_version": "2026",
    "integration_mode": "host-assisted-desktop",
    "capability_status": "HOST_REQUIRED",
    "executable_path": r"C:\\Program Files\\SketchUp\\SketchUp 2026\\SketchUp\\SketchUp.exe",
    "backend_native_execution": False,
    "state": "HOST_CAPABILITY_REQUIRED",
    "supported_host_paths": ["computer-use", "remote-desktop-commander"],
    "verified_on_host": "PC-06",
    "note": "The cloud MCP exposes SketchUp workflow and routing metadata. Native SketchUp execution is only valid when an authorized desktop host can inspect and operate the installed application.",
}


SAM_DESKTOP_INTEGRATION = {
    "name": "NREL SAM 2026.7.3",
    "target_version": "2026.7.3",
    "integration_mode": "host-assisted-desktop",
    "capability_status": "HOST_REQUIRED",
    "executable_path": r"C:\\SAM\\2026.7.3\\x64\\sam.exe",
    "backend_native_execution": False,
    "state": "HOST_CAPABILITY_REQUIRED",
    "supported_host_paths": ["computer-use", "remote-desktop-commander"],
    "verified_on_host": "PC-06",
    "engineering_scope": ["PV", "battery", "hybrid", "financial", "resource", "losses", "parametric", "sensitivity"],
    "note": "The cloud MCP exposes SAM workflow and routing metadata. Native NREL SAM execution is only valid when an authorized desktop host can inspect and operate the installed application.",
}


@mcp.tool()
def get_backend_status() -> dict[str, Any]:
    """Return the live Vida PVSolar backend identity and provider readiness states."""
    return {
        "ok": True,
        "service": "vida-pvsolar-cloud-backend",
        "version": __version__,
        "build": current_build_info().as_dict(),
        "persistence": persistence_status_payload(),
        "security": security_status(),
        "earth_engine": earth_engine.status(),
        "google_solar": google_solar.status(),
        "mode": "read-only-design-assist",
        "pvsyst_desktop": PVSYST_DESKTOP_INTEGRATION,
        "sketchup_desktop": SKETCHUP_DESKTOP_INTEGRATION,
        "sam_desktop": SAM_DESKTOP_INTEGRATION,
    }


@mcp.tool()
def get_capabilities() -> dict[str, Any]:
    """List engineering capabilities exposed by the Vida PVSolar MCP server."""
    return {
        "pvsyst_text_parser": True,
        "pvsyst_desktop": PVSYST_DESKTOP_INTEGRATION,
        "sketchup_desktop": SKETCHUP_DESKTOP_INTEGRATION,
        "sam_desktop": SAM_DESKTOP_INTEGRATION,
        "roof_plane_fit": True,
        "true_scale_polygon_layout": True,
        "kml_export": True,
        "forecast_ridge": True,
        "telemetry_normalization_read_only": True,
        "engineering_tools": [
            "pv_system_sizing",
            "pv_string_sizing",
            "inverter_compatibility",
            "bess_sizing",
            "pvgis_solar_resource",
            "pv_yield_estimate",
            "pv_financial_model",
            "validate_pv_design",
        ],
        "engineering_result_statuses": ["PASS", "WARNING", "FAIL", "NOT_CHECKED"],
        "capability_status_vocabulary": list(CAPABILITY_STATUSES),
        "runtime_readiness": {
            "earth_engine": earth_engine.status(),
            "google_solar": google_solar.status(),
            "pvsyst_desktop": PVSYST_DESKTOP_INTEGRATION,
            "sketchup_desktop": SKETCHUP_DESKTOP_INTEGRATION,
            "sam_desktop": SAM_DESKTOP_INTEGRATION,
        },
        "earth_engine": earth_engine.status(),
        "google_solar": google_solar.status(),
        "engineering_boundaries": [
            "PVsyst text parsing runs in the cloud backend; native PVsyst 8.1.4 execution is host-assisted and requires an authorized desktop capability.",
            "SketchUp 2026 execution is host-assisted and requires an authorized desktop capability; the cloud backend does not claim native SketchUp execution.",
            "NREL SAM 2026.7.3 execution is host-assisted and requires an authorized desktop capability; the cloud backend does not claim native SAM execution.",
            "Image/GIS geometry is not structural certification or survey-grade by default.",
            "Telemetry tools are read-only and expose no inverter-control action.",
            "Google Solar API or Earth Engine is live only after a current successful authorized request.",
        ],
        "platform_operational_features": operational(),
        "feature_registry": registry(),
        "mcp_tool_names": list(ORIGINAL_TOOLS + ADDED_TOOLS),
        "mcp_tool_count": len(ORIGINAL_TOOLS + ADDED_TOOLS),
    }


@mcp.tool()
def parse_pvsyst(
    filename: str,
    content_text: str | None = None,
    content_base64: str | None = None,
) -> dict[str, Any]:
    """Parse PVsyst text-based project/equipment content such as PAN, OND, PRJ, SIT, MET, or VCx."""
    text = pvsyst.decode_request(content_text, content_base64)
    return pvsyst.parse(filename, text)


@mcp.tool()
def fit_roof_plane(points: list[dict[str, float]]) -> dict[str, Any]:
    """Fit a roof plane from at least three XYZ points and return plane, tilt, azimuth and fit quality."""
    return roof.fit_plane(points)


@mcp.tool()
def pack_pv_modules(
    boundary: dict[str, Any],
    module_width_m: float,
    module_height_m: float,
    exclusions: list[dict[str, Any]] | None = None,
    crs: str = "EPSG:4326",
    gap_x_m: float = 0.02,
    gap_y_m: float = 0.02,
    footprint_rotation_deg: float = 0.0,
    setback_m: float = 0.0,
    max_panels: int = 10000,
) -> dict[str, Any]:
    """Pack true-scale PV module footprints inside a polygon with optional exclusions and setback."""
    if crs not in {"EPSG:4326", "metric"}:
        raise ValueError("crs must be 'EPSG:4326' or 'metric'")
    if module_width_m <= 0 or module_height_m <= 0:
        raise ValueError("module dimensions must be positive")
    if gap_x_m < 0 or gap_y_m < 0 or setback_m < 0:
        raise ValueError("gaps and setback cannot be negative")
    if max_panels < 1 or max_panels > 50000:
        raise ValueError("max_panels must be between 1 and 50000")

    return roof.pack_modules(
        boundary,
        exclusions or [],
        crs,
        module_width_m,
        module_height_m,
        gap_x_m,
        gap_y_m,
        footprint_rotation_deg,
        setback_m,
        max_panels,
    )


@mcp.tool()
def layout_project_3d(data: Layout3DProjectionRequest) -> dict[str, Any]:
    """Project metric module footprints onto a fitted roof plane and return XYZ geometry plus shade samples."""
    return project_layout_to_plane(data)


@mcp.tool()
def run_cloud_3d_pipeline(data: dict[str, Any]) -> dict[str, Any]:
    """Run local-metric PV 3D projection, direct shade, OBJ export and QA in the cloud."""
    return _run_cloud_3d_pipeline(**data)


@mcp.tool()
def export_layout_obj(feature_collection: dict[str, Any]) -> dict[str, Any]:
    """Export local XYZ polygon geometry as a headless Wavefront OBJ document."""
    obj = layout_to_obj(feature_collection)
    return {"format": "obj", "filename": "vida_pv_layout.obj", "content": obj, "cloud_native": True}


@mcp.tool()
def shading_obstacle_scene_3d(
    data: FoundationSceneShadingRequest,
) -> dict[str, Any]:
    """Extrude local-metric obstacle footprints and evaluate bounded direct-beam 3D occlusion."""
    return evaluate_foundation_scene_shading(data).model_dump(mode="json")


@mcp.tool()
def tracker_singleaxis(
    data: SingleAxisTrackerInput,
) -> dict[str, Any]:
    """Calculate pvlib single-axis tracker orientation/backtracking from explicit geometry."""
    return single_axis_tracker(data)


@mcp.tool()
def bifacial_infinite_sheds(
    data: BifacialIrradianceInput,
) -> dict[str, Any]:
    """Calculate pvlib infinite-sheds front/rear irradiance without double-counting bifaciality or row shade."""
    return calculate_bifacial_infinite_sheds(data)


@mcp.tool()
def export_kml(
    feature_collection: dict[str, Any],
    name: str = "Vida PVSolar Project",
) -> dict[str, str]:
    """Convert a GeoJSON-like FeatureCollection to KML text for Google Earth exchange."""
    body = kml.feature_collection_to_kml(name, feature_collection)
    return {
        "name": name,
        "media_type": "application/vnd.google-earth.kml+xml",
        "content": body,
    }


@mcp.tool()
def forecast_pv_ridge(
    train: list[dict[str, Any]],
    predict: list[dict[str, Any]],
    alpha: float = 1.0,
    feature_names: list[str] | None = None,
) -> dict[str, Any]:
    """Run the backend ridge-regression baseline for PV power/energy forecasting."""
    if alpha < 0:
        raise ValueError("alpha cannot be negative")
    if len(train) < 3:
        raise ValueError("train must contain at least 3 rows")
    if len(predict) < 1:
        raise ValueError("predict must contain at least 1 row")
    return forecast.ridge_forecast(train, predict, alpha, feature_names)


@mcp.tool()
def normalize_telemetry(
    payload: dict[str, Any],
    vendor: str = "generic",
    mapping: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Normalize read-only inverter/plant telemetry into the Vida vendor-neutral schema."""
    return telemetry.normalize(vendor, payload, mapping)


@mcp.tool()
def earth_engine_status() -> dict[str, Any]:
    """Return Google Earth Engine integration readiness without claiming a live session."""
    return earth_engine.status()


@mcp.tool()
def earth_engine_initialize(project: str | None = None) -> dict[str, Any]:
    """Initialize Earth Engine using server-side credentials and return the resulting state."""
    return earth_engine.initialize(project)


@mcp.tool()
def google_solar_status() -> dict[str, Any]:
    """Return Google Solar API readiness without exposing the API key."""
    return google_solar.status()


@mcp.tool()
async def google_solar_building_insights(
    latitude: float,
    longitude: float,
    required_quality: str = "BASE",
) -> dict[str, Any]:
    """Request Google Solar Building Insights when server-side billing credentials are live."""
    if required_quality not in {"BASE", "MEDIUM", "HIGH"}:
        raise ValueError("required_quality must be BASE, MEDIUM, or HIGH")
    data = await google_solar.building_insights(latitude, longitude, required_quality)
    return {"state": "GOOGLE_SOLAR_LIVE", "data": data}


@mcp.tool()
async def google_solar_data_layers(
    latitude: float,
    longitude: float,
    radius_meters: int = 50,
    required_quality: str = "BASE",
) -> dict[str, Any]:
    """Request Google Solar DSM/RGB/mask/flux/shade data layers when credentials are live."""
    if required_quality not in {"BASE", "MEDIUM", "HIGH"}:
        raise ValueError("required_quality must be BASE, MEDIUM, or HIGH")
    if radius_meters < 10 or radius_meters > 100:
        raise ValueError("radius_meters must be between 10 and 100")
    data = await google_solar.data_layers(latitude, longitude, radius_meters, required_quality)
    return {"state": "GOOGLE_SOLAR_LIVE", "data": data}


@mcp.tool()
def pv_system_sizing(data: SystemSizingInput) -> dict[str, Any]:
    """Preliminarily size PV DC capacity and module count from explicit caller inputs."""
    return pv_sizing.size_system(data)


@mcp.tool()
def pv_string_sizing(data: StringSizingInput) -> dict[str, Any]:
    """Check PV string voltage/current sizing using explicit module, inverter and temperature data."""
    return pv_electrical.size_strings(data)


@mcp.tool()
def inverter_compatibility(data: InverterCompatibilityInput) -> dict[str, Any]:
    """Check inverter/string/current/DC-AC compatibility without inventing missing nameplate limits."""
    return pv_electrical.inverter_compatibility(data)


@mcp.tool()
def bess_sizing(data: BessSizingInput) -> dict[str, Any]:
    """Size preliminary BESS energy and power from explicit autonomy, efficiency and module constraints."""
    return bess.size_bess(data)


@mcp.tool()
async def pvgis_solar_resource(data: PVGISInput) -> dict[str, Any]:
    """Fetch and validate PVGIS 5.3 fixed-tilt simulated solar-resource/production data."""
    return await pvgis.solar_resource(data)


@mcp.tool()
def pv_yield_estimate(data: YieldInput) -> dict[str, Any]:
    """Estimate PV energy yield from exactly one explicit yield basis or validated PVGIS result."""
    return pv_yield.estimate_yield(data)


@mcp.tool()
def pv_financial_model(data: FinancialInput) -> dict[str, Any]:
    """Run a deterministic unlevered PV cash-flow model using only caller-supplied financial assumptions."""
    return pv_finance.financial_model(data)


@mcp.tool()
def validate_pv_design(data: DesignValidationInput) -> dict[str, Any]:
    """Aggregate structured PV design checks while preserving missing items as NOT_CHECKED."""
    return design_qa.validate_design(data)


def _bounded(value: dict) -> dict:
    if len(canonical_json(value).encode('utf-8')) > 1024 * 1024:
        raise ValueError('Response exceeds 1 MiB; request a smaller page or section')
    return value


def _page(offset: int, limit: int):
    if isinstance(offset, bool) or isinstance(limit, bool) or offset < 0 or not 1 <= limit <= 100:
        raise ValueError('offset must be nonnegative; limit must be 1 to 100')


@mcp.tool()
def design_pv_system(data: DesignRequirements, offset: int = 0, limit: int = 20) -> dict[str, Any]:
    """Compile a bounded supplied catalog design space. Returns summaries; use generate_engineering_report for authoritative package sections. Preliminary only."""
    _page(offset, limit)
    output = compile_design(data)
    candidates = output['valid_candidates']
    return _bounded({key: value for key, value in output.items() if key not in {'valid_candidates', 'incomplete_candidates', 'engineering_package', 'rejected_candidates'}} |
                    {'valid_candidates': [{'candidate_id': c['candidate_id'], 'metrics': c['metrics'], 'constraint_status': c['constraint_status']}
                                          for c in candidates[offset:offset + limit]],
                     'rejected_candidates': output['rejected_candidates'][offset:offset + limit],
                     'incomplete_candidates': [{'candidate_id': c['candidate_id'], 'constraint_status': c['constraint_status'],
                                                'not_evaluated_constraints': [k for k in c['constraints']['constraints'] if k['status'] == 'NOT_EVALUATED']}
                                               for c in output.get('incomplete_candidates', [])[offset:offset + limit]],
                     'incomplete_candidate_total': len(output.get('incomplete_candidates', [])),
                     'valid_candidate_total': len(candidates), 'rejected_candidate_total': len(output['rejected_candidates']),
                     'offset': offset, 'limit': limit})


@mcp.tool()
def simulate_pv_bess_8760(data: SimulationInput, offset: int = 0, limit: int = 24) -> dict[str, Any]:
    """Deterministic hourly net-AC PV/load/BESS dispatch. CALENDAR_YEAR validates 8760/8784; PARTIAL remains a period total. kW averages and SOC fractions; one AC bank."""
    _page(offset, limit)
    output = simulate(data)
    return _bounded({**output, 'rows': output['rows'][offset:offset + limit], 'offset': offset, 'limit': limit})


@mcp.tool()
def optimize_pv_system(data: OptimizationInput) -> dict[str, Any]:
    """Pareto-filter up to 200 explicitly supplied feasible candidate metrics against named MIN/MAX objectives. No arbitrary weights or inferred feasibility."""
    return _bounded(optimize(data))


@mcp.tool()
def analyze_design_change(graph: KnowledgeGraph, changed_node_ids: list[str]) -> dict[str, Any]:
    """Return direct/transitive dependencies and a new graph with affected results stale. Full correct workflow recomputation is required."""
    return _bounded(graph.impact(changed_node_ids))


@mcp.tool()
def generate_engineering_report(data: DesignRequirements, section: str | None = None,
                                offset: int = 0, limit: int = 100) -> dict[str, Any]:
    """Assemble the canonical preliminary EngineeringPackage. Default returns manifest; section selects existing authoritative data, JSON returns full package if <=1 MiB. No document formulas."""
    _page(offset, limit)
    output = compile_design(data)
    package = output['engineering_package']
    if package is None: return {'status': 'BLOCKED', 'blockers': output['blockers']}
    if section == 'JSON': return _bounded({'engineering_package': package})
    tables = {**package['sections'], 'calculation_register': package['calculation_register'],
              'normalized_inputs': package['normalized_inputs'],
              'evidence_register': package['evidence'], 'qa_register': package['qa'],
              'topology': package['topology'], 'dependency_graph': package['graph'], 'limitations': package['limitations']}
    if section is None:
        return _bounded({key: package[key] for key in ('schema_version', 'project_id', 'revision', 'software_version',
                                                       'generated_at', 'input_hash', 'status', 'construction_ready')} |
                        {'available_sections': sorted(tables), 'blockers': package['blockers']})
    if section not in tables: raise ValueError('Unknown or unpopulated package section')
    value = tables[section]
    return _bounded({'section': section, 'project_id': package['project_id'], 'revision': package['revision'],
                     'input_hash': package['input_hash'], 'data': value[offset:offset + limit] if isinstance(value, list) else value,
                     'total_rows': len(value) if isinstance(value, list) else None, 'offset': offset, 'limit': limit})


@mcp.tool()
def review_pv_performance(data: PerformanceInput, offset: int = 0, limit: int = 50) -> dict[str, Any]:
    """Evaluate aligned measured-vs-expected kWh intervals with explicit anomaly tolerance. Returns MAE/RMSE/bias and paginated evidence-bearing anomalies, not hardware diagnoses."""
    _page(offset, limit)
    output = performance(data)
    return _bounded({**output, 'anomalies': output['anomalies'][offset:offset + limit],
                     'anomaly_total': len(output['anomalies']), 'offset': offset, 'limit': limit})


@mcp.tool()
def explain_design_decision(package: EngineeringPackage, calculation_id: str) -> dict[str, Any]:
    """Return the existing calculation, assumptions, and evidence lineage. No generated engineering rationale or new calculation."""
    package.safe()
    calculation = next((c for c in package.calculation_register if c['calculation_id'] == calculation_id), None)
    if calculation is None: raise ValueError('Calculation not in package')
    return _bounded({'calculation': calculation, 'lineage_node_ids': package.graph.trace(calculation_id),
                     'limitations': package.limitations})


@mcp.tool()
def catalog_health() -> dict[str, Any]:
    """Return Master Catalog readiness and record counts without mutating catalog storage."""
    return catalog_search.health(settings.equipment_db_path, settings.load_db_path)


@mcp.tool()
def catalog_search_modules(data: ModuleSearchRequest) -> dict[str, Any]:
    """Search the revisioned PV module Master Catalog with bounded filters and pagination."""
    return catalog_search.search_modules(settings.equipment_db_path, data).model_dump(mode="json")


@mcp.tool()
def catalog_search_inverters(data: InverterSearchRequest) -> dict[str, Any]:
    """Search the revisioned inverter Master Catalog with bounded filters and pagination."""
    return catalog_search.search_inverters(settings.equipment_db_path, data).model_dump(mode="json")


@mcp.tool()
def catalog_search_batteries(data: BatterySearchRequest) -> dict[str, Any]:
    """Search the revisioned battery/BESS Master Catalog with bounded filters and pagination."""
    return catalog_search.search_batteries(settings.equipment_db_path, data).model_dump(mode="json")


@mcp.tool()
def catalog_search_loads(data: LoadSearchRequest) -> dict[str, Any]:
    """Search the Universal Electrical Load Catalog with bounded filters and pagination."""
    return catalog_search.search_loads(settings.load_db_path, data).model_dump(mode="json")


@mcp.tool()
def catalog_load_taxonomy(
    sector: str | None = None,
    category: str | None = None,
    subcategory: str | None = None,
) -> dict[str, Any]:
    """Return the real load-catalog taxonomy for selector construction."""
    return catalog_search.load_taxonomy(
        settings.load_db_path,
        sector=sector,
        category=category,
        subcategory=subcategory,
    )


@mcp.tool()
def catalog_pin_selection(data: CatalogSelectionRequest) -> dict[str, Any]:
    """Resolve and revision-pin a catalog selection without writing a project or catalog row."""
    return catalog_search.pin_selection(
        settings.equipment_db_path,
        settings.load_db_path,
        kind=data.kind,
        catalog_id=data.catalog_id,
        revision=data.revision,
    ).model_dump(mode="json")


@mcp.tool()
def gis_validate_geometry(data: GeometryValidationRequest) -> dict[str, Any]:
    """Validate and normalize project geometry with explicit CRS handling."""
    return gis.validate_geometry(data).model_dump(mode="json")


@mcp.tool()
def gis_geometry_metrics(data: GeometryValidationRequest) -> dict[str, Any]:
    """Return metric area/perimeter/centroid for validated geometry; raw degree math is never used."""
    validated = gis.validate_geometry(data)
    if not validated.valid or validated.normalized_geometry is None:
        raise ValueError("; ".join(validated.errors) or "GEOMETRY_INVALID")
    return gis.geometry_metrics(validated.normalized_geometry, data.crs).model_dump(mode="json")


@mcp.tool()
def gis_usable_area(data: UsableAreaRequest) -> dict[str, Any]:
    """Calculate site usable area from the supplied site geometry, hard exclusions and setbacks."""
    return gis.usable_area(data).model_dump(mode="json")


@mcp.tool()
def site_intelligence_build(data: SiteIntelligenceRequest) -> dict[str, Any]:
    """Build source-aware site intelligence and DesignConditions from supplied/evidenced data."""
    return site_intelligence.build_site_intelligence(data).model_dump(mode="json")


@mcp.tool()
def site_suitability_evaluate(data: SiteSuitabilityRequest) -> dict[str, Any]:
    """Evaluate explicit hard constraints and weighted soft criteria without inventing missing metrics."""
    return site_intelligence.evaluate_suitability(data).model_dump(mode="json")



@mcp.tool()
def integration_inbox(
    source: IntegrationSource | None = None,
    status: RequestStatus | None = None,
    limit: int = 20,
    offset: int = 0,
) -> dict[str, Any]:
    """Read the SolarSanj/Pars Energy shared Integration Core inbox. No webhook write action is exposed."""
    return integration_storage.list_requests(
        settings.integration_db_path,
        source=source,
        status=status,
        limit=limit,
        offset=offset,
    ).model_dump(mode="json")


@mcp.tool()
def integration_request_detail(request_id: str) -> dict[str, Any]:
    """Read one validated incoming integration request by Vida request ID."""
    result = integration_storage.get_request(settings.integration_db_path, request_id)
    if result is None:
        raise ValueError("INCOMING_REQUEST_NOT_FOUND")
    return result.model_dump(mode="json")


@mcp.tool()
def integration_project_draft(request_id: str) -> dict[str, Any]:
    """Read an existing ProjectIntakeDraft produced by the Integration Core."""
    result = integration_storage.get_project_draft(settings.integration_db_path, request_id)
    if result is None:
        raise ValueError("PROJECT_DRAFT_NOT_FOUND")
    return result.model_dump(mode="json")


@mcp.tool()
def get_map_bbox(data: MapBBoxRequest) -> dict[str, Any]:
    """Return a CRS-safe WGS84 map bounding box from explicit geometry or point/radius."""
    return gis.get_map_bbox(data).model_dump(mode="json")


@mcp.tool()
def roof_polygon_from_points(data: RoofPolygonRequest) -> dict[str, Any]:
    """Build and validate a roof polygon from explicit points without provider inference."""
    return gis.roof_polygon_from_points(data).model_dump(mode="json")


@mcp.tool()
def measure_polygon(data: GeometryValidationRequest) -> dict[str, Any]:
    """Measure explicit polygon geometry using a metric CRS selected by the GIS facade."""
    checked = gis.validate_geometry(data)
    if not checked.valid or checked.normalized_geometry is None:
        raise ValueError("INVALID_GEOMETRY:" + "|".join(checked.errors))
    return gis.measure_polygon(
        checked.normalized_geometry,
        data.crs,
    ).model_dump(mode="json")


@mcp.tool()
def measure_distance(data: DistanceMeasureRequest) -> dict[str, Any]:
    """Measure distance between explicit geometries without geocoding/provider inference."""
    return gis.measure_distance(data).model_dump(mode="json")


@mcp.tool()
def coordinate_to_local_xy(data: LocalXYRequest) -> dict[str, Any]:
    """Convert an explicit coordinate into a local east/north metric frame."""
    return gis.coordinate_to_local_xy(data).model_dump(mode="json")


@mcp.tool()
def true_scale_layout(data: TrueScaleLayoutRequest) -> dict[str, Any]:
    """Pack true-scale module footprints using explicit geometry and module dimensions."""
    return _bounded(gis.true_scale_layout(data).model_dump(mode="json"))


@mcp.tool()
def analyze_rooftop(data: RooftopStudyRequest) -> dict[str, Any]:
    """Run Rooftop Intelligence v2 on explicit/provider-supplied geometry only."""
    return _bounded(rooftop_intelligence.analyze_rooftop(data).model_dump(mode="json"))


@mcp.tool()
def document_analyze(data: DocumentAnalyzeRequest) -> dict[str, Any]:
    """Analyze a bounded PDF/image payload using native-first extraction and optional OCR."""
    return _bounded(api_surface.document_analyze(data))


@mcp.tool()
def datasheet_extract(data: DatasheetExtractRequest) -> dict[str, Any]:
    """Extract supported typed equipment parameters from an explicit document text bundle."""
    return _bounded(api_surface.datasheet_extract(data))


@mcp.tool()
def diagram_generate(data: DiagramGenerateRequest) -> dict[str, Any]:
    """Generate deterministic JSON/Mermaid from an explicit engineering source model."""
    return _bounded(api_surface.diagram_generate(data))


@mcp.tool()
def engineering_pipeline_run(
    data: UnifiedEngineeringPipelineRequest,
) -> dict[str, Any]:
    """Run the fail-closed unified engineering facade over existing Vida engines."""
    return _bounded(
        run_unified_engineering_pipeline(data).model_dump(mode="json")
    )


def _tsetmc_provider() -> TSETMCProvider:
    provider = TSETMCProvider(
        base_url=settings.tsetmc_base_url,
        timeout_seconds=settings.http_timeout_seconds,
    )
    return provider


@mcp.tool()
def market_store_status() -> dict[str, Any]:
    """Return persisted TSETMC market-store status without network access or refresh."""
    return market_storage.store_status(settings.market_db_path)


@mcp.tool()
def market_latest(
    instrument: str | None = None,
    limit: int = 100,
) -> dict[str, Any]:
    """Return persisted latest TSETMC snapshots. This tool never places orders or refreshes storage."""
    if limit < 1 or limit > 5000:
        raise ValueError("limit must be between 1 and 5000")
    items = market_storage.latest_snapshots(
        settings.market_db_path,
        provider="TSETMC",
        instrument=instrument,
        limit=limit,
    )
    dates = sorted({item.trading_date for item in items})
    return {
        "provider": "TSETMC",
        "state": "CURRENT" if items else "PROVIDER_UNAVAILABLE",
        "as_of_trading_date": dates[-1].isoformat() if dates else None,
        "items": [item.model_dump(mode="json") for item in items],
    }


@mcp.tool()
def market_history(
    instrument: str,
    requested_date: date | None = None,
    limit: int = 365,
) -> dict[str, Any]:
    """Return append-only persisted history for one TSETMC instrument."""
    if limit < 1 or limit > 5000:
        raise ValueError("limit must be between 1 and 5000")
    return market_storage.history(
        settings.market_db_path,
        provider="TSETMC",
        instrument=instrument,
        requested_date=requested_date,
        limit=limit,
    ).model_dump(mode="json")


@mcp.tool()
def market_report_latest() -> dict[str, Any]:
    """Build a dated daily market report from persisted TSETMC snapshots."""
    items = market_storage.latest_snapshots(
        settings.market_db_path,
        provider="TSETMC",
        limit=5000,
    )
    if not items:
        return {
            "provider": "TSETMC",
            "trading_date": None,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "items": [],
            "warnings": ["MARKET_STORE_EMPTY"],
        }
    return market_daily.build_report(items).model_dump(mode="json")


@mcp.tool()
async def tsetmc_fetch_daily_snapshots() -> dict[str, Any]:
    """Fetch current public TSETMC energy snapshots without persisting them or exposing a trading action."""
    return (await _tsetmc_provider().fetch_daily_snapshots()).model_dump(mode="json")


@mcp.tool()
def pvsyst_prepare_catalog_record(
    filename: str,
    content_text: str,
    revision: int = 1,
) -> dict[str, Any]:
    """Prepare a provenance-bearing PAN/OND catalog record without mutating catalog storage."""
    prepared = pvsyst_catalog.prepare_pvsyst_catalog_import_text(
        filename,
        content_text,
        revision=revision,
    )
    return {
        "record": prepared["record"].model_dump(mode="json"),
        "dataset_source": prepared["dataset_source"].model_dump(mode="json"),
        "file_sha256": prepared["file_sha256"],
        "parser_version": prepared["parser_version"],
        "warnings": prepared["warnings"],
    }



from .services.commercial_imagery import ImagerySearchRequest, search_imagery, provider_status as imagery_provider_status

@mcp.tool()
def satellite_imagery_providers() -> dict[str, Any]:
    """Report Vantor/UP42 credential readiness without exposing secrets or claiming live access."""
    return imagery_provider_status()

@mcp.tool()
async def satellite_imagery_search(data: ImagerySearchRequest) -> dict[str, Any]:
    """Search Vantor or UP42 archive metadata by WGS84 bbox. No purchases or full-resolution downloads."""
    return _bounded(await search_imagery(data))

transport_security = TransportSecuritySettings(
    enable_dns_rebinding_protection=True,
    allowed_hosts=list(settings.mcp_allowed_hosts),
    allowed_origins=list(settings.mcp_allowed_origins),
)

# Building the app at module import time creates the session manager required by
# the parent FastAPI lifespan. The public endpoint remains /mcp.
_raw_mcp_http_app = mcp.streamable_http_app(
    streamable_http_path="/mcp",
    stateless_http=settings.mcp_stateless_http,
    transport_security=transport_security,
)
mcp_http_app = MCPHTTPAuthorizationMiddleware(
    _raw_mcp_http_app,
    settings=settings,
    verifier=_mcp_token_verifier,
)
