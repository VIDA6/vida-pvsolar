from __future__ import annotations

import base64
import io
import json
from dataclasses import replace

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from pydantic import ValidationError
from pypdf import PdfWriter

from app.config import settings
from app.mcp_server import get_capabilities
from app.platform.api_surface import DocumentAnalyzeRequest
from app.platform.document_intelligence import DocumentProcessingError
from app.platform.gis import GeometryValidationRequest, MapBBoxRequest
from app.plugin_compatibility import compatibility_payload
import app.security as security_module
from app.security import RequestSizeLimitMiddleware, security_status
from app.services import api_surface, earth_engine, gis, google_solar
from app.services.document_intelligence import analyze_document


def _simple_polygon():
    return {
        "type": "Polygon",
        "coordinates": [[
            [500000.0, 3900000.0],
            [500010.0, 3900000.0],
            [500010.0, 3900010.0],
            [500000.0, 3900010.0],
            [500000.0, 3900000.0],
        ]],
    }


def test_typed_models_reject_nan_and_infinity():
    with pytest.raises(ValidationError):
        MapBBoxRequest(latitude=float("nan"), longitude=51.4, radius_m=100)
    with pytest.raises(ValidationError):
        MapBBoxRequest(latitude=35.7, longitude=float("inf"), radius_m=100)


def test_raw_geojson_nonfinite_coordinate_is_rejected():
    geometry = _simple_polygon()
    geometry["coordinates"][0][1][0] = float("nan")
    result = gis.validate_geometry(
        GeometryValidationRequest(geometry=geometry, crs="EPSG:32639")
    )
    assert result.valid is False
    assert result.errors == ["UNSAFE_GEOMETRY_METADATA"]


def test_geometry_vertex_limit_is_actually_enforced(monkeypatch):
    monkeypatch.setattr(
        gis,
        "settings",
        replace(gis.settings, gis_max_coordinates=100),
    )
    geometry = {
        "type": "LineString",
        "coordinates": [[float(i), 0.0] for i in range(101)],
    }
    result = gis.validate_geometry(
        GeometryValidationRequest(
            geometry=geometry,
            crs="EPSG:32639",
        )
    )
    assert result.valid is False
    assert "GEOMETRY_VERTEX_LIMIT_EXCEEDED" in result.errors


def test_geometry_nesting_limit_is_enforced_before_shapely():
    geometry = {"type": "Point", "coordinates": [0.0, 0.0]}
    for _ in range(32):
        geometry = {"type": "GeometryCollection", "geometries": [geometry]}
    result = gis.validate_geometry(
        GeometryValidationRequest(geometry=geometry, crs="EPSG:4326")
    )
    assert result.valid is False
    assert any(
        code in result.errors
        for code in ("GEOMETRY_NESTING_LIMIT_EXCEEDED", "UNSAFE_GEOMETRY_METADATA")
    )


def test_invalid_crs_fails_closed():
    with pytest.raises(ValueError, match="UNSUPPORTED_CRS"):
        gis.get_map_bbox(
            MapBBoxRequest(
                geometry=_simple_polygon(),
                crs="NOT_A_CRS",
            )
        )


def test_document_filename_rejects_path_traversal_and_absolute_paths():
    payload = base64.b64encode(b"%PDF-1.4\n%%EOF").decode("ascii")
    for filename in ("../secret.pdf", "/etc/passwd", r"C:\Windows\secret.pdf"):
        request = DocumentAnalyzeRequest(
            filename=filename,
            mime_type="application/pdf",
            content_base64=payload,
        )
        with pytest.raises(DocumentProcessingError) as exc:
            api_surface.document_analyze(request)
        assert exc.value.code == "UNSUPPORTED_DOCUMENT_TYPE"


def test_document_base64_must_be_canonical():
    request = DocumentAnalyzeRequest(
        filename="safe.pdf",
        mime_type="application/pdf",
        content_base64="!!!!",
    )
    with pytest.raises(ValueError, match="valid canonical base64"):
        api_surface.document_analyze(request)


def test_document_byte_limit_fails_before_ocr_or_parser():
    with pytest.raises(DocumentProcessingError) as exc:
        analyze_document(
            b"x" * 1025,
            filename="safe.png",
            mime_type="image/png",
            max_file_bytes=1024,
            max_pages=1,
        )
    assert exc.value.code == "DOCUMENT_TOO_LARGE"


def test_document_page_limit_is_enforced():
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    writer.add_blank_page(width=100, height=100)
    stream = io.BytesIO()
    writer.write(stream)

    with pytest.raises(DocumentProcessingError) as exc:
        analyze_document(
            stream.getvalue(),
            filename="two-pages.pdf",
            mime_type="application/pdf",
            max_file_bytes=1024 * 1024,
            max_pages=1,
            min_native_text_chars=1,
        )
    assert exc.value.code == "DOCUMENT_PAGE_LIMIT_EXCEEDED"


def test_request_body_size_middleware_rejects_oversize_payload():
    tiny = FastAPI()
    tiny.add_middleware(RequestSizeLimitMiddleware, max_body_bytes=1024)

    @tiny.post("/echo")
    async def echo(request: Request):
        body = await request.body()
        return {"size": len(body)}

    client = TestClient(tiny)
    response = client.post(
        "/echo",
        content=b"x" * 2048,
        headers={"content-type": "application/octet-stream"},
    )
    assert response.status_code == 413
    assert response.json()["detail"] == "Request body exceeds configured limit"


def test_provider_secrets_never_appear_in_status_or_capability_payloads(monkeypatch):
    sentinel_api = "SECRET_SENTINEL_GOOGLE_123"
    sentinel_dev = "SECRET_SENTINEL_API_TOKEN_456"
    sentinel_sa = '{"private_key":"SECRET_SENTINEL_PRIVATE_789"}'

    monkeypatch.setattr(
        google_solar,
        "settings",
        replace(google_solar.settings, google_solar_api_key=sentinel_api),
    )
    monkeypatch.setattr(
        earth_engine,
        "settings",
        replace(earth_engine.settings, google_service_account_json=sentinel_sa),
    )
    monkeypatch.setattr(
        security_module,
        "settings",
        replace(security_module.settings, api_token=sentinel_dev),
    )

    payload = {
        "capabilities": get_capabilities(),
        "security": security_status(),
        "plugin": compatibility_payload(),
    }
    encoded = json.dumps(payload, sort_keys=True, default=str)
    assert sentinel_api not in encoded
    assert sentinel_dev not in encoded
    assert "SECRET_SENTINEL_PRIVATE_789" not in encoded


def test_public_document_request_has_no_local_path_or_command_field():
    fields = set(DocumentAnalyzeRequest.model_fields)
    assert "path" not in fields
    assert "file_path" not in fields
    assert "local_path" not in fields
    assert "command" not in fields
    assert "executable" not in fields
