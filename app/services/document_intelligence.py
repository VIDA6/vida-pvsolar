"""General read-only Document Intelligence v2 orchestration."""
from __future__ import annotations

import hashlib
import io
import re
from datetime import datetime, timezone
from pathlib import PurePath
from typing import Iterable

from ..adapters.ocr import OCRAdapter
from ..adapters.pdf_text import (
    PypdfNativeAdapter,
    extract_embedded_figures,
    extract_layout_tables,
)
from ..config import settings
from ..platform.document_intelligence import (
    DatasheetDetection,
    DocumentAnalysisResult,
    DocumentExtraction,
    DocumentMetadata,
    DocumentPage,
    DocumentProcessingError,
    DocumentTable,
    OCRPage,
    TableCell,
)

_SUPPORTED_MIME = {
    "application/pdf",
    "image/jpeg",
    "image/png",
    "image/tiff",
}

_TYPE_TERMS: dict[str, tuple[str, ...]] = {
    "PV_MODULE": (
        "pmax",
        "maximum power",
        "open circuit voltage",
        "voc",
        "maximum power voltage",
        "vmp",
        "short circuit current",
        "isc",
        "maximum power current",
        "imp",
        "module efficiency",
        "maximum system voltage",
    ),
    "INVERTER": (
        "inverter",
        "mppt",
        "maximum dc voltage",
        "max dc voltage",
        "rated ac power",
        "rated output power",
        "maximum input current",
        "startup voltage",
        "ac output voltage",
    ),
    "BATTERY": (
        "battery",
        "nominal voltage",
        "nominal energy",
        "usable energy",
        "depth of discharge",
        "dod",
        "cycle life",
        "bms",
        "state of charge",
    ),
}
_SECTION_HEADING = re.compile(r"^(?:\d+(?:\.\d+)*[.)]?\s+)?[A-Za-z][A-Za-z0-9 /&+()_-]{1,90}$")


def _safe_filename(filename: str) -> str:
    value = filename.strip()
    if not value or len(value) > 512 or "\x00" in value:
        raise DocumentProcessingError("UNSUPPORTED_DOCUMENT_TYPE", "Invalid document filename.")
    if PurePath(value).name != value or "/" in value or "\\" in value:
        raise DocumentProcessingError(
            "UNSUPPORTED_DOCUMENT_TYPE",
            "Document filename must not contain a path.",
        )
    return value


def _validate_payload(
    payload: bytes,
    *,
    filename: str,
    mime_type: str,
    max_file_bytes: int,
) -> str:
    safe_name = _safe_filename(filename)
    if mime_type not in _SUPPORTED_MIME:
        raise DocumentProcessingError(
            "UNSUPPORTED_DOCUMENT_TYPE",
            f"Unsupported document MIME type: {mime_type}.",
        )
    if not payload:
        raise DocumentProcessingError("DOCUMENT_EMPTY", "Document payload is empty.")
    if len(payload) > max_file_bytes:
        raise DocumentProcessingError(
            "DOCUMENT_TOO_LARGE",
            f"Document is {len(payload)} bytes; limit is {max_file_bytes}.",
        )
    return safe_name


def _ocr_pages(result, *, max_pages: int) -> list[DocumentPage]:
    if len(result.pages) > max_pages:
        raise DocumentProcessingError(
            "DOCUMENT_PAGE_LIMIT_EXCEEDED",
            f"OCR returned {len(result.pages)} pages; limit is {max_pages}.",
        )
    output: list[DocumentPage] = []
    for page in result.pages:
        blocks = sorted(page.blocks, key=lambda item: item.reading_order)
        text = "\n".join(block.text for block in blocks if block.text.strip()).strip()
        confidences = [block.confidence for block in blocks]
        confidence = (
            sum(confidences) / len(confidences)
            if confidences
            else result.mean_confidence
        )
        output.append(
            DocumentPage(
                page=page.page,
                text=text,
                method="OCR",
                confidence=confidence,
                blocks=blocks,
            )
        )
    if not output:
        raise DocumentProcessingError("DOCUMENT_EMPTY", "OCR returned no document pages.")
    return output


def _remap_ocr_page(page: DocumentPage, number: int) -> DocumentPage:
    page = page.model_copy(deep=True)
    page.page = number
    for block in page.blocks:
        block.page = number
        for line in block.lines:
            line.page = number
            for token in line.tokens:
                token.page = number
    return page


def _ocr_tables(pages: list[DocumentPage]) -> list[DocumentTable]:
    """Preserve repeated tab-separated OCR columns; do not infer absent cells."""
    tables = []
    for page in pages:
        if page.method != "OCR":
            continue
        rows = [line.split("\t") for line in page.text.splitlines() if "\t" in line]
        if len(rows) < 2 or len({len(row) for row in rows}) != 1:
            continue
        tables.append(DocumentTable(page=page.page, table_index=0, cells=[
            TableCell(page=page.page, table_index=0, row=i, column=j, text=text,
                      confidence=page.confidence, extraction_method="OCR")
            for i, row in enumerate(rows) for j, text in enumerate(row)]))
    return tables


def _looks_heading(line: str) -> bool:
    stripped = line.strip()
    if len(stripped) < 2 or len(stripped) > 100:
        return False
    if stripped.endswith((".", ";", ",", ":")):
        return False
    if stripped.isupper() and any(ch.isalpha() for ch in stripped):
        return True
    if re.match(r"^\d+(?:\.\d+)*[.)]?\s+\S", stripped):
        return True
    return bool(_SECTION_HEADING.match(stripped) and len(stripped.split()) <= 8)


def _markdown_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("|", "\\|").strip()


def _table_markdown(table: DocumentTable) -> list[str]:
    max_row = max(cell.row for cell in table.cells)
    max_col = max(cell.column for cell in table.cells)
    grid = [["" for _ in range(max_col + 1)] for _ in range(max_row + 1)]
    for cell in table.cells:
        grid[cell.row][cell.column] = _markdown_escape(cell.text)
    if not grid:
        return []
    rows = ["| " + " | ".join(row) + " |" for row in grid]
    separator = "| " + " | ".join("---" for _ in grid[0]) + " |"
    return [rows[0], separator, *rows[1:]]


def render_markdown(extraction: DocumentExtraction) -> str:
    parts: list[str] = [
        f"# Document: {_markdown_escape(extraction.document.filename)}",
        "",
    ]
    tables_by_page: dict[int, list[DocumentTable]] = {}
    for table in extraction.tables:
        tables_by_page.setdefault(table.page, []).append(table)
    figures_by_page: dict[int, list] = {}
    for figure in extraction.figures:
        figures_by_page.setdefault(figure.page, []).append(figure)

    for page in extraction.pages:
        parts.extend([f"<!-- page:{page.page} -->", f"## Page {page.page}", ""])
        paragraph: list[str] = []

        def flush() -> None:
            if paragraph:
                parts.append(" ".join(paragraph).strip())
                parts.append("")
                paragraph.clear()

        for raw_line in page.text.splitlines():
            line = raw_line.strip()
            if not line:
                flush()
                continue
            if _looks_heading(line):
                flush()
                parts.extend([f"### {_markdown_escape(line)}", ""])
            else:
                paragraph.append(_markdown_escape(line))
        flush()

        for table in sorted(
            tables_by_page.get(page.page, []),
            key=lambda item: item.table_index,
        ):
            parts.extend([f"### Table {table.table_index + 1}", ""])
            parts.extend(_table_markdown(table))
            parts.append("")

        for figure in sorted(
            figures_by_page.get(page.page, []),
            key=lambda item: item.figure_index,
        ):
            label = figure.caption or f"Figure {figure.figure_index + 1}"
            parts.append(
                f"[{_markdown_escape(label)}]({_markdown_escape(figure.artifact_reference)})"
            )
            parts.append("")

    return "\n".join(parts).rstrip() + "\n"


def _normalized_text(pages: Iterable[DocumentPage]) -> str:
    return "\n".join(page.text for page in pages).casefold()


def _exact_candidate(text: str, candidates: list[str] | None) -> str | None:
    if not candidates:
        return None
    matches = [
        candidate.strip()
        for candidate in candidates
        if candidate.strip() and candidate.strip().casefold() in text
    ]
    if not matches:
        return None
    # Longest exact text match wins deterministically; ambiguous equal-length
    # matches remain unresolved.
    matches = sorted(set(matches), key=lambda item: (-len(item), item.casefold()))
    if len(matches) > 1 and len(matches[0]) == len(matches[1]):
        return None
    return matches[0]


def detect_datasheet(
    extraction: DocumentExtraction,
    *,
    manufacturer_candidates: list[str] | None = None,
    model_candidates: list[str] | None = None,
) -> DatasheetDetection:
    text = _normalized_text(extraction.pages)
    scores: dict[str, list[str]] = {}
    for equipment_type, terms in _TYPE_TERMS.items():
        matched = sorted({term for term in terms if term in text})
        scores[equipment_type] = matched

    ranking = sorted(
        scores,
        key=lambda key: (-len(scores[key]), key),
    )
    best = ranking[0]
    best_count = len(scores[best])
    tied = len(ranking) > 1 and len(scores[ranking[1]]) == best_count

    manufacturer = _exact_candidate(text, manufacturer_candidates)
    model = _exact_candidate(text, model_candidates)

    evidence: list[str] = []
    first_line = next(
        (line.strip() for page in extraction.pages for line in page.text.splitlines() if line.strip()),
        "",
    )
    if first_line:
        evidence.append(f"document_title_or_first_line:{first_line[:160]}")
    evidence.extend(f"parameter_label:{term}" for term in scores[best])
    if manufacturer:
        evidence.append(f"manufacturer_match:{manufacturer}")
    if model:
        evidence.append(f"model_match:{model}")

    likely = best_count >= 3 and not tied
    equipment_type = best if likely else "UNKNOWN"
    # Rule coverage is transparent, deterministic, and explicitly not calibrated.
    denominator = max(1, len(_TYPE_TERMS[best]))
    confidence = min(1.0, best_count / denominator)
    if manufacturer:
        confidence = min(1.0, confidence + 0.10)
    if model:
        confidence = min(1.0, confidence + 0.10)

    warnings = [
        "Datasheet detection confidence is deterministic rule coverage, not a calibrated probability."
    ]
    if tied and best_count:
        warnings.append("Equipment-type label evidence is tied across multiple classes.")
    if not manufacturer_candidates:
        warnings.append("Manufacturer candidates were not supplied; manufacturer remains unresolved.")
    if not model_candidates:
        warnings.append("Model candidates were not supplied; model remains unresolved.")

    return DatasheetDetection(
        is_likely_datasheet=likely,
        equipment_type=equipment_type,
        manufacturer=manufacturer,
        model=model,
        evidence=evidence,
        confidence=confidence,
        warnings=warnings,
    )


def _structured_json(extraction: DocumentExtraction) -> dict:
    data = extraction.model_dump(mode="json")
    return {
        "schema_version": "1.0",
        "document": data["document"],
        "pages": data["pages"],
        "tables": data["tables"],
        "figures": data["figures"],
        "native_text_used": data["native_text_used"],
        "layout_reconstruction_used": data["layout_reconstruction_used"],
        "table_extraction_used": data["table_extraction_used"],
        "ocr_used": data["ocr_used"],
        "ocr_status": data["ocr_status"],
        "extraction_methods": data["extraction_methods"],
        "warnings": data["warnings"],
    }


def analyze_document(
    payload: bytes,
    *,
    filename: str,
    mime_type: str,
    ocr: OCRAdapter | None = None,
    manufacturer_candidates: list[str] | None = None,
    model_candidates: list[str] | None = None,
    max_file_bytes: int | None = None,
    max_pages: int | None = None,
    min_native_text_chars: int | None = None,
) -> DocumentAnalysisResult:
    max_file_bytes = (
        settings.document_max_file_bytes
        if max_file_bytes is None
        else max_file_bytes
    )
    max_pages = settings.document_max_pages if max_pages is None else max_pages
    min_native_text_chars = (
        settings.document_native_text_min_chars
        if min_native_text_chars is None
        else min_native_text_chars
    )
    if max_file_bytes < 1024:
        raise ValueError("max_file_bytes must be at least 1024")
    if not 1 <= max_pages <= 1000:
        raise ValueError("max_pages must be between 1 and 1000")
    if min_native_text_chars < 1:
        raise ValueError("min_native_text_chars must be positive")

    safe_name = _validate_payload(
        payload,
        filename=filename,
        mime_type=mime_type,
        max_file_bytes=max_file_bytes,
    )
    digest = hashlib.sha256(payload).hexdigest()
    warnings: list[str] = []
    tables: list[DocumentTable] = []
    figures = []
    native_text_used = False
    table_extraction_used = False
    layout_reconstruction_used = False
    ocr_used = False
    extraction_methods: list[str] = []

    if mime_type == "application/pdf":
        native = PypdfNativeAdapter().extract(payload, max_pages=max_pages)
        native_char_count = sum(len(page.text.strip()) for page in native)
        tables = extract_layout_tables(native)
        figures = extract_embedded_figures(payload, max_pages=max_pages)
        table_extraction_used = bool(tables)
        native_text_used = native_char_count > 0

        pages = [DocumentPage(page=item.page, text=item.text.strip(), method="NATIVE_TEXT",
                              confidence=1.0 if item.text.strip() else 0) for item in native]
        missing = [item.page for item in native if len(item.text.strip()) < min_native_text_chars]
        if native_text_used:
            extraction_methods.append("NATIVE_TEXT")
        if tables:
            extraction_methods.append("TABLE_EXTRACTION")
        ocr_status = "OCR_NOT_CHECKED" if ocr is not None else "OCR_UNAVAILABLE"
        if missing:
            try:
                if ocr is None or ocr.health().status != "OCR_AVAILABLE":
                    raise DocumentProcessingError("OCR_UNAVAILABLE", "OCR adapter is unavailable.")
                selected_payload = payload
                if len(missing) != len(native):
                    from pypdf import PdfReader, PdfWriter
                    reader = PdfReader(io.BytesIO(payload))
                    writer = PdfWriter()
                    for number in missing:
                        writer.add_page(reader.pages[number-1])
                    buffer = io.BytesIO()
                    writer.write(buffer)
                    selected_payload = buffer.getvalue()
                result = ocr.extract(selected_payload, filename=safe_name, mime_type=mime_type)
                extracted = _ocr_pages(result, max_pages=max_pages)
                if sorted(page.page for page in extracted) != list(range(1, len(missing)+1)):
                    raise DocumentProcessingError("DOCUMENT_CORRUPTED", "OCR page mapping is incomplete.")
                for page in extracted:
                    original_number = missing[page.page-1]
                    pages[original_number-1] = _remap_ocr_page(page, original_number)
                ocr_used, ocr_status = True, "OCR_AVAILABLE"
                extraction_methods.append("OCR")
            except DocumentProcessingError:
                if native_char_count < min_native_text_chars:
                    raise
                ocr_status = "OCR_UNAVAILABLE"
                warnings.append("خواندن بخش تصویری صفحه‌های " + ", ".join(map(str, missing)) + " ممکن نشد.")
    else:
        if ocr is None:
            raise DocumentProcessingError(
                "OCR_UNAVAILABLE",
                "Image documents require an OCR adapter.",
            )
        health = ocr.health()
        if health.status != "OCR_AVAILABLE":
            raise DocumentProcessingError(
                "OCR_UNAVAILABLE",
                health.detail or "OCR adapter is unavailable.",
            )
        result = ocr.extract(payload, filename=safe_name, mime_type=mime_type)
        pages = _ocr_pages(result, max_pages=max_pages)
        ocr_used = True
        ocr_status = "OCR_AVAILABLE"
        extraction_methods.append("OCR")

    if not any(page.text.strip() for page in pages):
        warnings.append("No text content was extracted from the document.")
    for page in pages:
        uncertain_token = any(token.confidence < .6 for block in page.blocks for line in block.lines for token in line.tokens)
        if page.method == "OCR" and (page.confidence < .75 or uncertain_token or not page.text.strip()):
            warnings.append(f"متن صفحهٔ {page.page} نامطمئن یا ناخواناست؛ اعداد آن باید تأیید شوند.")
    ocr_page_numbers = {page.page for page in pages if page.method == "OCR"}
    tables = [table for table in tables if table.page not in ocr_page_numbers]
    ocr_tables = _ocr_tables(pages)
    tables.extend(ocr_tables)
    table_extraction_used = bool(tables)
    if tables:
        if "TABLE_EXTRACTION" not in extraction_methods:
            extraction_methods.append("TABLE_EXTRACTION")
    elif "TABLE_EXTRACTION" in extraction_methods:
        extraction_methods.remove("TABLE_EXTRACTION")

    metadata = DocumentMetadata(
        document_id=f"doc.{digest[:24]}",
        sha256=digest,
        filename=safe_name,
        mime_type=mime_type,
        size_bytes=len(payload),
        ingested_at=datetime.now(timezone.utc),
        page_count=len(pages),
    )
    extraction = DocumentExtraction(
        document=metadata,
        pages=pages,
        tables=tables,
        figures=figures,
        native_text_used=native_text_used,
        layout_reconstruction_used=layout_reconstruction_used,
        table_extraction_used=table_extraction_used,
        ocr_used=ocr_used,
        ocr_status=ocr_status,
        extraction_methods=extraction_methods,
        warnings=warnings,
    )
    detection = detect_datasheet(
        extraction,
        manufacturer_candidates=manufacturer_candidates,
        model_candidates=model_candidates,
    )
    return DocumentAnalysisResult(
        extraction=extraction,
        markdown=render_markdown(extraction),
        structured_json=_structured_json(extraction),
        datasheet_detection=detection,
    )

