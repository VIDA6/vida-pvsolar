from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

from . import __version__
from .config import settings
from .security import bearer_guard
from .schemas import (
    PVsystParseRequest, PlaneFitRequest, LayoutRequest, KMLRequest,
    RidgeForecastRequest, TelemetryNormalizeRequest, EarthEngineInitRequest,
    GoogleSolarBuildingRequest, GoogleSolarLayersRequest,
)
from .services import pvsyst, roof, kml, forecast, telemetry, earth_engine, google_solar
from .mcp_server import mcp, mcp_http_app


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Mounted ASGI lifespans are not run by FastAPI. Start the already-created
    # manager here exactly once and let it drain/close during server shutdown.
    async with mcp.session_manager.run():
        yield


app = FastAPI(
    title="Vida PVSolar Cloud Backend",
    version=__version__,
    description="Read-only solar engineering and geospatial backend for Vida PVSolar Expert.",
    lifespan=lifespan,
)
app.middleware("http")(bearer_guard)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=["Mcp-Session-Id"],
)


@app.get("/health")
def health():
    return {"ok": True, "service": "vida-pvsolar-cloud-backend", "version": __version__}


@app.get("/capabilities")
def capabilities():
    return {
        "pvsyst_text_parser": True,
        "roof_plane_fit": True,
        "true_scale_polygon_layout": True,
        "kml_export": True,
        "forecast_ridge": True,
        "telemetry_normalization_read_only": True,
        "earth_engine": earth_engine.status(),
        "google_solar": google_solar.status(),
    }


@app.get("/v1/plugin/context")
def plugin_context():
    return {
        "backend_version": __version__,
        "rules": [
            "Do not claim Google Solar API or Earth Engine is live until a current request succeeds.",
            "Do not expose API keys or service-account secrets.",
            "PVsyst parsing is not native PVsyst execution.",
            "Image/GIS geometry is not structural certification or survey-grade by default.",
            "Telemetry endpoints are read-only; no inverter control is exposed.",
        ],
        "capabilities_url": "/capabilities",
        "openapi_url": "/openapi.json",
        "mcp_url": "/mcp",
    }


@app.post("/v1/pvsyst/parse-text")
def parse_pvsyst(req: PVsystParseRequest):
    try:
        text = pvsyst.decode_request(req.content_text, req.content_base64)
        return pvsyst.parse(req.filename, text)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/v1/roof/fit-plane")
def fit_plane(req: PlaneFitRequest):
    try:
        return roof.fit_plane([p.model_dump() for p in req.points])
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/v1/layout/pack")
def layout_pack(req: LayoutRequest):
    try:
        m = req.module
        return roof.pack_modules(
            req.boundary, req.exclusions, req.crs,
            m.width_m, m.height_m, m.gap_x_m, m.gap_y_m,
            m.footprint_rotation_deg, req.setback_m, req.max_panels,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/v1/export/kml")
def export_kml(req: KMLRequest):
    try:
        body = kml.feature_collection_to_kml(req.name, req.feature_collection)
        return Response(content=body, media_type="application/vnd.google-earth.kml+xml")
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/v1/forecast/ridge")
def ridge(req: RidgeForecastRequest):
    try:
        return forecast.ridge_forecast(
            [r.model_dump() for r in req.train], [r.model_dump() for r in req.predict],
            req.alpha, req.feature_names,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/v1/telemetry/normalize")
def normalize_telemetry(req: TelemetryNormalizeRequest):
    return telemetry.normalize(req.vendor, req.payload, req.mapping)


@app.get("/v1/earth-engine/status")
def ee_status():
    return earth_engine.status()


@app.post("/v1/earth-engine/initialize")
def ee_initialize(req: EarthEngineInitRequest):
    try:
        return earth_engine.initialize(req.project)
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))


@app.get("/v1/google-solar/status")
def google_solar_status():
    return google_solar.status()


@app.post("/v1/google-solar/building-insights")
async def google_solar_building(req: GoogleSolarBuildingRequest):
    try:
        data = await google_solar.building_insights(req.latitude, req.longitude, req.required_quality)
        return {"state": "GOOGLE_SOLAR_LIVE", "data": data}
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))


@app.post("/v1/google-solar/data-layers")
async def google_solar_layers(req: GoogleSolarLayersRequest):
    try:
        data = await google_solar.data_layers(req.latitude, req.longitude, req.radius_meters, req.required_quality)
        return {"state": "GOOGLE_SOLAR_LIVE", "data": data}
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))


# Keep this mount last. Mount("/") matches every path, so all REST/OpenAPI
# routes above must be registered before it. The mounted MCP app exposes /mcp.
app.mount("/", mcp_http_app)
