"""Security policy primitives for provider/visual asset integration."""
from __future__ import annotations

import re
from pathlib import PurePath


ALLOWED_IMAGE_MIME_TYPES = {
    "image/png",
    "image/jpeg",
    "image/webp",
    "image/svg+xml",
}
ALLOWED_DOCUMENT_MIME_TYPES = {"application/pdf"}
ALLOWED_MIME_TYPES = ALLOWED_IMAGE_MIME_TYPES | ALLOWED_DOCUMENT_MIME_TYPES

SAFE_ASSET_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,255}$")
SAFE_FILENAME = re.compile(r"^[A-Za-z0-9_.() -]{1,255}$")


def validate_mime_type(mime_type: str) -> str:
    value = mime_type.strip().lower()
    if value not in ALLOWED_MIME_TYPES:
        raise ValueError("UNSUPPORTED_MIME_TYPE")
    return value


def validate_managed_asset_id(asset_id: str) -> str:
    if not SAFE_ASSET_ID.fullmatch(asset_id):
        raise ValueError("UNSAFE_ASSET_ID")
    if "/" in asset_id or "\\" in asset_id:
        raise ValueError("FILESYSTEM_PATH_NOT_ALLOWED")
    return asset_id


def validate_safe_filename(filename: str) -> str:
    if not SAFE_FILENAME.fullmatch(filename):
        raise ValueError("UNSAFE_FILENAME")
    if filename in {".", ".."} or PurePath(filename).name != filename:
        raise ValueError("PATH_TRAVERSAL_NOT_ALLOWED")
    return filename


def reject_external_reference(value: str) -> str:
    stripped = value.strip()
    lower = stripped.lower()
    if (
        lower.startswith(("http://", "https://", "file://", "\\\\", "/", "../", "..\\"))
        or re.match(r"^[a-zA-Z]:[\\/]", stripped)
    ):
        raise ValueError("ARBITRARY_EXTERNAL_REFERENCE_NOT_ALLOWED")
    return validate_managed_asset_id(stripped)


def sanitize_provider_error(error: object) -> dict[str, str]:
    text = str(error)
    lowered = text.lower()
    code = "ADOBE_PROVIDER_ERROR"
    if "timeout" in lowered:
        code = "ADOBE_PROVIDER_TIMEOUT"
    elif "auth" in lowered or "401" in lowered or "403" in lowered:
        code = "ADOBE_PROVIDER_AUTH_REQUIRED"
    elif "unsupported" in lowered:
        code = "ADOBE_PROVIDER_UNSUPPORTED"
    return {
        "error_code": code,
        "message": "Adobe provider operation failed",
    }
