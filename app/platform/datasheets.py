"""Datasheet intelligence contracts; PDF/OCR/fetching remain adapter concerns."""
from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import Field, model_validator

from .models import Model, Identifier
from .equipment import Confidence, SourceType, Verification

DocumentType = Literal[
    'DATASHEET', 'INSTALLATION_MANUAL', 'USER_MANUAL',
    'CERTIFICATE', 'DATABASE_EXPORT', 'OTHER',
]
ExtractionMethod = Literal[
    'NATIVE_TEXT_REGEX_V1', 'TABLE_PARSER_V1',
    'OCR_V1', 'MANUAL_VERIFIED',
]
FreshnessStatus = Literal['CURRENT', 'LEGACY_VERIFIED_SOURCE', 'UNKNOWN']

_SOURCE_PRIORITY = {
    'OFFICIAL_MANUFACTURER': 1,
    'MANUFACTURER_DATASHEET': 2,
    'MANUFACTURER_MANUAL': 3,
    'CERTIFICATION': 4,
    'OFFICIAL_DISTRIBUTOR': 5,
    'THIRD_PARTY': 6,
    'CEC': 6,
    'SAM': 6,
    'PVSYST_PAN': 6,
    'PVSYST_OND': 6,
    'REFERENCE_DATASET': 6,
    'ENGINEERING_DEFAULT': 7,
    'USER_SUPPLIED': 7,
}
def source_priority(source_type: SourceType) -> int:
    return _SOURCE_PRIORITY[source_type]


def source_warnings(source_type: SourceType) -> list[str]:
    if source_type == 'THIRD_PARTY':
        return ['Third-party source: verify against an official source before VERIFIED status.']
    return []


class DatasheetDocument(Model):
    document_id: Identifier
    equipment_type: Literal['PV_MODULE', 'INVERTER', 'BATTERY']
    manufacturer: Annotated[str, Field(min_length=1, max_length=256)]
    model: Annotated[str, Field(min_length=1, max_length=256)]
    document_type: DocumentType = 'DATASHEET'
    source_type: SourceType
    source_reference: Annotated[str, Field(min_length=1, max_length=1024)]
    source_url: str | None = None
    revision: str | None = None
    revision_date: date | None = None
    sha256: Annotated[str, Field(pattern=r'^[0-9a-fA-F]{64}$')]
    downloaded_at: datetime
    parsed_at: datetime | None = None
    parser_version: str | None = None
    page_count: int = Field(ge=1, le=500, strict=True)
    verification_status: Verification = 'UNVERIFIED'
    pages: list[str] = Field(min_length=1, max_length=500)

    @model_validator(mode='after')
    def metadata_consistency(self):
        if self.page_count != len(self.pages):
            raise ValueError('page_count must match extracted page text count')
        if (self.parsed_at is None) != (self.parser_version is None):
            raise ValueError('parsed_at and parser_version must be supplied together')
        return self
class ExtractedParameter(Model):
    parameter_name: Identifier
    value: float | int | str | bool
    normalized_value: str | None = None
    unit: str | None = None
    page: int = Field(ge=1, strict=True)
    raw_label: str
    raw_value: str
    extraction_method: ExtractionMethod
    verification_status: Verification = 'UNVERIFIED'
    confidence: Confidence = 'UNKNOWN'


class DatasheetExtraction(Model):
    document_id: Identifier
    equipment_type: Literal['PV_MODULE', 'INVERTER', 'BATTERY']
    manufacturer: str
    model: str
    document_type: DocumentType
    source_type: SourceType
    source_reference: str
    revision: str | None = None
    revision_date: date | None = None
    sha256: Annotated[str, Field(pattern=r'^[0-9a-fA-F]{64}$')]
    parser_version: str
    text_content_sha256: Annotated[str, Field(pattern=r'^[0-9a-fA-F]{64}$')]
    exact_model_found: bool
    manufacturer_found: bool
    status: Literal[
        'EXTRACTED', 'UNVERIFIED_MODEL_SPEC', 'NO_SUPPORTED_PARAMETERS'
    ]
    parameters: list[ExtractedParameter]
    conflicts: dict[str, list[str]] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    source_priority: int = Field(ge=1, le=10)
    @model_validator(mode='after')
    def source_and_status_consistency(self):
        expected = source_priority(self.source_type)
        if self.source_priority != expected:
            raise ValueError('source_priority does not match source_type')
        for warning in source_warnings(self.source_type):
            if warning not in self.warnings:
                self.warnings.append(warning)
        if self.status == 'EXTRACTED' and not self.parameters:
            raise ValueError('EXTRACTED status requires at least one parameter')
        return self


class DatasetSource(Model):
    dataset_source_id: Identifier
    source_type: SourceType
    source_name: Annotated[str, Field(min_length=1, max_length=256)]
    source_version: str | None = None
    source_date: date | None = None
    source_reference: Annotated[str, Field(min_length=1, max_length=1024)]
    freshness_status: FreshnessStatus = 'UNKNOWN'


class ImportBatchSpec(Model):
    import_batch_id: Identifier
    dataset_source_id: Identifier
    notes: str | None = None


class SpecConflict(Model):
    parameter_name: Identifier
    source_a: str
    source_b: str
    revision_a: int
    revision_b: int
    value_a: str
    value_b: str
    selected_value: str | None = None
    selection_reason: str | None = None
    confidence: Confidence = 'UNKNOWN'
    status: Literal['OPEN', 'RESOLVED', 'ACCEPTED_DIFFERENCE'] = 'OPEN'

class DocumentTextBundle(Model):
    pages: list[str] = Field(min_length=1, max_length=500)
    tables: list[str] = Field(default_factory=list, max_length=2000)
    native_text_used: bool
    table_parser_used: bool
    ocr_used: bool
    text_method: Literal['NATIVE_TEXT', 'NATIVE_TEXT_WITH_TABLES', 'OCR_FALLBACK']

    @model_validator(mode='after')
    def method_flags_are_consistent(self):
        if self.text_method == 'OCR_FALLBACK' and not self.ocr_used:
            raise ValueError('OCR_FALLBACK requires ocr_used')
        if self.text_method != 'OCR_FALLBACK' and self.ocr_used:
            raise ValueError('ocr_used requires OCR_FALLBACK method')
        if self.text_method == 'NATIVE_TEXT_WITH_TABLES' and not self.table_parser_used:
            raise ValueError('NATIVE_TEXT_WITH_TABLES requires table_parser_used')
        return self
