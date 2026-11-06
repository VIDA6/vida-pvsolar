"""User-owned chat files. Extraction uses the engines already in this repository.

PDF text uses pypdf through Document Intelligence. Images/scans use the configured
OCR service or an available private local engine. Nothing is shared between users.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import threading
from typing import Any

from openpyxl import load_workbook

from app.adapters.ocr import HttpOCRServiceAdapter
from app.adapters.local_ocr import LocalTesseractOCRAdapter, local_health
from app.platform.document_intelligence import DocumentProcessingError
from app.services.document_intelligence import analyze_document

from .db import iso, read, transaction
from .errors import PanelError
from .security import new_token

_TEXT_CAP = 6000
_ROW_CAP = 200
_COL_CAP = 30
_EXTRACTION_LOCKS = [threading.Lock() for _ in range(64)]


def max_bytes() -> int:
    raw = os.getenv("VIDA_PANEL_FILE_MAX_BYTES", str(8 * 1024 * 1024)).strip()
    try:
        panel_cap = int(raw)
    except ValueError:
        panel_cap = 8 * 1024 * 1024
    document_raw = os.getenv("VIDA_DOCUMENT_MAX_FILE_BYTES", str(20 * 1024 * 1024)).strip()
    try:
        document_cap = int(document_raw)
    except ValueError:
        document_cap = 20 * 1024 * 1024
    return max(1024, min(panel_cap, document_cap))


def capability() -> dict[str, Any]:
    ocr = bool(os.getenv("VIDA_OCR_SERVICE_URL", "").strip()) or local_health(
        os.getenv("VIDA_OCR_TESSDATA_DIR", "").strip()).status == "OCR_AVAILABLE"
    return {
        "pdf": True,
        "text": True,
        "csv": True,
        "xlsx": True,
        "png": True,
        "jpeg": True,
        "webp_storage": True,
        "image_text": ocr,
        "max_bytes": max_bytes(),
        "isolated_by_user": True,
    }


def capability_diagnostic() -> dict[str, Any]:
    """Admin view. Setting names are not part of the public status or a file warning."""
    return {
        **capability(),
        "ocr_setting": "VIDA_OCR_SERVICE_URL",
        "max_bytes_setting": "VIDA_PANEL_FILE_MAX_BYTES",
        "local_ocr": local_health(os.getenv("VIDA_OCR_TESSDATA_DIR", "").strip()).model_dump(),
        "diagnostic": "VIDA_OCR_SERVICE_URL و VIDA_OCR_SERVICE_TOKEN برای HTTP OCR؛ "
            "در غیر این صورت Tesseract محلی با fas+eng و Poppler لازم است. "
            "VIDA_OCR_TESSDATA_DIR مسیر اختیاری دادهٔ زبان محلی است.",
    }


def _kind(filename: str, payload: bytes) -> tuple[str, str]:
    name = (filename or "").lower()
    if name.endswith(".pdf") and payload.startswith(b"%PDF"):
        return "pdf", "application/pdf"
    if name.endswith(".csv"):
        return "csv", "text/csv"
    if name.endswith(".txt") or name.endswith(".md"):
        return "text", "text/plain"
    if name.endswith(".xlsx") and payload.startswith(b"PK"):
        return "xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    if name.endswith(".png") and payload.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png", "image/png"
    if name.endswith((".jpg", ".jpeg")) and payload.startswith(b"\xff\xd8"):
        return "jpeg", "image/jpeg"
    if name.endswith(".webp") and payload[:4] == b"RIFF" and payload[8:12] == b"WEBP":
        return "webp", "image/webp"
    raise PanelError(
        415,
        "FILE_TYPE_REJECTED",
        "فقط PDF، متن، CSV، Excel و تصویر PNG یا JPEG یا WebP پذیرفته می‌شود.",
    )


def _ocr_adapter():
    url = os.getenv("VIDA_OCR_SERVICE_URL", "").strip()
    if not url:
        directory = os.getenv("VIDA_OCR_TESSDATA_DIR", "").strip()
        if local_health(directory).status != "OCR_AVAILABLE":
            return None
        return LocalTesseractOCRAdapter(tessdata_dir=directory, timeout_seconds=30, max_pages=20)
    return HttpOCRServiceAdapter(url, token=os.getenv("VIDA_OCR_SERVICE_TOKEN", "").strip())


def _unread(detail: str, warnings: list[str] | None = None) -> dict[str, Any]:
    return {
        "status": "UNREAD",
        "text": "",
        "warnings": warnings or [detail],
        "units_note": "واحدی از این فایل استخراج نشد.",
    }


def _cap(text: str, warnings: list[str]) -> str:
    if len(text) <= _TEXT_CAP:
        return text
    warnings.append("فقط بخشی از متن فایل در گفتگو گذاشته شد.")
    return text[:_TEXT_CAP]


def _from_document(payload: bytes, filename: str, mime: str) -> dict[str, Any]:
    warnings: list[str] = []
    try:
        analyzed = analyze_document(
            payload,
            filename=filename,
            mime_type=mime,
            ocr=_ocr_adapter(),
            max_file_bytes=max_bytes(),
            min_native_text_chars=1,
            max_pages=min(20, int(os.getenv("VIDA_DOCUMENT_MAX_PAGES", "20"))),
        )
    except DocumentProcessingError as exc:
        if exc.code == "OCR_UNAVAILABLE":
            return {**_unread("خواندن تصویر یا بخش اسکن‌شده فعلاً ممکن نشد. دوباره تلاش کنید."),
                    "retryable": True}
        return _unread("متن این فایل استخراج نشد.")
    extraction = analyzed.extraction
    warnings.extend(str(item) for item in extraction.warnings)
    if not any(page.text.strip() for page in extraction.pages):
        return {**_unread("خواندن این بخش ممکن نشد."), "ocr_used": bool(extraction.ocr_used),
                "pages": [{"page": page.page, "method": page.method, "confidence": page.confidence}
                          for page in extraction.pages]}
    if extraction.ocr_used:
        warnings.append("متن استخراج شد؛ اعداد، واحدها و مدل تجهیزاتِ خوانده‌شده با OCR پیش از محاسبه باید تأیید شوند.")
    text = _cap(analyzed.markdown or "", warnings)
    if text.strip() and len(text.strip()) < 80:
        warnings.append("متن استخراج‌شده کوتاه است و ممکن است بخشی از صفحه نباشد.")
    status = "READ" if text.strip() else "UNREAD"
    if warnings and status == "READ":
        status = "PARTIAL"
    if not text.strip() and not warnings:
        warnings.append("متن قابل استفاده‌ای در این فایل پیدا نشد.")
    return {
        "status": status,
        "text": text,
        "warnings": warnings,
        "units_note": "عددها و واحدهای نقل‌شده از خود فایل هستند و تبدیل نشده‌اند.",
        "ocr_used": bool(extraction.ocr_used),
        "requires_confirmation": bool(extraction.ocr_used),
        "pages": [{"page": page.page, "method": page.method, "confidence": page.confidence}
                  for page in extraction.pages],
    }


def _from_text(payload: bytes) -> dict[str, Any]:
    warnings: list[str] = []
    try:
        text = payload.decode("utf-8")
    except UnicodeDecodeError:
        text = payload.decode("utf-8", errors="replace")
        warnings.append("بخشی از نویسه‌ها قابل خواندن نبود و جایگزین شد.")
    text = _cap(text.strip(), warnings)
    status = "PARTIAL" if warnings else "READ"
    if not text:
        return _unread("متن فایل خالی بود.")
    return {
        "status": status,
        "text": text,
        "warnings": warnings,
        "units_note": "واحدها فقط اگر در متن آمده باشند نقل می‌شوند و تبدیل نمی‌شوند.",
    }


def _from_csv(payload: bytes) -> dict[str, Any]:
    decoded = _from_text(payload)
    if decoded["status"] == "UNREAD":
        return decoded
    warnings = list(decoded["warnings"])
    rows: list[list[str]] = []
    try:
        for index, row in enumerate(csv.reader(io.StringIO(decoded["text"]))):
            if index >= _ROW_CAP:
                warnings.append("فقط ۲۰۰ ردیف اول CSV خوانده شد.")
                break
            rows.append([cell.strip() for cell in row[:_COL_CAP]])
    except csv.Error:
        warnings.append("ساختار CSV ناقص بود و فقط متن خام نگه داشته شد.")
        rows = []
    preview = "\n".join(", ".join(row) for row in rows)
    return {
        "status": "PARTIAL" if warnings else "READ",
        "text": _cap(preview or decoded["text"], warnings),
        "warnings": warnings,
        "units_note": "سرستون‌ها به‌عنوان برچسب آمده‌اند. واحدها تبدیل نشده‌اند.",
    }


def _from_xlsx(payload: bytes) -> dict[str, Any]:
    warnings: list[str] = []
    try:
        workbook = load_workbook(io.BytesIO(payload), read_only=True, data_only=True)
    except Exception:
        return _unread("فایل Excel باز نشد.")
    lines: list[str] = []
    try:
        for sheet_index, sheet in enumerate(workbook.worksheets):
            if sheet_index >= 3:
                warnings.append("فقط سه برگه اول Excel خوانده شد.")
                break
            lines.append(f"# {sheet.title}")
            for row_index, row in enumerate(sheet.iter_rows(values_only=True)):
                if row_index >= _ROW_CAP:
                    warnings.append(f"فقط ۲۰۰ ردیف اول برگه {sheet.title} خوانده شد.")
                    break
                cells = []
                for value in list(row)[:_COL_CAP]:
                    if value is None:
                        cells.append("")
                    else:
                        cells.append(str(value).strip())
                if any(cells):
                    lines.append(", ".join(cells))
    finally:
        workbook.close()
    text = _cap("\n".join(lines).strip(), warnings)
    if not text:
        return _unread("برگه‌های Excel متنی نداشتند.", warnings)
    return {
        "status": "PARTIAL" if warnings else "READ",
        "text": text,
        "warnings": warnings,
        "units_note": "عددهای Excel بدون تبدیل واحد نقل شده‌اند.",
    }


def extract(filename: str, payload: bytes) -> tuple[str, dict[str, Any]]:
    kind, mime = _kind(filename, payload)
    if kind == "csv":
        body = _from_csv(payload)
    elif kind == "text":
        body = _from_text(payload)
    elif kind == "xlsx":
        body = _from_xlsx(payload)
    elif kind == "webp":
        if _ocr_adapter() is None:
            body = _unread("خواندن متن این بخش روی این سرور ممکن نشد.")
        else:
            from PIL import Image
            try:
                with Image.open(io.BytesIO(payload)) as image:
                    if image.width * image.height > 25_000_000 or getattr(image, "n_frames", 1) != 1:
                        return mime, _unread("ابعاد یا تعداد فریم‌های تصویر از حد مجاز بیشتر است.")
                    output = io.BytesIO()
                    image.convert("RGB").save(output, format="PNG")
                body = _from_document(output.getvalue(), filename + ".png", "image/png")
            except Exception:
                body = _unread("خواندن این بخش ممکن نشد.")
    elif kind in {"png", "jpeg"} and _ocr_adapter() is None:
        body = _unread("متن تصویر خوانده نشد. خواندن متن تصویر روی این سرور فعال نیست.")
    else:
        body = _from_document(payload, filename, mime)
    return mime, body


def store(user_id: str, filename: str, payload: bytes) -> dict[str, Any]:
    digest = hashlib.sha256(bytes(payload)).hexdigest() if isinstance(payload, (bytes, bytearray)) else ""
    # Fixed stripes bound memory while serializing duplicate uploads per owner/content.
    with _EXTRACTION_LOCKS[hash((user_id, digest)) % len(_EXTRACTION_LOCKS)]:
        return _store_locked(user_id, filename, payload)


def _store_locked(user_id: str, filename: str, payload: bytes) -> dict[str, Any]:
    if not isinstance(payload, (bytes, bytearray)) or not payload:
        raise PanelError(422, "FILE_EMPTY", "فایل خالی است.")
    payload = bytes(payload)
    limit = max_bytes()
    if len(payload) > limit:
        raise PanelError(413, "FILE_TOO_LARGE", "حجم فایل از حد مجاز بیشتر است.")
    safe_name = os.path.basename(filename or "").replace("\x00", "").strip()
    if not safe_name or len(safe_name) > 180:
        raise PanelError(422, "FILE_NAME_INVALID", "نام فایل قابل قبول نیست.")
    _kind(safe_name, payload)
    digest = hashlib.sha256(payload).hexdigest()
    with read() as connection:
        existing = connection.execute("SELECT media_type, extraction_json FROM assistant_files "
            "WHERE user_id = ? AND sha256 = ? AND filename = ? ORDER BY created_at DESC LIMIT 1",
            (user_id, digest, safe_name)).fetchone()
    body = None
    if existing:
        try:
            cached = json.loads(existing["extraction_json"])
            if (cached.get("extraction_version") == 2 and cached.get("status") in {"READ", "PARTIAL"}
                    and cached.get("text")):
                body = cached
        except (ValueError, TypeError, AttributeError):
            pass
    if body is None:
        mime, body = extract(safe_name, payload)
        body["extraction_version"] = 2
    else:
        mime = existing["media_type"]
    file_id = new_token()
    with transaction() as connection:
        connection.execute(
            """
            INSERT INTO assistant_files (
                id, user_id, filename, media_type, size_bytes, sha256, payload, extraction_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                file_id,
                user_id,
                safe_name,
                mime,
                len(payload),
                digest,
                payload,
                json.dumps(body, ensure_ascii=False),
                iso(),
            ),
        )
    return public_record(file_id, safe_name, mime, len(payload), body)


def public_record(file_id: str, filename: str, mime: str, size: int, body: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": file_id,
        "filename": filename,
        "media_type": mime,
        "size_bytes": size,
        "status": body.get("status"),
        "warnings": body.get("warnings") or [],
        "units_note": body.get("units_note") or "",
        "text_excerpt": (body.get("text") or "")[:500],
        "pages": body.get("pages") or [],
        "requires_confirmation": bool(body.get("requires_confirmation")),
    }


def load_for_user(user_id: str, file_id: str) -> dict[str, Any]:
    with read() as connection:
        row = connection.execute(
            """
            SELECT id, filename, media_type, size_bytes, extraction_json
            FROM assistant_files
            WHERE id = ? AND user_id = ?
            """,
            (file_id, user_id),
        ).fetchone()
    if row is None:
        raise PanelError(404, "FILE_NOT_FOUND", "این فایل در حساب شما نیست.")
    try:
        body = json.loads(row["extraction_json"])
    except json.JSONDecodeError:
        body = _unread("استخراج ذخیره‌شده قابل خواندن نبود.")
    if not isinstance(body, dict):
        body = _unread("استخراج ذخیره‌شده قابل خواندن نبود.")
    record = public_record(row["id"], row["filename"], row["media_type"], row["size_bytes"], body)
    record["text"] = body.get("text") or ""
    return record


def read_bytes(user_id: str, file_id: str) -> tuple[str, str, bytes]:
    with read() as connection:
        row = connection.execute(
            """
            SELECT filename, media_type, payload
            FROM assistant_files
            WHERE id = ? AND user_id = ?
            """,
            (file_id, user_id),
        ).fetchone()
    if row is None:
        raise PanelError(404, "FILE_NOT_FOUND", "این فایل در حساب شما نیست.")
    return row["filename"], row["media_type"], bytes(row["payload"])


def delete_owned(user_id: str, file_id: str) -> dict[str, Any]:
    with transaction() as connection:
        row = connection.execute(
            "SELECT id FROM assistant_files WHERE id = ? AND user_id = ?",
            (file_id, user_id),
        ).fetchone()
        if row is None:
            raise PanelError(404, "FILE_NOT_FOUND", "این فایل در حساب شما نیست.")
        connection.execute(
            "DELETE FROM assistant_files WHERE id = ? AND user_id = ?",
            (file_id, user_id),
        )
    return {"deleted": True, "id": file_id}
