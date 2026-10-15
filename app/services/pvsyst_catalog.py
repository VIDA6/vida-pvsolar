"""Bridge PVsyst PAN/OND text files into Vida controlled catalog ingestion."""
from __future__ import annotations

import base64
import hashlib
from pathlib import Path

from ..platform.datasheets import DatasetSource
from ..platform.equipment import (
    EquipmentParameterProvenance,
    EquipmentProvenance,
    InverterCatalogRecord,
    PVModuleCatalogRecord,
)
from . import pvsyst
from .equipment_catalog import stable_catalog_id

_PARSER_VERSION = "pvsyst-catalog-bridge-v1"


def _decode_bytes(raw: bytes) -> str:
    return pvsyst.decode_request(
        None, base64.b64encode(raw).decode("ascii")
    )


def _first(key_values: dict[str, list[str]], key: str) -> str | None:
    values = key_values.get(key)
    return values[0] if values else None


def _phase(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.strip().casefold().replace("_", " ").replace("-", " ")
    if normalized in {"tri", "three phase", "3 phase", "threephase", "3phase"}:
        return "THREE_PHASE"
    if normalized in {"mono", "single phase", "1 phase", "singlephase", "1phase"}:
        return "SINGLE_PHASE"
    return None
def _parameter(
    *,
    field: str,
    raw_key: str,
    value,
    key_values: dict[str, list[str]],
    source_id: str,
    unit: str | None,
) -> EquipmentParameterProvenance | None:
    raw = _first(key_values, raw_key)
    if value is None or raw is None:
        return None
    return EquipmentParameterProvenance(
        parameter_name=field,
        source_id=source_id,
        raw_label=raw_key,
        raw_value=raw,
        normalized_value=str(value),
        unit=unit,
        extraction_method=_PARSER_VERSION,
        verification_status="UNVERIFIED",
        confidence="UNKNOWN",
    )


def _source(filename: str, suffix: str, digest: str) -> EquipmentProvenance:
    source_type = "PVSYST_PAN" if suffix == ".pan" else "PVSYST_OND"
    return EquipmentProvenance(
        source_id=f"source.{source_type.casefold()}.{digest[:20]}",
        source_type=source_type,
        source_reference=f"PVsyst {suffix[1:].upper()} file: {filename}",
        document_hash=digest,
        verification_status="UNVERIFIED",
        confidence="UNKNOWN",
        notes="Parsed text file only; no native PVsyst execution or equivalence claim.",
    )


def _dataset(source: EquipmentProvenance, filename: str, digest: str) -> DatasetSource:
    return DatasetSource(
        dataset_source_id=f"dataset.{source.source_type.casefold()}.{digest[:20]}",
        source_type=source.source_type,
        source_name=f"PVsyst {source.source_type.split('_')[-1]} import {filename}",
        source_reference=source.source_reference,
        freshness_status="UNKNOWN",
    )
def _module_record(parsed: dict, source: EquipmentProvenance, revision: int):
    data = parsed["normalized"]["module"]
    manufacturer = data.get("manufacturer")
    model = data.get("model")
    if not manufacturer or not model:
        raise ValueError("PVSYST_PAN_IDENTITY_REQUIRED")

    mapping = (
        ("pmax_w", "PNom", data.get("p_nom_w"), "W"),
        ("voc_v", "Voc", data.get("voc_v"), "V"),
        ("vmp_v", "Vmp", data.get("vmp_v"), "V"),
        ("isc_a", "Isc", data.get("isc_a"), "A"),
        ("imp_a", "Imp", data.get("imp_a"), "A"),
        ("width_m", "Width", data.get("width_m"), "m"),
        ("height_m", "Height", data.get("height_m"), "m"),
        ("thickness_m", "Depth", data.get("depth_m"), "m"),
        ("weight_kg", "Weight", data.get("weight_kg"), "kg"),
        ("max_system_voltage_v", "VMaxIEC", data.get("max_system_voltage_iec_v"), "V"),
    )
    provenance = [
        item for item in (
            _parameter(
                field=field, raw_key=raw_key, value=value,
                key_values=parsed["key_values"], source_id=source.source_id,
                unit=unit,
            )
            for field, raw_key, value, unit in mapping
        ) if item is not None
    ]
    values = {field: value for field, _, value, _ in mapping if value is not None}
    return PVModuleCatalogRecord(
        catalog_id=stable_catalog_id("PV_MODULE", manufacturer, model),
        revision=revision,
        manufacturer=manufacturer,
        model=model,
        catalog_status="UNVERIFIED",
        verification_status="UNVERIFIED",
        confidence="UNKNOWN",
        sources=[source],
        parameter_provenance=provenance,
        **values,
    )
def _inverter_record(parsed: dict, source: EquipmentProvenance, revision: int):
    data = parsed["normalized"]["inverter"]
    manufacturer = data.get("manufacturer")
    model = data.get("model")
    if not manufacturer or not model:
        raise ValueError("PVSYST_OND_IDENTITY_REQUIRED")

    mapping = (
        ("rated_ac_power_kw", "PNomConv", data.get("p_nom_ac_kw"), "kW"),
        ("max_ac_power_kw", "PMaxOUT", data.get("p_max_ac_kw"), "kW"),
        ("rated_dc_power_kw", "PNomDC", data.get("p_nom_dc_kw"), "kW"),
        ("max_dc_power_kw", "PMaxDC", data.get("p_max_dc_kw"), "kW"),
        ("mppt_min_voltage_v", "VMppMin", data.get("v_mppt_min_v"), "V"),
        ("mppt_max_voltage_v", "VMPPMax", data.get("v_mppt_max_v"), "V"),
        ("max_dc_voltage_v", "VAbsMax", data.get("v_abs_max_v"), "V"),
        ("rated_ac_current_a", "INomAC", data.get("i_nom_ac_a"), "A"),
        ("input_count", "NbInputs", data.get("inputs"), "count"),
        ("mppt_count", "NbMPPT", data.get("mppt"), "count"),
    )
    provenance = [
        item for item in (
            _parameter(
                field=field, raw_key=raw_key, value=value,
                key_values=parsed["key_values"], source_id=source.source_id,
                unit=unit,
            )
            for field, raw_key, value, unit in mapping
        ) if item is not None
    ]
    values = {field: value for field, _, value, _ in mapping if value is not None}
    phase = _phase(data.get("phase"))
    if phase is not None:
        values["ac_phase"] = phase
        item = _parameter(
            field="ac_phase", raw_key="MonoTri", value=phase,
            key_values=parsed["key_values"], source_id=source.source_id,
            unit=None,
        )
        if item is not None:
            provenance.append(item)
    return InverterCatalogRecord(
        catalog_id=stable_catalog_id("INVERTER", manufacturer, model),
        revision=revision,
        manufacturer=manufacturer,
        model=model,
        catalog_status="UNVERIFIED",
        verification_status="UNVERIFIED",
        confidence="UNKNOWN",
        sources=[source],
        parameter_provenance=provenance,
        **values,
    )
def _prepare_catalog_import(
    filename: str,
    *,
    text: str,
    digest: str,
    revision: int,
) -> dict:
    suffix = Path(filename).suffix.casefold()
    if suffix not in {".pan", ".ond"}:
        raise ValueError("PVSYST_CATALOG_FILE_REQUIRES_PAN_OR_OND")
    parsed = pvsyst.parse(filename, text)
    source = _source(filename, suffix, digest)
    dataset = _dataset(source, filename, digest)
    record = (
        _module_record(parsed, source, revision)
        if suffix == ".pan"
        else _inverter_record(parsed, source, revision)
    )
    return {
        "record": record,
        "dataset_source": dataset,
        "file_sha256": digest,
        "parser_version": _PARSER_VERSION,
        "warnings": [
            *parsed["warnings"],
            "Temperature-coefficient fields are not auto-mapped because PAN coefficient units/dialects require explicit validation.",
            "OND fields are mapped only from the existing normalized parser semantics; no native PVsyst execution is performed.",
        ],
    }


def prepare_pvsyst_catalog_import(
    path: str | Path,
    *,
    revision: int = 1,
) -> dict:
    source_path = Path(path)
    raw = source_path.read_bytes()
    return _prepare_catalog_import(
        source_path.name,
        text=_decode_bytes(raw),
        digest=hashlib.sha256(raw).hexdigest(),
        revision=revision,
    )


def prepare_pvsyst_catalog_import_text(
    filename: str,
    content_text: str,
    *,
    revision: int = 1,
) -> dict:
    """Prepare a provenance-bearing PAN/OND catalog record without mutating storage."""
    if not isinstance(content_text, str) or not content_text.strip():
        raise ValueError("PVSYST_CATALOG_CONTENT_REQUIRED")
    raw = content_text.encode("utf-8")
    return _prepare_catalog_import(
        filename,
        text=content_text,
        digest=hashlib.sha256(raw).hexdigest(),
        revision=revision,
    )
