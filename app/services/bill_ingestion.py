"""Untrusted bill-document validation and native-first extraction pipeline."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from ..adapters.ocr import OCRAdapter, UnavailableOCRAdapter
from ..adapters.pdf_text import PypdfNativeAdapter, extract_layout_tables
from ..platform.document_intelligence import (
    DocumentExtraction, DocumentMetadata, DocumentPage,
    DocumentProcessingError, DocumentTable, OcrHealth,
)

_PDF = b'%PDF-'
_PNG = b'\x89PNG\r\n\x1a\n'
_JPEG = b'\xff\xd8\xff'
_TIFF_LE = b'II*\x00'
_TIFF_BE = b'MM\x00*'


def sniff_mime(payload: bytes) -> str:
    if payload.startswith(_PDF):
        return 'application/pdf'
    if payload.startswith(_PNG):
        return 'image/png'
    if payload.startswith(_JPEG):
        return 'image/jpeg'
    if payload.startswith(_TIFF_LE) or payload.startswith(_TIFF_BE):
        return 'image/tiff'
    raise DocumentProcessingError(
        'UNSUPPORTED_DOCUMENT_TYPE',
        'Only PDF, JPG/JPEG, PNG and TIFF bill documents are supported.',
    )


def safe_filename(filename: str) -> str:
    """Return a basename safely for both POSIX and Windows-style untrusted paths."""
    raw = (filename or '').replace('\\', '/')
    name = raw.rsplit('/', 1)[-1].replace('\x00', '').strip()
    if name in {'', '.', '..'}:
        return 'bill-document'
    return name[:512] or 'bill-document'


def validate_payload(payload: bytes, *, max_file_bytes: int) -> str:
    if not payload:
        raise DocumentProcessingError('DOCUMENT_EMPTY', 'Document is empty.')
    if len(payload) > max_file_bytes:
        raise DocumentProcessingError(
            'DOCUMENT_TOO_LARGE',
            f'Document is {len(payload)} bytes; configured limit is {max_file_bytes}.',
        )
    return sniff_mime(payload)


def _metadata(
    payload: bytes, filename: str, mime_type: str, *, page_count: int | None
) -> DocumentMetadata:
    digest = hashlib.sha256(payload).hexdigest()
    return DocumentMetadata(
        document_id=f'doc.{digest[:24]}',
        sha256=digest,
        filename=safe_filename(filename),
        mime_type=mime_type,
        size_bytes=len(payload),
        ingested_at=datetime.now(timezone.utc),
        page_count=page_count,
    )


def ocr_health(ocr: OCRAdapter | None) -> OcrHealth:
    return (ocr or UnavailableOCRAdapter()).health()
def _ocr_to_extraction(
    payload: bytes, filename: str, mime_type: str, *,
    ocr: OCRAdapter, warnings: list[str],
) -> DocumentExtraction:
    health = ocr.health()
    if health.status != 'OCR_AVAILABLE':
        raise DocumentProcessingError(
            'OCR_UNAVAILABLE', health.detail or 'OCR service is unavailable.'
        )
    result = ocr.extract(payload, filename=filename, mime_type=mime_type)
    pages: list[DocumentPage] = []
    table_map: dict[tuple[int, int], list] = {}
    for ocr_page in result.pages:
        text = '\n'.join(
            block.text for block in sorted(
                ocr_page.blocks, key=lambda x: x.reading_order
            ) if block.text.strip()
        )
        pages.append(DocumentPage(
            page=ocr_page.page, text=text, method='OCR',
            confidence=(
                sum(b.confidence for b in ocr_page.blocks) / len(ocr_page.blocks)
                if ocr_page.blocks else result.mean_confidence
            ),
            language=','.join(result.languages) if result.languages else None,
            blocks=ocr_page.blocks,
        ))
    if not pages:
        raise DocumentProcessingError(
            'OCR_LOW_CONFIDENCE', 'OCR returned no document pages.'
        )
    metadata = _metadata(
        payload, filename, mime_type, page_count=len(pages)
    )
    return DocumentExtraction(
        document=metadata,
        pages=pages,
        tables=[],
        native_text_used=False,
        layout_reconstruction_used=False,
        table_extraction_used=False,
        ocr_used=True,
        ocr_status='OCR_AVAILABLE',
        extraction_methods=['OCR'],
        warnings=[*warnings, 'OCR_FALLBACK_USED'],
    )


def extract_bill_document(
    payload: bytes, *, filename: str,
    max_file_bytes: int, max_pages: int,
    min_native_text_chars: int,
    pdf: PypdfNativeAdapter | None = None,
    ocr: OCRAdapter | None = None,
) -> DocumentExtraction:
    mime_type = validate_payload(payload, max_file_bytes=max_file_bytes)
    filename = safe_filename(filename)
    ocr_adapter = ocr or UnavailableOCRAdapter()

    if mime_type != 'application/pdf':
        return _ocr_to_extraction(
            payload, filename, mime_type, ocr=ocr_adapter,
            warnings=['IMAGE_DOCUMENT_REQUIRES_OCR'],
        )

    pdf_adapter = pdf or PypdfNativeAdapter()
    pages = pdf_adapter.extract(payload, max_pages=max_pages)
    native_chars = sum(len(page.text.strip()) for page in pages)
    layout_chars = sum(len(page.layout_text.strip()) for page in pages)
    tables = extract_layout_tables(pages)

    if native_chars >= min_native_text_chars:
        document_pages = [
            DocumentPage(
                page=page.page,
                text=page.layout_text.strip() or page.text.strip(),
                method=(
                    'LAYOUT_RECONSTRUCTION'
                    if page.layout_text.strip() else 'NATIVE_TEXT'
                ),
                confidence=1.0,
            )
            for page in pages
        ]
        methods = ['NATIVE_TEXT']
        if layout_chars:
            methods.append('LAYOUT_RECONSTRUCTION')
        if tables:
            methods.append('TABLE_EXTRACTION')
        return DocumentExtraction(
            document=_metadata(
                payload, filename, mime_type, page_count=len(document_pages)
            ),
            pages=document_pages,
            tables=tables,
            native_text_used=True,
            layout_reconstruction_used=bool(layout_chars),
            table_extraction_used=bool(tables),
            ocr_used=False,
            ocr_status=ocr_adapter.health().status,
            extraction_methods=methods,
            warnings=[],
        )

    return _ocr_to_extraction(
        payload, filename, mime_type, ocr=ocr_adapter,
        warnings=[
            'NATIVE_TEXT_INSUFFICIENT',
            f'NATIVE_TEXT_CHAR_COUNT:{native_chars}',
        ],
    )
