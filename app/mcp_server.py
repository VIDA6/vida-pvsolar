from __future__ import annotations

from typing import Any

from mcp.server import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from . import __version__
from .config import settings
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
    bess,
    design_qa,
    earth_engine,
    forecast,
    google_solar,
    kml,
    pv_electrical,
    pv_finance,
    pv_sizing,
    pv_yield,
    pvgis,
    pvsyst,
    roof,
    telemetry,
)


mcp = MCPServer("vida-pvsolar")


@mcp.tool()
def get_backend_status() -> dict[str, Any]:
    """Return the live Vida PVSolar backend identity and provider readiness states."""
    return {
        "ok": True,
        "service": "vida-pvsolar-cloud-backend",
        "version": __version__,
        "earth_engine": earth_engine.status(),
        "google_solar": google_solar.status(),
        "mode": "read-only-design-assist",
    }


@mcp.tool()
def get_capabilities() -> dict[str, Any]:
    """List engineering capabilities exposed by the Vida PVSolar MCP server."""
    return {
        "pvsyst_text_parser": True,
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
        "earth_engine": earth_engine.status(),
        "google_solar": google_solar.status(),
        "engineering_boundaries": [
            "PVsyst parsing is not native PVsyst execution.",
            "Image/GIS geometry is not structural certification or survey-grade by default.",
            "Telemetry tools are read-only and expose no inverter-control action.",
            "Google Solar API or Earth Engine is live only after a current successful authorized request.",
        ],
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


transport_security = TransportSecuritySettings(
    enable_dns_rebinding_protection=True,
    allowed_hosts=list(settings.mcp_allowed_hosts),
    allowed_origins=list(settings.mcp_allowed_origins),
)

# Building the app at module import time creates the session manager required by
# the parent FastAPI lifespan. The public endpoint remains /mcp.
mcp_http_app = mcp.streamable_http_app(
    streamable_http_path="/mcp",
    stateless_http=settings.mcp_stateless_http,
    transport_security=transport_security,
)
