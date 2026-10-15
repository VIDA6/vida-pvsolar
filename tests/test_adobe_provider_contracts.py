from __future__ import annotations

import pytest

from app.adapters.adobe.models import capability_snapshot
from app.adapters.adobe.security import (
    reject_external_reference,
    sanitize_provider_error,
    validate_managed_asset_id,
    validate_mime_type,
    validate_safe_filename,
)


def test_capability_snapshot_preserves_provider_boundaries():
    rows = {row["capability_id"]: row for row in capability_snapshot()}

    assert rows["adobe.chatgpt.image_processing"]["static_maturity"] == "FOUNDATION_ONLY"
    assert rows["adobe.chatgpt.image_processing"]["readiness"] == "AVAILABLE_IN_CHAT_CONNECTOR"

    assert rows["adobe.chatgpt.acrobat_pdf"]["static_maturity"] == "FOUNDATION_ONLY"
    assert rows["adobe.chatgpt.express"]["static_maturity"] == "FOUNDATION_ONLY"

    assert rows["adobe.photoshop.desktop"]["static_maturity"] == "HOST_REQUIRED"
    assert rows["adobe.photoshop.desktop"]["readiness"] == "HOST_REQUIRED"
    assert rows["adobe.acrobat.desktop"]["static_maturity"] == "HOST_REQUIRED"

    assert rows["adobe.vida_backend_api"]["static_maturity"] == "NOT_IMPLEMENTED"
    assert rows["adobe.vida_backend_api"]["readiness"] == "BACKEND_UNAVAILABLE"


def test_connector_readiness_does_not_upgrade_backend_maturity():
    rows = {row["capability_id"]: row for row in capability_snapshot()}

    connector = rows["adobe.chatgpt.image_processing"]
    backend = rows["adobe.vida_backend_api"]

    assert connector["readiness"] == "AVAILABLE_IN_CHAT_CONNECTOR"
    assert connector["static_maturity"] == "FOUNDATION_ONLY"
    assert backend["static_maturity"] == "NOT_IMPLEMENTED"


@pytest.mark.parametrize(
    "value",
    [
        "../secret",
        "..\\secret",
        "C:\\secret\\file.pdf",
        "/etc/passwd",
        "https://example.com/file.pdf",
        "http://example.com/file.pdf",
        "file:///tmp/a.pdf",
        "\\\\server\\share\\file.pdf",
    ],
)
def test_security_rejects_arbitrary_paths_urls_and_unc(value):
    with pytest.raises(ValueError):
        reject_external_reference(value)


def test_security_allows_only_managed_ids_and_allowlisted_mime_types():
    assert validate_managed_asset_id("asset.photo:123") == "asset.photo:123"
    assert validate_mime_type("image/png") == "image/png"
    assert validate_mime_type(" IMAGE/JPEG ") == "image/jpeg"
    assert validate_mime_type("application/pdf") == "application/pdf"

    with pytest.raises(ValueError, match="UNSUPPORTED_MIME_TYPE"):
        validate_mime_type("application/x-photoshop")
    with pytest.raises(ValueError):
        validate_managed_asset_id("asset/path")
    with pytest.raises(ValueError):
        validate_managed_asset_id("asset\\path")


def test_safe_filename_is_basename_only():
    assert validate_safe_filename("report-r01.pdf") == "report-r01.pdf"
    assert validate_safe_filename("PV Layout (Rev A).pdf") == "PV Layout (Rev A).pdf"

    for value in ("../report.pdf", "..\\report.pdf", "/tmp/report.pdf", "C:\\tmp\\report.pdf"):
        with pytest.raises(ValueError):
            validate_safe_filename(value)


@pytest.mark.parametrize(
    ("raw", "expected_code"),
    [
        ("request timeout after 30s", "ADOBE_PROVIDER_TIMEOUT"),
        ("401 Authorization Bearer SECRET_TOKEN", "ADOBE_PROVIDER_AUTH_REQUIRED"),
        ("403 auth denied", "ADOBE_PROVIDER_AUTH_REQUIRED"),
        ("unsupported operation", "ADOBE_PROVIDER_UNSUPPORTED"),
        ("provider exploded", "ADOBE_PROVIDER_ERROR"),
    ],
)
def test_provider_error_is_sanitized(raw, expected_code):
    safe = sanitize_provider_error(raw)
    assert safe["error_code"] == expected_code
    assert safe["message"] == "Adobe provider operation failed"
    assert "SECRET_TOKEN" not in safe["message"]
    assert "http" not in safe["message"].lower()


def test_capability_snapshot_does_not_claim_runtime_execution():
    rows = {row["capability_id"]: row for row in capability_snapshot()}

    assert "Vida backend runtime" in rows["adobe.chatgpt.image_processing"]["limitations"][0]
    assert any(
        "No backend Adobe credential/API integration" in item
        for item in rows["adobe.vida_backend_api"]["limitations"]
    )
