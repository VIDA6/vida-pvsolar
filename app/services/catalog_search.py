"""Unified search/selection service over existing Vida Master Catalogs."""
from __future__ import annotations

import re
import sqlite3
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..platform.catalog_search import (
    BatterySearchRequest, CatalogSearchItem, CatalogSearchResult,
    CatalogSelectionPin, CustomProjectSelection, InverterSearchRequest,
    LoadSearchRequest, ModuleSearchRequest,
)
from . import equipment_catalog, load_catalog


def normalize_search(value: str) -> str:
    text = unicodedata.normalize("NFKC", value).casefold().strip()
    text = re.sub(r"[-_]+", " ", text)
    return re.sub(r"\s+", " ", text)


def _like(value: str) -> str:
    return (
        "%"
        + normalize_search(value)
        .replace("^", "^^")
        .replace("%", "^%")
        .replace("_", "^_")
        + "%"
    )


def _tokens(query: str | None) -> list[str]:
    if not query:
        return []
    return [x for x in normalize_search(query).split(" ") if x]
def _query_power(query: str | None) -> tuple[float | None, list[str]]:
    tokens = _tokens(query)
    if not query:
        return None, tokens
    normalized = normalize_search(query)
    match = re.search(r"(?<![\d.])(\d+(?:\.\d+)?)\s*(kw|w)\b", normalized)
    if not match:
        return None, tokens
    value = float(match.group(1))
    watts = value * 1000.0 if match.group(2) == "kw" else value
    power_tokens = {
        match.group(1), match.group(1) + match.group(2),
        match.group(2),
    }
    return watts, [t for t in tokens if t not in power_tokens]


def _query_energy(query: str | None) -> tuple[float | None, list[str]]:
    tokens = _tokens(query)
    if not query:
        return None, tokens
    normalized = normalize_search(query)
    match = re.search(r"(?<![\d.])(\d+(?:\.\d+)?)\s*(kwh|wh)\b", normalized)
    if not match:
        return None, tokens
    value = float(match.group(1))
    kwh = value if match.group(2) == "kwh" else value / 1000.0
    energy_tokens = {
        match.group(1), match.group(1) + match.group(2),
        match.group(2),
    }
    return kwh, [t for t in tokens if t not in energy_tokens]


def _source_field_sql(alias: str, id_col: str, field: str) -> str:
    allowed = {
        "source_type", "source_reference", "document_hash", "document_revision",
        "confidence", "last_verified",
    }
    if field not in allowed:
        raise ValueError("Unsupported equipment source field")
    return (
        f"(SELECT s.{field} FROM equipment_source s "
        f"WHERE s.catalog_id={alias}.{id_col} AND s.revision={alias}.revision "
        "ORDER BY CASE s.source_type "
        "WHEN 'OFFICIAL_MANUFACTURER' THEN 1 "
        "WHEN 'MANUFACTURER_DATASHEET' THEN 2 "
        "WHEN 'MANUFACTURER_MANUAL' THEN 3 "
        "WHEN 'CERTIFICATION' THEN 4 "
        "WHEN 'CEC' THEN 5 WHEN 'SAM' THEN 6 ELSE 20 END, s.source_id LIMIT 1)"
    )


def _source_type_sql(alias: str, id_col: str) -> str:
    return _source_field_sql(alias, id_col, "source_type")


def _canonical_manufacturer(con: sqlite3.Connection, value: str | None) -> str | None:
    if not value:
        return None
    norm = equipment_catalog.normalize_identity(value)
    row = con.execute(
        "SELECT canonical_manufacturer FROM manufacturer_alias WHERE alias_norm=?",
        (norm,),
    ).fetchone()
    return equipment_catalog.normalize_identity(row[0]) if row else norm


def _catalog_status_clause(req, alias: str = "e") -> tuple[list[str], list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if req.status:
        clauses.append(f"{alias}.catalog_status=?")
        params.append(req.status)
    if req.verified_only:
        clauses.extend([
            f"{alias}.catalog_status='VERIFIED'",
            f"{alias}.verification_status='VERIFIED'",
        ])
    if req.source_type:
        clauses.append(
            "EXISTS (SELECT 1 FROM equipment_source sx "
            f"WHERE sx.catalog_id={alias}.catalog_id AND sx.revision={alias}.revision "
            "AND sx.source_type=?)"
        )
        params.append(req.source_type)
    return clauses, params


def _latest_equipment() -> str:
    return """e.revision = (
        SELECT MAX(e2.revision) FROM equipment_record e2
        WHERE e2.catalog_id=e.catalog_id
    )"""


def _apply_equipment_text(
    con: sqlite3.Connection, req, equipment_type: str,
    clauses: list[str], params: list[Any],
    text_tokens: list[str] | None = None,
) -> None:
    if req.manufacturer:
        clauses.append("e.manufacturer_norm=?")
        params.append(_canonical_manufacturer(con, req.manufacturer))
    if req.model:
        model_norm = equipment_catalog.normalize_identity(req.model)
        if req.manufacturer:
            alias = con.execute(
                """SELECT canonical_model FROM model_alias
                   WHERE equipment_type=? AND manufacturer_norm=? AND alias_norm=?""",
                (
                    equipment_type,
                    _canonical_manufacturer(con, req.manufacturer),
                    model_norm,
                ),
            ).fetchone()
            if alias:
                model_norm = equipment_catalog.normalize_identity(alias[0])
        clauses.append("e.model_norm=?")
        params.append(model_norm)
    if text_tokens is None:
        _, tokens = _query_power(req.query)
    else:
        tokens = text_tokens
    for token in tokens:
        needle = _like(token)
        clauses.append(
            """(
                replace(replace(e.manufacturer_norm,'-',' '),'_',' ') LIKE ? ESCAPE '^'
                OR replace(replace(e.model_norm,'-',' '),'_',' ') LIKE ? ESCAPE '^'
                OR replace(replace(lower(coalesce(e.series,'')),'-',' '),'_',' ')
                   LIKE ? ESCAPE '^'
            )"""
        )
        params.extend([needle, needle, needle])


def _page(rows: list[sqlite3.Row], total: int, req, mapper) -> CatalogSearchResult:
    items = [mapper(row) for row in rows]
    return CatalogSearchResult(
        items=items, total=total, limit=req.limit, offset=req.offset,
        has_more=req.offset + len(items) < total,
    )
def _equipment_source(row: sqlite3.Row) -> str | None:
    return row["source_type"] if "source_type" in row.keys() else None


def _equipment_quality(row: sqlite3.Row) -> dict:
    keys = set(row.keys())
    return {
        "confidence": row["confidence"] if "confidence" in keys else None,
        "source_type": row["source_type"] if "source_type" in keys else None,
        "source_reference": row["source_reference"] if "source_reference" in keys else None,
        "source_document_hash": (
            row["source_document_hash"] if "source_document_hash" in keys else None
        ),
        "source_document_revision": (
            row["source_document_revision"]
            if "source_document_revision" in keys else None
        ),
        "source_confidence": (
            row["source_confidence"] if "source_confidence" in keys else None
        ),
        "source_last_verified": (
            row["source_last_verified"] if "source_last_verified" in keys else None
        ),
        "last_verified": row["last_verified"] if "last_verified" in keys else None,
    }


def _module_item(row: sqlite3.Row) -> CatalogSearchItem:
    badges = [row["catalog_status"]]
    if row["bifacial"]:
        badges.append("BIFACIAL")
    power = row["pmax_w"]
    tech = row["technology"]
    subtitle = " / ".join(x for x in [
        f"{power:g} W" if power is not None else None, tech,
    ] if x)
    return CatalogSearchItem(
        id=row["catalog_id"], catalog_id=row["catalog_id"],
        revision=row["revision"], kind="PV_MODULE",
        label=f"{row['manufacturer']} | {row['model']}",
        subtitle=subtitle or None, badges=badges,
        key_specs={
            "pmax_w": power, "voc_v": row["voc_v"], "vmp_v": row["vmp_v"],
            "isc_a": row["isc_a"], "imp_a": row["imp_a"],
            "efficiency_percent": (
                row["efficiency_fraction"] * 100
                if row["efficiency_fraction"] is not None else None
            ),
            "pmax_temp_coeff_per_c": row["pmax_temp_coeff_per_c"],
            "voc_temp_coeff_per_c": row["voc_temp_coeff_per_c"],
            "vmp_temp_coeff_per_c": row["vmp_temp_coeff_per_c"],
            "isc_temp_coeff_per_c": row["isc_temp_coeff_per_c"],
            "noct_c": row["noct_c"], "nmot_c": row["nmot_c"],
            "max_system_voltage_v": row["max_system_voltage_v"],
            "max_fuse_a": row["max_fuse_a"],
            "width_m": row["width_m"], "height_m": row["height_m"],
            "weight_kg": row["weight_kg"],
            "technology": tech, "bifacial": bool(row["bifacial"])
            if row["bifacial"] is not None else None,
            "bifaciality_fraction": row["bifaciality_fraction"],
        },
        verification=row["verification_status"], status=row["catalog_status"],
        **_equipment_quality(row),
    )


def _inverter_item(row: sqlite3.Row) -> CatalogSearchItem:
    battery_supported = any(
        row[x] is not None for x in ("battery_voltage_min_v", "battery_voltage_max_v")
    ) or row["operating_mode"] == "HYBRID" or row["inverter_type"] == "HYBRID"
    badges = [row["catalog_status"]]
    if row["inverter_type"]:
        badges.append(row["inverter_type"])
    if row["operating_mode"] == "HYBRID":
        badges.append("HYBRID")
    subtitle = " / ".join(x for x in [
        f"{row['rated_ac_power_kw']:g} kW"
        if row["rated_ac_power_kw"] is not None else None,
        row["inverter_type"], row["ac_phase"],
    ] if x)
    return CatalogSearchItem(
        id=row["catalog_id"], catalog_id=row["catalog_id"],
        revision=row["revision"], kind="INVERTER",
        label=f"{row['manufacturer']} | {row['model']}",
        subtitle=subtitle or None, badges=list(dict.fromkeys(badges)),
        key_specs={
            "rated_ac_power_kw": row["rated_ac_power_kw"],
            "max_apparent_power_kva": row["max_apparent_power_kva"],
            "max_dc_voltage_v": row["max_dc_voltage_v"],
            "startup_voltage_v": row["startup_voltage_v"],
            "mppt_min_voltage_v": row["mppt_min_voltage_v"],
            "mppt_max_voltage_v": row["mppt_max_voltage_v"],
            "mppt_count": row["mppt_count"], "input_count": row["input_count"],
            "max_current_per_mppt_a": row["max_current_per_mppt_a"],
            "max_isc_per_mppt_a": row["max_isc_per_mppt_a"],
            "phase": row["ac_phase"], "ac_voltage_v": row["ac_voltage_v"],
            "frequency_hz": row["frequency_hz"],
            "efficiency_fraction": row["efficiency_fraction"],
            "euro_efficiency_fraction": row["euro_efficiency_fraction"],
            "width_m": row["width_m"], "height_m": row["height_m"],
            "depth_m": row["depth_m"], "weight_kg": row["weight_kg"],
            "battery_supported": battery_supported,
        },
        verification=row["verification_status"], status=row["catalog_status"],
        **_equipment_quality(row),
    )


def _battery_protocols(row: sqlite3.Row) -> list[str]:
    out: list[str] = []
    if row["bms"]:
        out.append(row["bms"])
    if row["can_supported"]:
        out.append("CAN")
    if row["rs485_supported"]:
        out.append("RS485")
    if row["modbus_supported"]:
        out.append("Modbus")
    return list(dict.fromkeys(out))


def _battery_item(row: sqlite3.Row) -> CatalogSearchItem:
    badges = [row["catalog_status"]]
    if row["chemistry"]:
        badges.append(row["chemistry"])
    if row["battery_architecture"]:
        badges.append(row["battery_architecture"])
    energy = row["nominal_energy_kwh"]
    subtitle = " / ".join(x for x in [
        f"{energy:g} kWh" if energy is not None else None,
        row["chemistry"], row["battery_architecture"],
    ] if x)
    return CatalogSearchItem(
        id=row["catalog_id"], catalog_id=row["catalog_id"],
        revision=row["revision"], kind="BATTERY",
        label=f"{row['manufacturer']} | {row['model']}",
        subtitle=subtitle or None, badges=badges,
        key_specs={
            "vmin_v": row["vmin_v"], "nominal_voltage_v": row["vnom_v"],
            "vmax_v": row["vmax_v"], "capacity_ah": row["capacity_ah"],
            "nominal_kwh": energy, "usable_kwh": row["usable_energy_kwh"],
            "continuous_current_a": row["continuous_current_a"],
            "peak_current_a": row["peak_current_a"],
            "continuous_power_kw": row["continuous_power_kw"],
            "peak_power_kw": row["peak_power_kw"],
            "charge_power_max_kw": row["charge_power_max_kw"],
            "dod_fraction": row["dod_fraction"],
            "soc_min_fraction": row["soc_min_fraction"],
            "soc_max_fraction": row["soc_max_fraction"],
            "round_trip_efficiency": row["round_trip_efficiency"],
            "cycle_life": row["cycle_life"],
            "series_limit": row["series_limit"], "parallel_limit": row["parallel_limit"],
            "width_m": row["width_m"], "height_m": row["height_m"],
            "depth_m": row["depth_m"], "weight_kg": row["weight_kg"],
            "bms_protocols": _battery_protocols(row),
        },
        verification=row["verification_status"], status=row["catalog_status"],
        **_equipment_quality(row),
    )


def search_modules(db_path: str | Path, req: ModuleSearchRequest) -> CatalogSearchResult:
    equipment_catalog.initialize_catalog(db_path)
    with equipment_catalog._connection(db_path) as con:
        clauses = [_latest_equipment(), "e.equipment_type='PV_MODULE'"]
        params: list[Any] = []
        extra, extra_params = _catalog_status_clause(req)
        clauses.extend(extra); params.extend(extra_params)
        _apply_equipment_text(con, req, "PV_MODULE", clauses, params)
        field_filters = [
            ("e.series", req.series, "="),
            ("m.technology", req.technology, "="),
            ("m.cell_type", req.cell_type, "="),
            ("m.bifacial", None if req.bifacial is None else int(req.bifacial), "="),
            ("m.pmax_w", req.min_power_w, ">="), ("m.pmax_w", req.max_power_w, "<="),
            ("m.efficiency_fraction", req.min_efficiency, ">="),
            ("m.efficiency_fraction", req.max_efficiency, "<="),
            ("m.voc_v", req.min_voc, ">="), ("m.voc_v", req.max_voc, "<="),
            ("m.vmp_v", req.min_vmp, ">="), ("m.vmp_v", req.max_vmp, "<="),
            ("m.isc_a", req.min_isc, ">="), ("m.isc_a", req.max_isc, "<="),
            ("m.max_system_voltage_v", req.max_system_voltage, "<="),
        ]
        qpower, _ = _query_power(req.query)
        if qpower is not None and req.min_power_w is None and req.max_power_w is None:
            field_filters.extend([
                ("m.pmax_w", qpower * .95, ">="), ("m.pmax_w", qpower * 1.05, "<=")
            ])
        for field, value, op in field_filters:
            if value is not None:
                clauses.append(f"{field} {op} ?"); params.append(value)
        return _equipment_query(
            con, "pv_module_spec", "m", "PV_MODULE",
            req, clauses, params, _module_item,
        )


def search_inverters(db_path: str | Path, req: InverterSearchRequest) -> CatalogSearchResult:
    equipment_catalog.initialize_catalog(db_path)
    with equipment_catalog._connection(db_path) as con:
        clauses = [_latest_equipment(), "e.equipment_type='INVERTER'"]
        params: list[Any] = []
        extra, extra_params = _catalog_status_clause(req)
        clauses.extend(extra); params.extend(extra_params)
        _apply_equipment_text(con, req, "INVERTER", clauses, params)
        filters = [
            ("e.series", req.series, "="), ("i.inverter_type", req.inverter_type, "="),
            ("i.rated_ac_power_kw", req.min_ac_power_kw, ">="),
            ("i.rated_ac_power_kw", req.max_ac_power_kw, "<="),
            ("i.max_dc_voltage_v", req.max_dc_voltage, "<="),
            ("i.ac_phase", req.phase, "="), ("i.mppt_count", req.mppt_count, "="),
        ]
        qpower, _ = _query_power(req.query)
        if qpower is not None and req.min_ac_power_kw is None and req.max_ac_power_kw is None:
            kw = qpower / 1000.0
            filters.extend([
                ("i.rated_ac_power_kw", kw * .95, ">="),
                ("i.rated_ac_power_kw", kw * 1.05, "<="),
            ])
        for field, value, op in filters:
            if value is not None:
                clauses.append(f"{field} {op} ?"); params.append(value)
        if req.battery_supported is not None:
            expr = """(i.battery_voltage_min_v IS NOT NULL
                OR i.battery_voltage_max_v IS NOT NULL
                OR i.operating_mode='HYBRID' OR i.inverter_type='HYBRID')"""
            clauses.append(expr if req.battery_supported else f"NOT {expr}")
        if req.grid_tied is not None:
            clauses.append("i.operating_mode IN ('GRID_TIED','HYBRID')" if req.grid_tied else "i.operating_mode NOT IN ('GRID_TIED','HYBRID')")
        if req.off_grid is not None:
            clauses.append("i.operating_mode='OFF_GRID'" if req.off_grid else "coalesce(i.operating_mode,'')!='OFF_GRID'")
        if req.hybrid is not None:
            expr = "(i.operating_mode='HYBRID' OR i.inverter_type='HYBRID')"
            clauses.append(expr if req.hybrid else f"NOT {expr}")
        return _equipment_query(
            con, "inverter_spec", "i", "INVERTER",
            req, clauses, params, _inverter_item,
        )


def search_batteries(db_path: str | Path, req: BatterySearchRequest) -> CatalogSearchResult:
    equipment_catalog.initialize_catalog(db_path)
    with equipment_catalog._connection(db_path) as con:
        clauses = [_latest_equipment(), "e.equipment_type='BATTERY'"]
        params: list[Any] = []
        extra, extra_params = _catalog_status_clause(req)
        clauses.extend(extra); params.extend(extra_params)
        query_energy_kwh, text_tokens = _query_energy(req.query)
        _apply_equipment_text(
            con, req, "BATTERY", clauses, params, text_tokens=text_tokens
        )
        filters = [
            ("e.series", req.series, "="), ("b.chemistry", req.chemistry, "="),
            ("b.nominal_energy_kwh", req.min_nominal_kwh, ">="),
            ("b.nominal_energy_kwh", req.max_nominal_kwh, "<="),
            ("b.usable_energy_kwh", req.min_usable_kwh, ">="),
            ("b.usable_energy_kwh", req.max_usable_kwh, "<="),
            ("b.vnom_v", req.min_voltage, ">="), ("b.vnom_v", req.max_voltage, "<="),
        ]
        if (
            query_energy_kwh is not None
            and req.min_nominal_kwh is None
            and req.max_nominal_kwh is None
            and req.min_usable_kwh is None
            and req.max_usable_kwh is None
        ):
            filters.extend([
                ("b.nominal_energy_kwh", query_energy_kwh * 0.85, ">="),
                ("b.nominal_energy_kwh", query_energy_kwh * 1.15, "<="),
            ])
        for field, value, op in filters:
            if value is not None:
                clauses.append(f"{field} {op} ?"); params.append(value)
        if req.voltage_class:
            mapping = {
                "LV": "LV_BATTERY", "HV": "HV_BATTERY", "MODULE": "BATTERY_MODULE",
                "RACK": "RACK_BATTERY", "CABINET": "BATTERY_CABINET",
                "BESS": "INTEGRATED_BESS",
            }
            clauses.append("b.battery_architecture=?")
            params.append(mapping.get(req.voltage_class.upper(), req.voltage_class))
        min_continuous_power = (
            req.min_continuous_power_kw
            if req.min_continuous_power_kw is not None
            else req.continuous_power
        )
        if min_continuous_power is not None:
            clauses.append("b.continuous_power_kw>=?")
            params.append(min_continuous_power)
        if req.max_continuous_power_kw is not None:
            clauses.append("b.continuous_power_kw<=?")
            params.append(req.max_continuous_power_kw)
        if req.bms_protocol:
            proto = req.bms_protocol.casefold()
            if proto == "can":
                clauses.append("b.can_supported=1")
            elif proto == "rs485":
                clauses.append("b.rs485_supported=1")
            elif proto == "modbus":
                clauses.append("b.modbus_supported=1")
            else:
                clauses.append("lower(coalesce(b.bms,'')) LIKE ? ESCAPE '^'")
                params.append(_like(req.bms_protocol))
        return _equipment_query(
            con, "battery_spec", "b", "BATTERY",
            req, clauses, params, _battery_item,
        )


def _equipment_query(
    con, typed_table: str, typed_alias: str, kind: str,
    req, clauses, params, mapper,
):
    sort_maps = {
        "PV_MODULE": {
            "manufacturer": "e.manufacturer_norm", "model": "e.model_norm",
            "power": "m.pmax_w", "efficiency": "m.efficiency_fraction",
        },
        "INVERTER": {
            "manufacturer": "e.manufacturer_norm", "model": "e.model_norm",
            "rated_power": "i.rated_ac_power_kw", "power": "i.rated_ac_power_kw",
        },
        "BATTERY": {
            "manufacturer": "e.manufacturer_norm", "model": "e.model_norm",
            "energy": "b.nominal_energy_kwh", "power": "b.continuous_power_kw",
        },
    }
    sort = sort_maps[kind].get(req.sort_by)
    if sort is None:
        raise ValueError(f"Unsupported sort_by for {kind}: {req.sort_by}")
    direction = "DESC" if req.sort_direction == "desc" else "ASC"
    where = " AND ".join(clauses)
    source_sql = _source_type_sql("e", "catalog_id")
    source_reference_sql = _source_field_sql("e", "catalog_id", "source_reference")
    source_hash_sql = _source_field_sql("e", "catalog_id", "document_hash")
    source_revision_sql = _source_field_sql("e", "catalog_id", "document_revision")
    source_confidence_sql = _source_field_sql("e", "catalog_id", "confidence")
    source_last_verified_sql = _source_field_sql("e", "catalog_id", "last_verified")
    select = (
        f"SELECT e.*, {typed_alias}.*, {source_sql} AS source_type, "
        f"{source_reference_sql} AS source_reference, "
        f"{source_hash_sql} AS source_document_hash, "
        f"{source_revision_sql} AS source_document_revision, "
        f"{source_confidence_sql} AS source_confidence, "
        f"{source_last_verified_sql} AS source_last_verified "
        "FROM equipment_record e "
        f"JOIN {typed_table} {typed_alias} "
        f"ON {typed_alias}.catalog_id=e.catalog_id "
        f"AND {typed_alias}.revision=e.revision "
    )
    count_sql = (
        "SELECT COUNT(*) FROM equipment_record e "
        f"JOIN {typed_table} {typed_alias} "
        f"ON {typed_alias}.catalog_id=e.catalog_id "
        f"AND {typed_alias}.revision=e.revision WHERE " + where
    )
    total = con.execute(count_sql, params).fetchone()[0]
    sql = (
        select + " WHERE " + where + f" ORDER BY {sort} {direction}, "
        "e.manufacturer_norm ASC, e.model_norm ASC, e.catalog_id ASC, "
        "e.revision DESC LIMIT ? OFFSET ?"
    )
    rows = con.execute(sql, [*params, req.limit, req.offset]).fetchall()
    return _page(rows, total, req, mapper)


def _load_item(row: sqlite3.Row) -> CatalogSearchItem:
    badges = [row["catalog_status"]]
    if row["motor_load"]:
        badges.append("MOTOR")
    if row["criticality"] != "NON_CRITICAL":
        badges.append("CRITICAL")
    power = row["typical_power_w"] or row["rated_power_w"]
    subtitle = " / ".join(x for x in [
        f"{power / 1000:g} kW" if power and power >= 1000 else (
            f"{power:g} W" if power else None
        ),
        row["phase"], "Motor" if row["motor_load"] else None,
    ] if x)
    return CatalogSearchItem(
        id=row["load_id"], catalog_id=row["load_id"], revision=row["revision"],
        kind="LOAD", label=row["device_name"], subtitle=subtitle or None,
        badges=badges,
        key_specs={
            "sector": row["sector"], "category": row["category"],
            "subcategory": row["subcategory"], "load_type": row["load_type"],
            "rated_power_w": row["rated_power_w"],
            "typical_power_w": row["typical_power_w"],
            "voltage_v": row["voltage_v"], "phase": row["phase"],
            "motor": bool(row["motor_load"]), "criticality": row["criticality"],
        },
        verification=row["verification_status"], status=row["catalog_status"],
        source_type=row["source_type"], last_verified=row["last_verified"],
    )


def search_loads(db_path: str | Path, req: LoadSearchRequest) -> CatalogSearchResult:
    load_catalog.initialize_catalog(db_path)
    path = Path(db_path)
    with load_catalog._connect(path) as con:
        clauses = ["""l.revision=(
            SELECT MAX(l2.revision) FROM load_catalog l2 WHERE l2.load_id=l.load_id
        )"""]
        params: list[Any] = []
        if req.status:
            clauses.append("l.catalog_status=?"); params.append(req.status)
        if req.verified_only:
            clauses.extend([
                "l.catalog_status='VERIFIED'", "l.verification_status='VERIFIED'"
            ])
        exact = [
            ("l.sector", req.sector), ("l.category_norm", normalize_search(req.category) if req.category else None),
            ("l.subcategory_norm", normalize_search(req.subcategory) if req.subcategory else None),
            ("l.load_type", req.load_type), ("l.phase", req.phase),
        ]
        for field, value in exact:
            if value is not None:
                clauses.append(f"{field}=?"); params.append(value)
        if req.manufacturer:
            clauses.append("l.manufacturer_norm=?")
            params.append(equipment_catalog.normalize_identity(req.manufacturer))
        if req.model:
            clauses.append("l.model_norm=?")
            params.append(equipment_catalog.normalize_identity(req.model))
        if req.device:
            clauses.append("l.device_name_norm LIKE ? ESCAPE '^'")
            params.append(_like(req.device))
        if req.generic_name:
            clauses.append("l.generic_name_norm LIKE ? ESCAPE '^'")
            params.append(_like(req.generic_name))
        qpower, tokens = _query_power(req.query)
        for token in tokens:
            needle = _like(token)
            clauses.append("""(
                replace(replace(l.device_name_norm,'-',' '),'_',' ') LIKE ? ESCAPE '^'
                OR replace(replace(l.generic_name_norm,'-',' '),'_',' ') LIKE ? ESCAPE '^'
                OR l.category_norm LIKE ? ESCAPE '^'
                OR l.subcategory_norm LIKE ? ESCAPE '^'
                OR coalesce(l.manufacturer_norm,'') LIKE ? ESCAPE '^'
                OR coalesce(l.model_norm,'') LIKE ? ESCAPE '^'
            )""")
            params.extend([needle] * 6)
        power_expr = "coalesce(l.typical_power_w,l.rated_power_w,l.min_power_w,l.max_power_w)"
        min_power = req.min_power_w
        max_power = req.max_power_w
        if qpower is not None and min_power is None and max_power is None:
            min_power, max_power = qpower * .90, qpower * 1.10
        if min_power is not None:
            clauses.append(f"{power_expr}>=?"); params.append(min_power)
        if max_power is not None:
            clauses.append(f"{power_expr}<=?"); params.append(max_power)
        if req.voltage is not None:
            clauses.append("l.voltage_v=?"); params.append(req.voltage)
        if req.motor_only is not None:
            clauses.append("l.motor_load=?"); params.append(int(req.motor_only))
        if req.critical_only is not None:
            clauses.append(
                "l.criticality!='NON_CRITICAL'" if req.critical_only
                else "l.criticality='NON_CRITICAL'"
            )
        if req.source_type:
            clauses.append("""EXISTS (
                SELECT 1 FROM load_source sx WHERE sx.load_id=l.load_id
                AND sx.revision=l.revision AND sx.source_type=?
            )""")
            params.append(req.source_type)
        sort_map = {
            "device": "l.device_name_norm", "power": power_expr,
            "category": "l.category_norm", "manufacturer": "l.manufacturer_norm",
            "model": "l.model_norm",
        }
        sort = sort_map.get(req.sort_by)
        if sort is None:
            raise ValueError(f"Unsupported sort_by for LOAD: {req.sort_by}")
        direction = "DESC" if req.sort_direction == "desc" else "ASC"
        where = " AND ".join(clauses)
        source_sql = """(
            SELECT sx.source_type FROM load_source sx
            WHERE sx.load_id=l.load_id AND sx.revision=l.revision
            ORDER BY sx.source_id LIMIT 1
        )"""
        total = con.execute(
            "SELECT COUNT(*) FROM load_catalog l WHERE " + where, params
        ).fetchone()[0]
        sql = (
            "SELECT l.*, " + source_sql + " AS source_type "
            "FROM load_catalog l WHERE " + where +
            f" ORDER BY {sort} {direction}, l.device_name_norm ASC, "
            "l.load_id ASC, l.revision DESC LIMIT ? OFFSET ?"
        )
        rows = con.execute(sql, [*params, req.limit, req.offset]).fetchall()
        return _page(rows, total, req, _load_item)


def load_taxonomy(
    db_path: str | Path, *, sector: str | None = None,
    category: str | None = None, subcategory: str | None = None,
) -> dict[str, list[str]]:
    load_catalog.initialize_catalog(db_path)
    with load_catalog._connect(Path(db_path)) as con:
        sectors = [r[0] for r in con.execute(
            "SELECT DISTINCT sector FROM load_catalog ORDER BY sector"
        )]
        categories: list[str] = []
        subcategories: list[str] = []
        devices: list[str] = []
        if sector:
            categories = [r[0] for r in con.execute(
                "SELECT DISTINCT category FROM load_catalog WHERE sector=? ORDER BY category",
                (sector,),
            )]
        if sector and category:
            subcategories = [r[0] for r in con.execute(
                """SELECT DISTINCT subcategory FROM load_catalog
                   WHERE sector=? AND category_norm=? ORDER BY subcategory""",
                (sector, equipment_catalog.normalize_identity(category)),
            )]
        if sector and category and subcategory:
            devices = [r[0] for r in con.execute(
                """SELECT DISTINCT device_name FROM load_catalog
                   WHERE sector=? AND category_norm=? AND subcategory_norm=?
                   ORDER BY device_name""",
                (
                    sector, equipment_catalog.normalize_identity(category),
                    equipment_catalog.normalize_identity(subcategory),
                ),
            )]
    return {
        "sectors": sectors, "categories": categories,
        "subcategories": subcategories, "devices": devices,
    }


def resolve_equipment(
    db_path: str | Path, catalog_id: str, revision: int | None = None,
) -> dict | None:
    return equipment_catalog.get_equipment(db_path, catalog_id, revision)


def resolve_load(
    db_path: str | Path, catalog_id: str, revision: int | None = None,
) -> dict | None:
    return load_catalog.get_load(db_path, catalog_id, revision)


def pin_selection(
    equipment_db: str | Path, load_db: str | Path, *,
    kind: str, catalog_id: str, revision: int,
) -> CatalogSelectionPin:
    if kind == "LOAD":
        record = resolve_load(load_db, catalog_id, revision)
    else:
        record = resolve_equipment(equipment_db, catalog_id, revision)
    if record is None:
        raise ValueError("Catalog selection revision not found")
    sources = record.get("sources") or []
    source_type = sources[0].get("source_type") if sources else None
    return CatalogSelectionPin(
        kind=kind, catalog_id=catalog_id, revision=revision,
        source_type=source_type,
        verification=record.get("verification_status", "UNVERIFIED"),
        selected_at=datetime.now(timezone.utc), snapshot=record,
    )


def validate_custom(selection: CustomProjectSelection) -> CustomProjectSelection:
    # Deliberately no database write: custom items live in project state only.
    if not selection.specification:
        raise ValueError("Custom selection requires specification")
    return selection


def health(equipment_db: str | Path, load_db: str | Path) -> dict:
    equipment_catalog.initialize_catalog(equipment_db)
    load_catalog.initialize_catalog(load_db)
    with equipment_catalog._connection(equipment_db) as con:
        status = {
            row["catalog_status"]: row["n"]
            for row in con.execute(
                """SELECT catalog_status, COUNT(*) n FROM equipment_record
                   GROUP BY catalog_status"""
            )
        }
        sources = {
            row["source_type"]: row["n"]
            for row in con.execute(
                """SELECT source_type, COUNT(DISTINCT catalog_id || ':' || revision) n
                   FROM equipment_source GROUP BY source_type"""
            )
        }
    with load_catalog._connect(Path(load_db)) as con:
        load_status = {
            row["catalog_status"]: row["n"]
            for row in con.execute(
                "SELECT catalog_status, COUNT(*) n FROM load_catalog GROUP BY catalog_status"
            )
        }
        load_sources = {
            row["source_type"]: row["n"]
            for row in con.execute(
                """SELECT source_type, COUNT(DISTINCT load_id || ':' || revision) n
                   FROM load_source GROUP BY source_type"""
            )
        }
    return {
        "equipment": equipment_catalog.catalog_status(equipment_db),
        "loads": load_catalog.catalog_status(load_db),
        "equipment_status_distribution": status,
        "load_status_distribution": load_status,
        "equipment_source_distribution": sources,
        "load_source_distribution": load_sources,
    }
