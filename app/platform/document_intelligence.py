"""Reusable document/OCR contracts for untrusted read-only input."""
from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, model_validator

from .models import Identifier, Model

DocumentMime = Literal[
    'application/pdf', 'image/jpeg', 'image/png', 'image/tiff'
]
ExtractionMethod = Literal[
    'NATIVE_TEXT', 'TABLE_EXTRACTION', 'LAYOUT_RECONSTRUCTION',
    'OCR', 'REGEX', 'RULE_BASED', 'USER_CORRECTED', 'DERIVED',
]
DocumentErrorCode = Literal[
    'UNSUPPORTED_DOCUMENT_TYPE', 'DOCUMENT_TOO_LARGE', 'DOCUMENT_CORRUPTED',
    'DOCUMENT_EMPTY', 'DOCUMENT_PAGE_LIMIT_EXCEEDED',
    'OCR_UNAVAILABLE', 'OCR_LOW_CONFIDENCE',
]
OcrRuntimeStatus = Literal['OCR_AVAILABLE', 'OCR_UNAVAILABLE', 'OCR_NOT_CHECKED']
ConfidenceScore = Annotated[float, Field(ge=0, le=1)]


class BoundingBox(Model):
    x1: Annotated[float, Field(ge=0)]
    y1: Annotated[float, Field(ge=0)]
    x2: Annotated[float, Field(ge=0)]
    y2: Annotated[float, Field(ge=0)]
    coordinate_space: Literal['PIXEL', 'PDF_POINT', 'NORMALIZED'] = 'PIXEL'

    @model_validator(mode='after')
    def ordered(self):
        if self.x2 < self.x1 or self.y2 < self.y1:
            raise ValueError('Bounding box coordinates must be ordered')
        if self.coordinate_space == 'NORMALIZED' and max(
            self.x1, self.y1, self.x2, self.y2
        ) > 1:
            raise ValueError('Normalized bounding box coordinates must be <= 1')
        return self


class OCRToken(Model):
    text: str
    page: Annotated[int, Field(ge=1, strict=True)]
    bounding_box: BoundingBox | None = None
    confidence: ConfidenceScore
    language: str | None = None
    reading_order: Annotated[int, Field(ge=0, strict=True)]


class OCRLine(Model):
    text: str
    page: Annotated[int, Field(ge=1, strict=True)]
    bounding_box: BoundingBox | None = None
    confidence: ConfidenceScore
    language: str | None = None
    reading_order: Annotated[int, Field(ge=0, strict=True)]
    tokens: list[OCRToken] = Field(default_factory=list, max_length=5000)


class OCRBlock(Model):
    text: str
    page: Annotated[int, Field(ge=1, strict=True)]
    bounding_box: BoundingBox | None = None
    confidence: ConfidenceScore
    language: str | None = None
    reading_order: Annotated[int, Field(ge=0, strict=True)]
    lines: list[OCRLine] = Field(default_factory=list, max_length=5000)


class OCRPage(Model):
    page: Annotated[int, Field(ge=1, strict=True)]
    width: Annotated[float, Field(gt=0)] | None = None
    height: Annotated[float, Field(gt=0)] | None = None
    blocks: list[OCRBlock] = Field(default_factory=list, max_length=10000)


class OCRResult(Model):
    engine: str
    engine_version: str | None = None
    pages: list[OCRPage] = Field(min_length=1, max_length=1000)
    mean_confidence: ConfidenceScore
    languages: list[str] = Field(default_factory=list, max_length=50)
class DocumentMetadata(Model):
    document_id: Identifier
    sha256: Annotated[str, Field(pattern=r'^[0-9a-f]{64}$')]
    filename: Annotated[str, Field(min_length=1, max_length=512)]
    mime_type: DocumentMime
    size_bytes: Annotated[int, Field(gt=0, strict=True)]
    ingested_at: datetime
    page_count: Annotated[int, Field(ge=1, le=1000, strict=True)] | None = None
    storage_reference: str | None = None


class DocumentPage(Model):
    page: Annotated[int, Field(ge=1, strict=True)]
    text: str
    method: ExtractionMethod
    confidence: ConfidenceScore
    language: str | None = None
    blocks: list[OCRBlock] = Field(default_factory=list, max_length=10000)


class TableCell(Model):
    page: Annotated[int, Field(ge=1, strict=True)]
    table_index: Annotated[int, Field(ge=0, strict=True)]
    row: Annotated[int, Field(ge=0, strict=True)]
    column: Annotated[int, Field(ge=0, strict=True)]
    text: str
    bounding_box: BoundingBox | None = None
    confidence: ConfidenceScore = 1.0
    extraction_method: Literal['TABLE_EXTRACTION', 'OCR'] = 'TABLE_EXTRACTION'


class DocumentTable(Model):
    page: Annotated[int, Field(ge=1, strict=True)]
    table_index: Annotated[int, Field(ge=0, strict=True)]
    cells: list[TableCell] = Field(min_length=1, max_length=10000)


class DocumentExtraction(Model):
    document: DocumentMetadata
    pages: list[DocumentPage] = Field(min_length=1, max_length=1000)
    tables: list[DocumentTable] = Field(default_factory=list, max_length=5000)
    figures: list['DocumentFigure'] = Field(default_factory=list, max_length=10000)
    native_text_used: bool
    layout_reconstruction_used: bool
    table_extraction_used: bool
    ocr_used: bool
    ocr_status: OcrRuntimeStatus
    extraction_methods: list[ExtractionMethod]
    warnings: list[str] = Field(default_factory=list, max_length=200)

    @model_validator(mode='after')
    def page_count_matches(self):
        if self.document.page_count is not None and self.document.page_count != len(self.pages):
            raise ValueError('document.page_count must match extracted pages')
        if self.ocr_used and 'OCR' not in self.extraction_methods:
            raise ValueError('ocr_used requires OCR extraction method')
        return self


class OcrHealth(Model):
    status: OcrRuntimeStatus
    provider: str | None = None
    detail: str | None = None


class DocumentProcessingError(ValueError):
    def __init__(self, code: str, detail: str):
        self.code = code
        self.detail = detail
        super().__init__(f'{code}: {detail}')


class DocumentFigure(Model):
    page: Annotated[int, Field(ge=1, strict=True)]
    figure_index: Annotated[int, Field(ge=0, strict=True)]
    bounding_box: BoundingBox | None = None
    caption: str | None = None
    artifact_reference: Annotated[str, Field(min_length=1, max_length=1024)]
    sha256: Annotated[str | None, Field(pattern=r'^[0-9a-f]{64}$')] = None
    media_type: str | None = None
    extraction_method: Literal['PDF_IMAGE_OBJECT', 'OCR_REGION', 'EXTERNAL'] = 'PDF_IMAGE_OBJECT'


class DatasheetDetection(Model):
    is_likely_datasheet: bool
    equipment_type: Literal['PV_MODULE', 'INVERTER', 'BATTERY', 'UNKNOWN']
    manufacturer: str | None = None
    model: str | None = None
    evidence: list[str] = Field(default_factory=list, max_length=100)
    confidence: ConfidenceScore
    warnings: list[str] = Field(default_factory=list, max_length=100)


class DocumentAnalysisResult(Model):
    extraction: DocumentExtraction
    markdown: str
    structured_json: dict
    datasheet_detection: DatasheetDetection
