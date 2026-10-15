from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

from . import __version__
from .build_info import current_build_info
from .config import settings
from .persistence import persistence_status_payload
from .plugin_compatibility import compatibility_payload
from .security import RequestSizeLimitMiddleware, bearer_guard, security_status
from .schemas import (
    PVsystParseRequest, PlaneFitRequest, LayoutRequest, KMLRequest,
    RidgeForecastRequest, TelemetryNormalizeRequest, EarthEngineInitRequest,
    GoogleSolarBuildingRequest, GoogleSolarLayersRequest,
)
from .services import (
    pvsyst, roof, kml, forecast, telemetry, earth_engine, google_solar,
    equipment_catalog, compatibility_service, load_catalog, load_profile,
    motor_starting, bill_analysis, bill_ingestion, bill_storage,
    bill_validation, consumption_history, bill_profile_calibration,
    tariff_extraction,
)
from .platform.compatibility import (
    ModuleInverterCompatibilityRequest, BatteryInverterCompatibilityRequest,
    MotorStartCompatibilityRequest, SystemCompatibilityRequest,
)
from .platform.loads import (
    AggregateProfilesRequest, BillCalibrationRequest, LoadProfileGenerateRequest,
    MeasuredProfileRequest, MotorAggregateRequest, MotorModel,
    ProjectLoadSummaryRequest,
)
from .platform.bills import (
    BillAnalysisResult, BillCorrection, BillHistoryRequest, BillRecord,
    ProfileCalibrationRequest,
)
from .platform.document_intelligence import (
    DocumentExtraction, DocumentProcessingError,
)
from .mcp_server import mcp, mcp_http_app
from .catalog_api import router as catalog_router
from .site_api import router as site_router
from .integration_api import router as integration_router
from .market_api import router as market_router
from .shading_api import router as shading_router
from .billing_api import router as billing_router
from .whop_oauth_api import router as whop_oauth_router
from .engineering_api import router as engineering_router


def _request_error(exc: Exception, *, status_code: int = 400, internal_detail: str = "Request could not be processed") -> HTTPException:
    """Expose caller-fixable validation errors without leaking unexpected internals."""
    detail = str(exc) if isinstance(exc, (ValueError, TypeError)) else internal_detail
    return HTTPException(status_code=status_code, detail=detail)


def _bill_request_error(exc: Exception) -> HTTPException:
    if isinstance(exc, DocumentProcessingError):
        status_by_code = {
            "DOCUMENT_TOO_LARGE": 413,
            "UNSUPPORTED_DOCUMENT_TYPE": 415,
            "OCR_UNAVAILABLE": 503,
        }
        return HTTPException(
            status_code=status_by_code.get(exc.code, 422),
            detail={"code": exc.code, "message": exc.detail},
        )
    if isinstance(exc, ValueError):
        message = str(exc)
        code = message.split(":", 1)[0] if ":" in message else "BILL_REQUEST_INVALID"
        status = 409 if code == "DUPLICATE_BILL" else 400
        return HTTPException(
            status_code=status,
            detail={"code": code, "message": message},
        )
    return HTTPException(
        status_code=500,
        detail={"code": "BILL_INTERNAL_ERROR", "message": "Bill request could not be processed"},
    )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Mounted ASGI lifespans are not run by FastAPI. Start the already-created
    # manager here exactly once and let it drain/close during server shutdown.
    async with mcp.session_manager.run():
        yield


app = FastAPI(
    title="Vida PVSolar Engineering Platform",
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
app.add_middleware(
    RequestSizeLimitMiddleware,
    max_body_bytes=settings.request_max_body_bytes,
)


@app.get("/health")
def health():
    return {
        "ok": True,
        "service": "vida-pvsolar-cloud-backend",
        "version": __version__,
        "build": current_build_info().as_dict(),
        "persistence": persistence_status_payload(),
        "security": security_status(),
    }


@app.get("/v1/diagnostics/database")
def database_diagnostic():
    # Public read-only status with no credentials, host, SQL errors or identities.
    # No cache: each request checks the actual Render-to-Supabase connection.
    from .services.whop_postgres import tls_diagnostic
    result = tls_diagnostic()
    return JSONResponse(result, status_code=200 if result.get("ok") else 503,
                        headers={"Cache-Control": "no-store"})


@app.get("/ready")
def readiness():
    persistence = persistence_status_payload()
    security = security_status()
    payload = {
        "ok": bool(persistence["runtime_ready"] and security["runtime_ready"]),
        "service": "vida-pvsolar-cloud-backend",
        "version": __version__,
        "build": current_build_info().as_dict(),
        "persistence": persistence,
        "security": security,
    }
    return JSONResponse(
        payload,
        status_code=200 if payload["ok"] else 503,
    )


@app.get("/capabilities")
def capabilities():
    from .mcp_server import get_capabilities
    return get_capabilities()


@app.get("/v1/plugin/context")
def plugin_context():
    payload = compatibility_payload()
    return {
        **payload,
        # Backward-compatible fields used by existing plugin/backend callers.
        "backend_version": __version__,
        "rules": payload["runtime_truth_rules"],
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
        raise _request_error(e) from None


@app.post("/v1/roof/fit-plane")
def fit_plane(req: PlaneFitRequest):
    try:
        return roof.fit_plane([p.model_dump() for p in req.points])
    except Exception as e:
        raise _request_error(e) from None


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
        raise _request_error(e) from None


@app.post("/v1/export/kml")
def export_kml(req: KMLRequest):
    try:
        body = kml.feature_collection_to_kml(req.name, req.feature_collection)
        return Response(content=body, media_type="application/vnd.google-earth.kml+xml")
    except Exception as e:
        raise _request_error(e) from None


@app.post("/v1/forecast/ridge")
def ridge(req: RidgeForecastRequest):
    try:
        return forecast.ridge_forecast(
            [r.model_dump() for r in req.train], [r.model_dump() for r in req.predict],
            req.alpha, req.feature_names,
        )
    except Exception as e:
        raise _request_error(e) from None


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


@app.get("/v1/equipment/status")
def equipment_status():
    result = equipment_catalog.catalog_status(settings.equipment_db_path)
    return {k: v for k, v in result.items() if k != "path"}


@app.get("/v1/equipment/search")
def equipment_search(
    q: str | None = None,
    equipment_type: Literal["PV_MODULE", "INVERTER", "BATTERY"] | None = None,
    manufacturer: str | None = None,
    limit: int = 20,
):
    try:
        items = equipment_catalog.search_equipment(
            settings.equipment_db_path, query=q, equipment_type=equipment_type,
            manufacturer=manufacturer, limit=limit,
        )
        return {"count": len(items), "items": items}
    except Exception as e:
        raise _request_error(e) from None


@app.get("/v1/equipment/resolve")
def equipment_resolve(
    equipment_type: Literal["PV_MODULE", "INVERTER", "BATTERY"],
    manufacturer: str,
    model: str,
):
    try:
        result = equipment_catalog.resolve_exact(
            settings.equipment_db_path, equipment_type=equipment_type,
            manufacturer=manufacturer, model=model,
        )
    except Exception as e:
        raise _request_error(e) from None
    if result is None:
        raise HTTPException(status_code=404, detail="Exact equipment model not found")
    return result


@app.post("/v1/compatibility/module-inverter")
def compatibility_module_inverter(req: ModuleInverterCompatibilityRequest):
    try:
        result = compatibility_service.module_inverter_compatibility(
            settings.equipment_db_path, req
        )
        return result.model_dump(mode="json")
    except Exception as e:
        raise _request_error(e) from None


@app.post("/v1/compatibility/battery-inverter")
def compatibility_battery_inverter(req: BatteryInverterCompatibilityRequest):
    try:
        result = compatibility_service.battery_inverter_compatibility(
            settings.equipment_db_path, req
        )
        return result.model_dump(mode="json")
    except Exception as e:
        raise _request_error(e) from None


@app.post("/v1/compatibility/system")
def compatibility_system(req: SystemCompatibilityRequest):
    try:
        return compatibility_service.system_compatibility(
            settings.equipment_db_path, req
        )
    except Exception as e:
        raise _request_error(e) from None


@app.get("/v1/loads/status")
def loads_status():
    result = load_catalog.catalog_status(settings.load_db_path)
    return {k: v for k, v in result.items() if k != "path"}


@app.get("/v1/loads/categories")
def loads_categories():
    return load_catalog.categories()


@app.get("/v1/loads/search")
def loads_search(
    q: str | None = None,
    sector: str | None = None,
    load_type: str | None = None,
    manufacturer: str | None = None,
    limit: int = 20,
):
    try:
        items = load_catalog.search_loads(
            settings.load_db_path, query=q, sector=sector,
            load_type=load_type, manufacturer=manufacturer, limit=limit,
        )
        return {"count": len(items), "items": items}
    except Exception as e:
        raise _request_error(e) from None


@app.get("/v1/loads/resolve")
def loads_resolve(load_id: str, revision: int | None = None):
    try:
        result = load_catalog.get_load(
            settings.load_db_path, load_id, revision
        )
    except Exception as e:
        raise _request_error(e) from None
    if result is None:
        raise HTTPException(status_code=404, detail="Load catalog record not found")
    return result


@app.post("/v1/load-profile/generate")
def load_profile_generate(req: LoadProfileGenerateRequest):
    try:
        return load_profile.generate_profile(req).model_dump(mode="json")
    except Exception as e:
        raise _request_error(e) from None


@app.post("/v1/load-profile/aggregate")
def load_profile_aggregate(req: AggregateProfilesRequest):
    try:
        return load_profile.aggregate_profiles(req).model_dump(mode="json")
    except Exception as e:
        raise _request_error(e) from None


@app.post("/v1/load-profile/calibrate")
def load_profile_calibrate(req: BillCalibrationRequest):
    try:
        return load_profile.calibrate_to_bills(req).model_dump(mode="json")
    except Exception as e:
        raise _request_error(e) from None


@app.post("/v1/load-profile/measured")
def load_profile_measured(req: MeasuredProfileRequest):
    try:
        return load_profile.measured_profile(req).model_dump(mode="json")
    except Exception as e:
        raise _request_error(e) from None


@app.post("/v1/load-profile/summary")
def load_profile_summary(req: ProjectLoadSummaryRequest):
    try:
        largest = (
            req.motor_start_summary.worst_case_starting_kva
            if req.motor_start_summary is not None else 0.0
        )
        return load_profile.summarize_project(
            req.instances, req.profile, largest_starting_kva=largest
        ).model_dump(mode="json")
    except Exception as e:
        raise _request_error(e) from None


@app.post("/v1/motor-start/calculate")
def motor_start_calculate(req: MotorModel):
    try:
        return motor_starting.calculate_start(req).model_dump(mode="json")
    except Exception as e:
        raise _request_error(e) from None


@app.post("/v1/motor-start/aggregate")
def motor_start_aggregate(req: MotorAggregateRequest):
    try:
        return motor_starting.aggregate_starts(req.motors).model_dump(mode="json")
    except Exception as e:
        raise _request_error(e) from None


@app.post("/v1/motor-start/compatibility")
def motor_start_compatibility(req: MotorStartCompatibilityRequest):
    try:
        return compatibility_service.motor_start_compatibility(
            settings.equipment_db_path, req
        ).model_dump(mode="json")
    except Exception as e:
        raise _request_error(e) from None


@app.get("/v1/bills/status")
def bills_status():
    return bill_storage.store_status(settings.bill_db_path)


@app.get("/v1/bills/ocr/status")
def bills_ocr_status():
    return bill_ingestion.ocr_health(
        bill_analysis.configured_ocr_adapter()
    ).model_dump(mode="json")


@app.post("/v1/bills/analyze")
async def bills_analyze(file: UploadFile = File(...)):
    try:
        payload = await file.read(settings.bill_max_file_bytes + 1)
        result = bill_analysis.analyze_bytes(
            payload,
            filename=file.filename or "bill-upload",
        )
        return result.model_dump(mode="json")
    except Exception as exc:
        raise _bill_request_error(exc) from None


@app.post("/v1/bills/parse")
def bills_parse(extraction: DocumentExtraction):
    try:
        return bill_analysis.analyze_extraction(
            extraction
        ).model_dump(mode="json")
    except Exception as exc:
        raise _bill_request_error(exc) from None


@app.post("/v1/bills/validate")
def bills_validate(bill: BillRecord):
    try:
        return bill_validation.validate_bill(
            bill
        ).model_dump(mode="json")
    except Exception as exc:
        raise _bill_request_error(exc) from None


@app.post("/v1/bills/persist")
def bills_persist(analysis: BillAnalysisResult):
    try:
        return bill_storage.persist_analysis(
            settings.bill_db_path, analysis
        ).model_dump(mode="json")
    except Exception as exc:
        raise _bill_request_error(exc) from None


@app.get("/v1/bills/{bill_id}")
def bills_get(bill_id: str):
    bill = bill_storage.get_bill(settings.bill_db_path, bill_id)
    if bill is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "BILL_NOT_FOUND", "message": "Bill record not found"},
        )
    return bill.model_dump(mode="json")


@app.get("/v1/bills/{bill_id}/fields")
def bills_fields(bill_id: str):
    bill = bill_storage.get_bill(settings.bill_db_path, bill_id)
    if bill is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "BILL_NOT_FOUND", "message": "Bill record not found"},
        )
    return {
        "bill_id": bill_id,
        "fields": bill_storage.get_fields(settings.bill_db_path, bill_id),
    }


@app.get("/v1/bills/{bill_id}/tariff")
def bills_tariff(bill_id: str):
    bill = bill_storage.get_bill(settings.bill_db_path, bill_id)
    if bill is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "BILL_NOT_FOUND", "message": "Bill record not found"},
        )
    return tariff_extraction.tariff_evidence(bill)


@app.post("/v1/bills/{bill_id}/correct")
def bills_correct(bill_id: str, correction: BillCorrection):
    if correction.bill_id != bill_id:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "BILL_ID_MISMATCH",
                "message": "Path bill_id must match correction.bill_id",
            },
        )
    try:
        return bill_storage.add_correction(
            settings.bill_db_path, correction
        )
    except Exception as exc:
        raise _bill_request_error(exc) from None


@app.post("/v1/consumption/history")
def consumption_history_build(req: BillHistoryRequest):
    try:
        return consumption_history.build_history(
            req.bills
        ).model_dump(mode="json")
    except Exception as exc:
        raise _bill_request_error(exc) from None


@app.get("/v1/consumption/summary")
def consumption_summary(account_key: str | None = None):
    bills = bill_storage.list_bills(
        settings.bill_db_path,
        account_key=account_key,
    )
    history = consumption_history.build_history(bills)
    return consumption_history.summarize_history(
        history
    ).model_dump(mode="json")


@app.post("/v1/consumption/calibrate-profile")
def consumption_calibrate_profile(req: ProfileCalibrationRequest):
    try:
        return bill_profile_calibration.calibrate_profile(
            req
        ).model_dump(mode="json")
    except Exception as exc:
        raise _bill_request_error(exc) from None


app.include_router(catalog_router)
app.include_router(site_router)
app.include_router(integration_router)
app.include_router(market_router)
app.include_router(shading_router)
app.include_router(billing_router)
app.include_router(whop_oauth_router)
app.include_router(engineering_router)


# Keep this mount last. Mount("/") matches every path, so all REST/OpenAPI
# routes above must be registered before it. The mounted MCP app exposes /mcp.
app.mount("/", mcp_http_app)
