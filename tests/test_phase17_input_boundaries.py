from __future__ import annotations

import base64
import json
import math
from dataclasses import replace

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import settings
from app.main import app
from app.platform.api_surface import DiagramGenerateRequest, DocumentAnalyzeRequest
from app.platform.document_intelligence import DocumentProcessingError
from app.platform.gis import Coordinate2D, LocalXYRequest
from app.security import RequestSizeLimitMiddleware, security_status
from app.services import earth_engine, gis, google_solar
from app.services.document_intelligence import analyze_document


REST_CLIENT = TestClient(app)


def _simple_projected_polygon(point_count: int = 5) -> dict:
    if point_count < 5:
        raise ValueError("point_count must be at least 5")
    x0, y0 = 500000.0, 3900000.0
    ring = [[x0, y0]]
    for index in range(1, point_count - 3):
        ring.append([x0 + float(index), y0])
    ring.extend([
        [x0 + float(max(1, point_count - 4)), y0 + 10.0],
        [x0, y0 + 10.0],
        [x0, y0],
    ])
    return {"type": "Polygon", "coordinates": [ring]}


def test_main_app_mounts_global_request_size_limit():
    assert any(
        middleware.cls is RequestSizeLimitMiddleware
        for middleware in app.user_middleware
    )


def test_request_size_middleware_rejects_streamed_oversize_body():
    mini = FastAPI()
    mini.add_middleware(RequestSizeLimitMiddleware, max_body_bytes=1024)

    @mini.post("/v1/engineering/pipeline/run")
    async def consume(request: Request):
        return {"size": len(await request.body())}

    with TestClient(mini) as client:
        response = client.post(
            "/v1/engineering/pipeline/run",
            content=b"x" * 1025,
            headers={"content-type": "application/octet-stream"},
        )
    assert response.status_code == 413
    assert response.json()["detail"] == "Request body exceeds configured limit"


def test_gis_vertex_limit_is_enforced_before_geometry_processing(monkeypatch):
    monkeypatch.setattr(
        gis,
        "settings",
        replace(gis.settings, gis_max_coordinates=100),
    )
    geometry = _simple_projected_polygon(point_count=101)
    with pytest.raises(ValueError, match="GEOMETRY_VERTEX_LIMIT_EXCEEDED"):
        gis.measure_polygon(geometry, "EPSG:32639")


def test_gis_rejects_secret_like_geometry_metadata():
    geometry = _simple_projected_polygon()
    geometry["api_key"] = "do-not-store-this"
    with pytest.raises(ValueError, match="UNSAFE_GEOMETRY_METADATA"):
        gis.measure_polygon(geometry, "EPSG:32639")


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_public_numeric_contracts_reject_non_finite_values(value):
    with pytest.raises(ValidationError):
        LocalXYRequest(
            coordinate=Coordinate2D(x=value, y=0.0),
            origin=Coordinate2D(x=0.0, y=0.0),
            crs="EPSG:32639",
        )


def test_document_filename_path_traversal_is_rejected():
    with pytest.raises(DocumentProcessingError) as exc:
        analyze_document(
            b"%PDF-1.4\n%%EOF\n",
            filename="../private/secret.pdf",
            mime_type="application/pdf",
            max_file_bytes=1024,
            max_pages=10,
        )
    assert exc.value.code == "UNSUPPORTED_DOCUMENT_TYPE"
    assert "path" in exc.value.detail.lower()


def test_document_surface_has_no_arbitrary_local_path_field():
    payload = {
        "filename": "demo.pdf",
        "mime_type": "application/pdf",
        "content_base64": base64.b64encode(b"%PDF-1.4\n%%EOF\n").decode("ascii"),
        "path": r"C:\\private\\secret.pdf",
    }
    with pytest.raises(ValidationError):
        DocumentAnalyzeRequest.model_validate(payload)


def test_document_file_byte_limit_fails_closed_before_parser():
    with pytest.raises(DocumentProcessingError) as exc:
        analyze_document(
            b"%PDF-" + b"x" * 2048,
            filename="demo.pdf",
            mime_type="application/pdf",
            max_file_bytes=1024,
            max_pages=10,
        )
    assert exc.value.code == "DOCUMENT_TOO_LARGE"


def test_diagram_surface_forbids_command_execution_fields():
    payload = {
        "diagram_type": "PROJECT_WORKFLOW",
        "workflow_id": "wf.secure",
        "stage_references": {"CRM": "crm:1"},
        "command": "calc.exe",
    }
    with pytest.raises(ValidationError):
        DiagramGenerateRequest.model_validate(payload)


def test_invalid_crs_fails_without_local_path_access():
    with pytest.raises(ValueError):
        gis.get_map_bbox(
            __import__("app.platform.gis", fromlist=["MapBBoxRequest"]).MapBBoxRequest(
                geometry=_simple_projected_polygon(),
                crs="file:///etc/passwd",
            )
        )


def test_status_and_capability_surfaces_do_not_return_configured_secrets(monkeypatch):
    sentinels = {
        "api_token": "SENTINEL_API_TOKEN_17",
        "google_solar_api_key": "SENTINEL_SOLAR_KEY_17",
        "google_service_account_json": "SENTINEL_SERVICE_JSON_17",
        "ocr_service_token": "SENTINEL_OCR_TOKEN_17",
    }
    secured = replace(settings, **sentinels)
    monkeypatch.setattr(__import__("app.security", fromlist=["settings"]), "settings", secured)
    monkeypatch.setattr(google_solar, "settings", secured)
    monkeypatch.setattr(earth_engine, "settings", secured)

    combined = {
        "security": security_status(),
        "google_solar": google_solar.status(),
        "earth_engine": earth_engine.status(),
    }
    serialized = json.dumps(combined, sort_keys=True)
    for secret in sentinels.values():
        assert secret not in serialized

    from app.mcp_server import get_capabilities

    capability_text = json.dumps(get_capabilities(), sort_keys=True, default=str)
    for secret in sentinels.values():
        assert secret not in capability_text


def _auth_headers() -> dict[str, str]:
    return (
        {"Authorization": f"Bearer {settings.api_token}"}
        if settings.api_token
        else {}
    )


def test_engineering_rest_sanitizes_internal_valueerror(monkeypatch):
    from app.services import api_surface

    def explode(_data):
        raise ValueError(r"C:\private\secret\file.txt credential=do-not-leak")

    monkeypatch.setattr(api_surface, "diagram_generate", explode)
    response = REST_CLIENT.post(
        "/v1/diagrams/generate",
        json={
            "diagram_type": "PROJECT_WORKFLOW",
            "workflow_id": "wf.secure",
            "stage_references": {"CRM": "crm:1"},
        },
        headers=_auth_headers(),
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid engineering request"
    assert "private" not in response.text.lower()
    assert "credential" not in response.text.lower()
    assert "do-not-leak" not in response.text


def test_site_rest_sanitizes_internal_valueerror(monkeypatch):
    def explode(_data):
        raise ValueError("/srv/private/provider.json token=do-not-leak")

    monkeypatch.setattr(gis, "get_map_bbox", explode)
    response = REST_CLIENT.post(
        "/v1/gis/map-bbox",
        json={"latitude": 35.7, "longitude": 51.4, "radius_m": 100.0},
        headers=_auth_headers(),
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid site request"
    assert "private" not in response.text.lower()
    assert "token" not in response.text.lower()
    assert "do-not-leak" not in response.text


def test_safe_public_error_codes_remain_actionable():
    from app.security import safe_public_error_detail

    assert (
        safe_public_error_detail(
            ValueError("GEOMETRY_VERTEX_LIMIT_EXCEEDED"),
            "fallback",
        )
        == "GEOMETRY_VERTEX_LIMIT_EXCEEDED"
    )
    assert (
        safe_public_error_detail(
            ValueError("INVALID_GEOMETRY_TYPE:GeometryCollection"),
            "fallback",
        )
        == "INVALID_GEOMETRY_TYPE:GeometryCollection"
    )
    assert safe_public_error_detail(ValueError("SECRET_TOKEN"), "fallback") == "fallback"
