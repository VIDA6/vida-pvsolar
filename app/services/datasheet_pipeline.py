"""Adapter-driven datasheet text pipeline with OCR isolated from Vida Core."""
from __future__ import annotations

import hashlib
import math
from typing import Protocol, Sequence

from pydantic import TypeAdapter, ValidationError

from ..platform.datasheets import (
    DatasheetDocument, DatasheetExtraction, DocumentTextBundle,
    ExtractedParameter, source_priority, source_warnings,
)
from ..platform.equipment import (
    BatteryCatalogRecord, CatalogRecord, InverterCatalogRecord,
    PVModuleCatalogRecord,
)


class NativePdfTextAdapter(Protocol):
    def extract_pages(self, payload: bytes) -> Sequence[str]: ...


class TableExtractionAdapter(Protocol):
    def extract_tables(self, payload: bytes) -> Sequence[str]: ...


class OcrAdapter(Protocol):
    def extract_pages(self, payload: bytes) -> Sequence[str]: ...


class StructuredParameterExtractor(Protocol):
    def extract(
        self, *, document: DatasheetDocument, text: DocumentTextBundle
    ) -> Sequence[ExtractedParameter]: ...


def _clean_pages(values: Sequence[str]) -> list[str]:
    pages = [str(value).strip() for value in values]
    return [value for value in pages if value]


def _text_chars(pages: Sequence[str]) -> int:
    return sum(len(page.strip()) for page in pages)
def extract_document_text(
    payload: bytes, *, native_text: NativePdfTextAdapter,
    tables: TableExtractionAdapter | None = None,
    ocr: OcrAdapter | None = None,
    min_native_text_chars: int = 80,
) -> DocumentTextBundle:
    if not payload:
        raise ValueError('Document payload must not be empty')
    if min_native_text_chars < 1:
        raise ValueError('min_native_text_chars must be positive')

    native_pages = _clean_pages(native_text.extract_pages(payload))
    table_rows = _clean_pages(tables.extract_tables(payload)) if tables else []

    if _text_chars(native_pages) >= min_native_text_chars:
        method = 'NATIVE_TEXT_WITH_TABLES' if table_rows else 'NATIVE_TEXT'
        return DocumentTextBundle(
            pages=native_pages,
            tables=table_rows,
            native_text_used=True,
            table_parser_used=bool(tables),
            ocr_used=False,
            text_method=method,
        )

    if ocr is None:
        raise ValueError(
            'Native PDF text is insufficient and no OCR adapter is configured'
        )

    ocr_pages = _clean_pages(ocr.extract_pages(payload))
    if not ocr_pages:
        raise ValueError('OCR adapter returned no usable text')
    return DocumentTextBundle(
        pages=ocr_pages,
        tables=table_rows,
        native_text_used=bool(native_pages),
        table_parser_used=bool(tables),
        ocr_used=True,
        text_method='OCR_FALLBACK',
    )


_SCHEMA_MODELS = {
    "PV_MODULE": PVModuleCatalogRecord,
    "INVERTER": InverterCatalogRecord,
    "BATTERY": BatteryCatalogRecord,
}


def _same_value(left, right) -> bool:
    if isinstance(left, bool) or isinstance(right, bool):
        return left is right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return math.isclose(float(left), float(right), rel_tol=1e-9, abs_tol=1e-12)
    return str(left).strip().casefold() == str(right).strip().casefold()


def _validate_parameters(
    equipment_type: str,
    parameters: Sequence[ExtractedParameter],
) -> tuple[list[ExtractedParameter], dict[str, list[str]]]:
    model = _SCHEMA_MODELS[equipment_type]
    conflicts: dict[str, list[str]] = {}
    checked: list[ExtractedParameter] = []
    for parameter in parameters:
        field = model.model_fields.get(parameter.parameter_name)
        if field is None:
            conflicts.setdefault(parameter.parameter_name, []).append(
                "UNSUPPORTED_PARAMETER_FOR_EQUIPMENT_SCHEMA"
            )
            checked.append(
                parameter.model_copy(update={"verification_status": "CONFLICTING"})
            )
            continue
        try:
            TypeAdapter(field.annotation).validate_python(parameter.value)
        except ValidationError:
            conflicts.setdefault(parameter.parameter_name, []).append(
                f"SCHEMA_BOUND_VIOLATION:{parameter.raw_value}"
            )
            checked.append(
                parameter.model_copy(update={"verification_status": "CONFLICTING"})
            )
            continue
        checked.append(parameter)

    observations: dict[str, list[ExtractedParameter]] = {}
    for parameter in checked:
        observations.setdefault(parameter.parameter_name, []).append(parameter)
    conflicting_names: set[str] = set()
    for name, group in observations.items():
        unique: list[tuple[object, str | None]] = []
        for item in group:
            signature = (item.value, item.unit)
            if not any(
                _same_value(signature[0], existing[0])
                and signature[1] == existing[1]
                for existing in unique
            ):
                unique.append(signature)
        if len(unique) > 1:
            conflicting_names.add(name)
            conflicts.setdefault(name, []).append(
                "MULTIPLE_EXTRACTED_VALUES:"
                + "|".join(f"{value} {unit or ''}".strip() for value, unit in unique)
            )
    if conflicting_names:
        checked = [
            item.model_copy(update={"verification_status": "CONFLICTING"})
            if item.parameter_name in conflicting_names
            else item
            for item in checked
        ]
    return checked, conflicts


def _compare_catalog(
    document: DatasheetDocument,
    catalog_record: CatalogRecord,
    parameters: Sequence[ExtractedParameter],
) -> tuple[list[ExtractedParameter], dict[str, list[str]]]:
    if catalog_record.equipment_type != document.equipment_type:
        raise ValueError("Catalog record equipment_type does not match datasheet document")
    if catalog_record.manufacturer.strip().casefold() != document.manufacturer.strip().casefold():
        raise ValueError("Catalog record manufacturer does not match datasheet document")
    if catalog_record.model.strip().casefold() != document.model.strip().casefold():
        raise ValueError("Catalog record model does not match datasheet document")

    conflicts: dict[str, list[str]] = {}
    conflicting_names: set[str] = set()
    for parameter in parameters:
        if not hasattr(catalog_record, parameter.parameter_name):
            continue
        catalog_value = getattr(catalog_record, parameter.parameter_name)
        if catalog_value is None:
            continue
        if not _same_value(parameter.value, catalog_value):
            conflicting_names.add(parameter.parameter_name)
            conflicts.setdefault(parameter.parameter_name, []).append(
                "CATALOG_VALUE_CONFLICT:"
                f"extracted={parameter.value};catalog={catalog_value};"
                f"catalog_id={catalog_record.catalog_id};revision={catalog_record.revision}"
            )
    if not conflicting_names:
        return list(parameters), conflicts
    return [
        item.model_copy(update={"verification_status": "CONFLICTING"})
        if item.parameter_name in conflicting_names
        else item
        for item in parameters
    ], conflicts


def _merge_conflicts(*values: dict[str, list[str]]) -> dict[str, list[str]]:
    merged: dict[str, list[str]] = {}
    for value in values:
        for key, messages in value.items():
            bucket = merged.setdefault(key, [])
            for message in messages:
                if message not in bucket:
                    bucket.append(message)
    return merged


def build_structured_extraction(
    document: DatasheetDocument,
    text: DocumentTextBundle,
    extractor: StructuredParameterExtractor,
    *,
    parser_version: str,
    catalog_record: CatalogRecord | None = None,
) -> DatasheetExtraction:
    if not parser_version.strip():
        raise ValueError('parser_version is required')

    extracted = list(extractor.extract(document=document, text=text))
    parameters, schema_conflicts = _validate_parameters(
        document.equipment_type, extracted
    )
    catalog_conflicts: dict[str, list[str]] = {}
    if catalog_record is not None:
        parameters, catalog_conflicts = _compare_catalog(
            document, catalog_record, parameters
        )
    conflicts = _merge_conflicts(schema_conflicts, catalog_conflicts)

    joined = '\n\f\n'.join(text.pages)
    text_hash = hashlib.sha256(joined.encode('utf-8')).hexdigest()
    warnings = source_warnings(document.source_type)
    if text.ocr_used:
        warnings.append(
            'OCR-derived text requires verification against the source document.'
        )
    if conflicts:
        warnings.append(
            'One or more extracted parameters conflict with schema bounds, '
            'another extracted observation, or the supplied catalog record; '
            'no conflicting value was overwritten.'
        )

    exact_model_found = any(
        document.model.casefold() in page.casefold() for page in text.pages
    )
    manufacturer_found = any(
        document.manufacturer.casefold() in page.casefold() for page in text.pages
    )
    if parameters:
        status = (
            'EXTRACTED'
            if exact_model_found and manufacturer_found and not conflicts
            else 'UNVERIFIED_MODEL_SPEC'
        )
    else:
        status = 'NO_SUPPORTED_PARAMETERS'

    return DatasheetExtraction(
        document_id=document.document_id,
        equipment_type=document.equipment_type,
        manufacturer=document.manufacturer,
        model=document.model,
        document_type=document.document_type,
        source_type=document.source_type,
        source_reference=document.source_reference,
        revision=document.revision,
        revision_date=document.revision_date,
        sha256=document.sha256,
        parser_version=parser_version,
        text_content_sha256=text_hash,
        exact_model_found=exact_model_found,
        manufacturer_found=manufacturer_found,
        status=status,
        parameters=parameters,
        conflicts=conflicts,
        warnings=warnings,
        source_priority=source_priority(document.source_type),
    )
