"""SQLite-backed master equipment catalog with immutable revisions."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from ..platform.equipment import (
    BatteryCatalogRecord, CatalogRecord, InverterCatalogRecord,
    PVModuleCatalogRecord,
)
from .sqlite_common import (
    apply_column_migrations,
    connect as _connection,
    escape_like as _escape_like,
    iso_value as _iso,
)

_SCHEMA = Path(__file__).resolve().parents[1] / "sql" / "equipment_catalog.sql"
_SCHEMA_VERSION = '2.2'
_MIGRATION_VERSION = 6

_COLUMN_MIGRATIONS = {
    'equipment_record': {
        'effective_date': 'TEXT',
        'superseded_revision': 'INTEGER',
        'ingestion_timestamp': 'TEXT',
        'conflict_status': "TEXT NOT NULL DEFAULT 'NONE'",
        'catalog_status': "TEXT NOT NULL DEFAULT 'UNKNOWN'",
    },
    'pv_module_spec': {
        'mechanical_load_pa': 'REAL',
        'operating_temperature_min_c': 'REAL',
        'operating_temperature_max_c': 'REAL',
        'vmp_temp_coeff_per_c': 'REAL',
    },
    'inverter_spec': {
        'max_apparent_power_kva': 'REAL',
        'ac_voltage_v': 'REAL',
        'ac_phase': 'TEXT',
        'frequency_hz': 'REAL',
        'rated_ac_current_a': 'REAL',
        'grid_connection': 'TEXT',
        'nominal_dc_voltage_v': 'REAL',
        'full_power_mppt_min_voltage_v': 'REAL',
        'full_power_mppt_max_voltage_v': 'REAL',
        'euro_efficiency_fraction': 'REAL',
        'power_factor_min': 'REAL',
        'power_factor_max': 'REAL',
        'thd_fraction': 'REAL',
        'charge_current_max_a': 'REAL',
        'discharge_current_max_a': 'REAL',
        'battery_charge_power_max_kw': 'REAL',
        'battery_discharge_power_max_kw': 'REAL',
        'surge_duration_s': 'REAL',
        'surge_apparent_power_kva': 'REAL',
        'input_count': 'INTEGER',
        'supported_battery_chemistries_json': "TEXT NOT NULL DEFAULT '[]'",
        'approved_batteries_json': "TEXT NOT NULL DEFAULT '[]'",
        'incompatible_batteries_json': "TEXT NOT NULL DEFAULT '[]'",
        'minimum_bms_firmware': 'TEXT',
        'protocol_version': 'TEXT',
        'ip_rating': 'TEXT',
        'operating_temperature_min_c': 'REAL',
        'operating_temperature_max_c': 'REAL',
        'operating_mode': 'TEXT',
        'width_m': 'REAL',
        'height_m': 'REAL',
        'depth_m': 'REAL',
        'weight_kg': 'REAL',
    },
    'battery_spec': {
        'charge_c_rate': 'REAL',
        'discharge_c_rate': 'REAL',
        'charge_current_max_a': 'REAL',
        'discharge_current_max_a': 'REAL',
        'charge_power_max_kw': 'REAL',
        'modbus_supported': 'INTEGER',
        'ip_rating': 'TEXT',
        'operating_temperature_min_c': 'REAL',
        'operating_temperature_max_c': 'REAL',
        'weight_kg': 'REAL',
        'warranty_years': 'REAL',
        'minimum_inverter_firmware': 'TEXT',
        'protocol_version': 'TEXT',
        'incompatible_inverters_json': "TEXT NOT NULL DEFAULT '[]'",
        'battery_architecture': 'TEXT',
        'width_m': 'REAL',
        'height_m': 'REAL',
        'depth_m': 'REAL',
    },
}

_MODELS = {
    'PV_MODULE': PVModuleCatalogRecord,
    'INVERTER': InverterCatalogRecord,
    'BATTERY': BatteryCatalogRecord,
}
_TABLES = {
    'PV_MODULE': 'pv_module_spec',
    'INVERTER': 'inverter_spec',
    'BATTERY': 'battery_spec',
}

_COMMON_FIELDS = {
    'catalog_id', 'revision', 'equipment_type', 'manufacturer', 'series', 'model',
    'lifecycle_status', 'catalog_status', 'verification_status', 'last_verified', 'confidence',
    'effective_date', 'superseded_revision', 'ingestion_timestamp', 'conflict_status',
    'sources', 'parameter_provenance',
}
_SPEC_FIELDS = {
    'PV_MODULE': (
        'technology', 'cell_type', 'pmax_w', 'voc_v', 'vmp_v', 'isc_a', 'imp_a',
        'efficiency_fraction', 'pmax_temp_coeff_per_c', 'voc_temp_coeff_per_c',
        'vmp_temp_coeff_per_c', 'isc_temp_coeff_per_c', 'noct_c', 'nmot_c', 'max_system_voltage_v',
        'max_fuse_a', 'width_m', 'height_m', 'thickness_m', 'weight_kg',
        'cell_count', 'connector', 'mechanical_load_pa',
        'operating_temperature_min_c', 'operating_temperature_max_c',
        'bifacial', 'bifaciality_fraction', 'warranty_years', 'certifications',
    ),
    'INVERTER': (
        'inverter_type', 'operating_mode', 'rated_ac_power_kw', 'max_ac_power_kw',
        'max_apparent_power_kva', 'ac_voltage_v', 'ac_phase', 'frequency_hz',
        'rated_ac_current_a', 'grid_connection', 'rated_dc_power_kw', 'max_dc_power_kw',
        'max_dc_voltage_v', 'startup_voltage_v', 'nominal_dc_voltage_v',
        'mppt_min_voltage_v', 'mppt_max_voltage_v',
        'full_power_mppt_min_voltage_v', 'full_power_mppt_max_voltage_v',
        'mppt_count', 'inputs_per_mppt', 'input_count', 'max_current_per_mppt_a',
        'max_isc_per_mppt_a', 'efficiency_fraction', 'euro_efficiency_fraction',
        'power_factor_min', 'power_factor_max', 'thd_fraction', 'surge_power_kw',
        'surge_apparent_power_kva', 'overload_fraction', 'battery_voltage_min_v', 'battery_voltage_max_v',
        'battery_current_max_a', 'charge_current_max_a', 'discharge_current_max_a',
        'battery_charge_power_max_kw', 'battery_discharge_power_max_kw',
        'surge_duration_s', 'can_supported', 'rs485_supported', 'modbus_supported',
        'supported_battery_chemistries', 'approved_batteries', 'incompatible_batteries',
        'minimum_bms_firmware', 'protocol_version', 'ip_rating',
        'operating_temperature_min_c', 'operating_temperature_max_c',
        'width_m', 'height_m', 'depth_m', 'weight_kg',
    ),
    'BATTERY': (
        'battery_architecture', 'chemistry', 'vmin_v', 'vnom_v', 'vmax_v', 'capacity_ah',
        'nominal_energy_kwh', 'usable_energy_kwh', 'continuous_current_a',
        'peak_current_a', 'charge_current_max_a', 'discharge_current_max_a',
        'continuous_power_kw', 'peak_power_kw', 'charge_power_max_kw',
        'peak_duration_s', 'c_rate', 'charge_c_rate', 'discharge_c_rate',
        'dod_fraction', 'soc_min_fraction', 'soc_max_fraction',
        'round_trip_efficiency', 'cycle_life', 'series_limit', 'parallel_limit',
        'bms', 'can_supported', 'rs485_supported', 'modbus_supported',
        'minimum_inverter_firmware', 'protocol_version', 'ip_rating',
        'operating_temperature_min_c', 'operating_temperature_max_c',
        'width_m', 'height_m', 'depth_m', 'weight_kg', 'warranty_years',
        'compatible_inverters', 'incompatible_inverters',
    ),
}
_DB_FIELD = {
    'certifications': 'certifications_json',
    'compatible_inverters': 'compatible_inverters_json',
    'incompatible_inverters': 'incompatible_inverters_json',
    'supported_battery_chemistries': 'supported_battery_chemistries_json',
    'approved_batteries': 'approved_batteries_json',
    'incompatible_batteries': 'incompatible_batteries_json',
}
_JSON_FIELDS = {
    'certifications', 'compatible_inverters', 'incompatible_inverters',
    'supported_battery_chemistries', 'approved_batteries', 'incompatible_batteries',
}
_BOOL_FIELDS = {
    'bifacial', 'can_supported', 'rs485_supported', 'modbus_supported',
}


def normalize_identity(value: str) -> str:
    text = unicodedata.normalize('NFKC', value).casefold().strip()
    return re.sub(r'\s+', ' ', text)


def stable_catalog_id(equipment_type: str, manufacturer: str, model: str) -> str:
    if equipment_type not in _MODELS:
        raise ValueError('Unsupported equipment_type')
    identity = '|'.join((
        equipment_type,
        normalize_identity(manufacturer),
        normalize_identity(model),
    ))
    digest = hashlib.sha256(identity.encode('utf-8')).hexdigest()[:20]
    return f"eq.{equipment_type.lower()}.{digest}"


def _catalog_status_existing(path: Path) -> dict:
    with _connection(path) as con:
        count = con.execute('SELECT COUNT(*) FROM equipment_record').fetchone()[0]
        rows = con.execute(
            'SELECT equipment_type, COUNT(*) AS n '
            'FROM equipment_record GROUP BY equipment_type ORDER BY equipment_type'
        ).fetchall()
        schema_row = con.execute(
            'SELECT schema_version, migration_version FROM catalog_schema_version WHERE singleton_id=1'
        ).fetchone()
        open_conflicts = con.execute(
            "SELECT COUNT(*) FROM equipment_spec_conflict WHERE status='OPEN'"
        ).fetchone()[0]
        quality_rows = con.execute(
            """SELECT equipment_type, catalog_status, verification_status, confidence,
                      COUNT(*) AS n
               FROM equipment_record e
               WHERE revision=(
                   SELECT MAX(e2.revision) FROM equipment_record e2
                   WHERE e2.catalog_id=e.catalog_id
               )
               GROUP BY equipment_type, catalog_status, verification_status, confidence
               ORDER BY equipment_type, n DESC"""
        ).fetchall()
        source_rows = con.execute(
            """SELECT e.equipment_type, s.source_type, COUNT(*) AS n
               FROM equipment_record e
               JOIN equipment_source s
                 ON s.catalog_id=e.catalog_id AND s.revision=e.revision
               WHERE e.revision=(
                   SELECT MAX(e2.revision) FROM equipment_record e2
                   WHERE e2.catalog_id=e.catalog_id
               )
               GROUP BY e.equipment_type, s.source_type
               ORDER BY e.equipment_type, n DESC"""
        ).fetchall()
    return {
        'state': 'READY',
        'path': str(path),
        'schema_version': schema_row['schema_version'] if schema_row else _SCHEMA_VERSION,
        'migration_version': schema_row['migration_version'] if schema_row else _MIGRATION_VERSION,
        'record_count': count,
        'counts_by_type': {row['equipment_type']: row['n'] for row in rows},
        'quality_counts': [dict(row) for row in quality_rows],
        'source_counts': [dict(row) for row in source_rows],
        'open_conflict_count': open_conflicts,
    }


def initialize_catalog(db_path: str | Path) -> dict:
    path = Path(db_path)
    schema = _SCHEMA.read_text(encoding='utf-8')
    now = datetime.now(timezone.utc).isoformat()
    with _connection(path) as con:
        con.executescript(schema)
        apply_column_migrations(con, _COLUMN_MIGRATIONS)
        con.execute(
            '''INSERT INTO catalog_schema_version (
                   singleton_id, schema_version, migration_version, updated_at
               ) VALUES (1, ?, ?, ?)
               ON CONFLICT(singleton_id) DO UPDATE SET
                   schema_version=excluded.schema_version,
                   migration_version=excluded.migration_version,
                   updated_at=excluded.updated_at''',
            (_SCHEMA_VERSION, _MIGRATION_VERSION, now),
        )
    return _catalog_status_existing(path)


def _spec_value(field: str, value):
    if field in _JSON_FIELDS:
        return json.dumps(value, ensure_ascii=False, separators=(',', ':'))
    if field in _BOOL_FIELDS and value is not None:
        return int(value)
    return value


def insert_revision(db_path: str | Path, record: CatalogRecord) -> dict:
    initialize_catalog(db_path)
    payload = record.model_dump(mode='python')
    now = datetime.now(timezone.utc).isoformat()
    common = (
        record.catalog_id, record.revision, record.equipment_type,
        record.manufacturer, normalize_identity(record.manufacturer),
        record.series, record.model, normalize_identity(record.model),
        record.lifecycle_status, record.catalog_status, record.verification_status,
        _iso(record.last_verified), record.confidence,
        _iso(record.effective_date), record.superseded_revision,
        _iso(record.ingestion_timestamp), record.conflict_status, now,
    )
    try:
        with _connection(db_path) as con:
            con.execute(
                '''INSERT INTO equipment_record (
                    catalog_id, revision, equipment_type, manufacturer,
                    manufacturer_norm, series, model, model_norm,
                    lifecycle_status, catalog_status, verification_status, last_verified,
                    confidence, effective_date, superseded_revision,
                    ingestion_timestamp, conflict_status, created_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                common,
            )
            fields = _SPEC_FIELDS[record.equipment_type]
            columns = ['catalog_id', 'revision'] + [_DB_FIELD.get(f, f) for f in fields]
            values = [record.catalog_id, record.revision] + [
                _spec_value(f, payload.get(f)) for f in fields
            ]
            table = _TABLES[record.equipment_type]
            marks = ','.join('?' for _ in columns)
            con.execute(
                f"INSERT INTO {table} ({','.join(columns)}) VALUES ({marks})",
                values,
            )
            for source in record.sources:
                con.execute(
                    '''INSERT INTO equipment_source (
                        source_id, catalog_id, revision, source_type,
                        source_reference, source_date, document_hash,
                        document_revision, verification_status, last_verified,
                        confidence, notes
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)''',
                    (
                        source.source_id, record.catalog_id, record.revision,
                        source.source_type, source.source_reference,
                        _iso(source.source_date), source.document_hash,
                        source.document_revision, source.verification_status,
                        _iso(source.last_verified), source.confidence,
                        source.notes,
                    ),
                )
            for item in record.parameter_provenance:
                con.execute(
                    '''INSERT INTO equipment_parameter_provenance (
                        catalog_id, revision, parameter_name, source_id, page,
                        raw_label, raw_value, normalized_value, unit,
                        extraction_method, verification_status, confidence
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)''',
                    (
                        record.catalog_id, record.revision, item.parameter_name,
                        item.source_id, item.page, item.raw_label, item.raw_value,
                        item.normalized_value, item.unit, item.extraction_method,
                        item.verification_status, item.confidence,
                    ),
                )
    except sqlite3.IntegrityError as exc:
        raise ValueError(
            f"Equipment revision already exists or violates catalog integrity: {exc}"
        ) from None
    result = get_equipment(db_path, record.catalog_id, record.revision)
    if result is None:
        raise RuntimeError('Inserted equipment revision could not be read back')
    return result


def _decode_spec(kind: str, row: sqlite3.Row) -> dict:
    out = {}
    for field in _SPEC_FIELDS[kind]:
        value = row[_DB_FIELD.get(field, field)]
        if field in _JSON_FIELDS:
            value = json.loads(value or '[]')
        elif field in _BOOL_FIELDS and value is not None:
            value = bool(value)
        out[field] = value
    return out
def get_equipment(
    db_path: str | Path, catalog_id: str, revision: int | None = None
) -> dict | None:
    initialize_catalog(db_path)
    with _connection(db_path) as con:
        if revision is None:
            common = con.execute(
                '''SELECT * FROM equipment_record
                   WHERE catalog_id = ? ORDER BY revision DESC LIMIT 1''',
                (catalog_id,),
            ).fetchone()
        else:
            common = con.execute(
                '''SELECT * FROM equipment_record
                   WHERE catalog_id = ? AND revision = ?''',
                (catalog_id, revision),
            ).fetchone()
        if common is None:
            return None
        kind = common['equipment_type']
        spec = con.execute(
            f"SELECT * FROM {_TABLES[kind]} WHERE catalog_id=? AND revision=?",
            (common['catalog_id'], common['revision']),
        ).fetchone()
        if spec is None:
            raise RuntimeError('Catalog record is missing its typed specification')
        sources = con.execute(
            '''SELECT * FROM equipment_source
               WHERE catalog_id=? AND revision=? ORDER BY source_id''',
            (common['catalog_id'], common['revision']),
        ).fetchall()
        parameter_rows = con.execute(
            '''SELECT * FROM equipment_parameter_provenance
               WHERE catalog_id=? AND revision=?
               ORDER BY parameter_name, source_id, extraction_method''',
            (common['catalog_id'], common['revision']),
        ).fetchall()
    payload = {
        'catalog_id': common['catalog_id'],
        'revision': common['revision'],
        'equipment_type': kind,
        'manufacturer': common['manufacturer'],
        'series': common['series'],
        'model': common['model'],
        'lifecycle_status': common['lifecycle_status'],
        'catalog_status': common['catalog_status'],
        'verification_status': common['verification_status'],
        'last_verified': common['last_verified'],
        'confidence': common['confidence'],
        'effective_date': common['effective_date'],
        'superseded_revision': common['superseded_revision'],
        'ingestion_timestamp': common['ingestion_timestamp'],
        'conflict_status': common['conflict_status'],
        **_decode_spec(kind, spec),
        'sources': [
            {
                'source_id': s['source_id'],
                'source_type': s['source_type'],
                'source_reference': s['source_reference'],
                'source_date': s['source_date'],
                'document_hash': s['document_hash'],
                'document_revision': s['document_revision'],
                'verification_status': s['verification_status'],
                'last_verified': s['last_verified'],
                'confidence': s['confidence'],
                'notes': s['notes'],
            } for s in sources
        ],
        'parameter_provenance': [
            {
                'parameter_name': p['parameter_name'],
                'source_id': p['source_id'],
                'page': p['page'],
                'raw_label': p['raw_label'],
                'raw_value': p['raw_value'],
                'normalized_value': p['normalized_value'],
                'unit': p['unit'],
                'extraction_method': p['extraction_method'],
                'verification_status': p['verification_status'],
                'confidence': p['confidence'],
            } for p in parameter_rows
        ],
    }
    record = _MODELS[kind].model_validate(payload)
    return record.model_dump(mode='json')
def search_equipment(
    db_path: str | Path, *, query: str | None = None,
    equipment_type: str | None = None, manufacturer: str | None = None,
    limit: int = 20,
) -> list[dict]:
    if limit < 1 or limit > 100:
        raise ValueError('limit must be between 1 and 100')
    initialize_catalog(db_path)
    clauses = [
        '''e.revision = (
            SELECT MAX(e2.revision) FROM equipment_record e2
            WHERE e2.catalog_id = e.catalog_id
        )'''
    ]
    params: list[object] = []
    if equipment_type:
        if equipment_type not in _MODELS:
            raise ValueError('Unsupported equipment_type')
        clauses.append('e.equipment_type = ?')
        params.append(equipment_type)
    if manufacturer:
        clauses.append('e.manufacturer_norm = ?')
        params.append(normalize_identity(manufacturer))
    if query:
        needle = '%' + _escape_like(normalize_identity(query)) + '%'
        clauses.append(
            "(e.manufacturer_norm LIKE ? ESCAPE '\\' OR "
            "e.model_norm LIKE ? ESCAPE '\\' OR lower(coalesce(e.series,'')) LIKE ? ESCAPE '\\')"
        )
        params.extend([needle, needle, needle])
    params.append(limit)
    where_sql = ' AND '.join(clauses)
    sql = (
        'SELECT e.catalog_id, e.revision, e.equipment_type, '
        'e.manufacturer, e.series, e.model, e.lifecycle_status, e.catalog_status, '
        'e.verification_status, e.last_verified, e.confidence, '
        'e.effective_date, e.superseded_revision, e.ingestion_timestamp, e.conflict_status '
        'FROM equipment_record e WHERE ' + where_sql +
        ' ORDER BY e.manufacturer_norm, e.model_norm, e.revision DESC LIMIT ?'
    )
    with _connection(db_path) as con:
        rows = con.execute(sql, params).fetchall()
    return [dict(row) for row in rows]


def resolve_exact(
    db_path: str | Path, *, equipment_type: str,
    manufacturer: str, model: str,
) -> dict | None:
    if equipment_type not in _MODELS:
        raise ValueError('Unsupported equipment_type')
    initialize_catalog(db_path)
    with _connection(db_path) as con:
        row = con.execute(
            'SELECT catalog_id, revision FROM equipment_record '
            'WHERE equipment_type=? AND manufacturer_norm=? AND model_norm=? '
            'ORDER BY revision DESC LIMIT 1',
            (equipment_type, normalize_identity(manufacturer), normalize_identity(model)),
        ).fetchone()
    if row is None:
        return None
    return get_equipment(db_path, row['catalog_id'], row['revision'])



def catalog_status(db_path: str | Path) -> dict:
    path = Path(db_path)
    if not path.exists():
        return {
            'state': 'EMPTY_NOT_INITIALIZED',
            'path': str(path),
            'schema_version': _SCHEMA_VERSION,
            'migration_version': _MIGRATION_VERSION,
            'record_count': 0,
            'counts_by_type': {},
            'open_conflict_count': 0,
        }
    initialize_catalog(path)
    return _catalog_status_existing(path)

def get_latest_verified_equipment(
    db_path: str | Path, catalog_id: str
) -> dict | None:
    """Prefer the newest VERIFIED revision; fall back to newest revision transparently."""
    initialize_catalog(db_path)
    with _connection(db_path) as con:
        row = con.execute(
            '''SELECT revision FROM equipment_record
               WHERE catalog_id=? AND verification_status='VERIFIED'
               ORDER BY revision DESC LIMIT 1''',
            (catalog_id,),
        ).fetchone()
    if row is not None:
        return get_equipment(db_path, catalog_id, row['revision'])
    return get_equipment(db_path, catalog_id)


def insert_revisions_bulk(
    db_path: str | Path, records: list[CatalogRecord], *, chunk_size: int = 1000
) -> dict:
    """Insert many immutable catalog records with one initialized database.

    Intended for trusted internal dataset importers. Every record still passes
    Pydantic validation before reaching this function.
    """
    if chunk_size < 1 or chunk_size > 10000:
        raise ValueError("chunk_size must be between 1 and 10000")
    initialize_catalog(db_path)
    inserted = 0
    skipped = 0
    now = datetime.now(timezone.utc).isoformat()
    with _connection(db_path) as con:
        existing = {
            (row["catalog_id"], row["revision"])
            for row in con.execute(
                "SELECT catalog_id, revision FROM equipment_record"
            ).fetchall()
        }
        existing_identity = {
            (
                row["equipment_type"],
                row["manufacturer_norm"],
                row["model_norm"],
                row["revision"],
            )
            for row in con.execute(
                """SELECT equipment_type, manufacturer_norm, model_norm, revision
                   FROM equipment_record"""
            ).fetchall()
        }
        seen_identity: set[tuple[str, str, str, int]] = set()
        for record in records:
            key = (record.catalog_id, record.revision)
            identity = (
                record.equipment_type,
                normalize_identity(record.manufacturer),
                normalize_identity(record.model),
                record.revision,
            )
            if (
                key in existing
                or identity in existing_identity
                or identity in seen_identity
            ):
                skipped += 1
                continue
            seen_identity.add(identity)
            payload = record.model_dump(mode="python")
            con.execute(
                """INSERT INTO equipment_record (
                    catalog_id, revision, equipment_type, manufacturer,
                    manufacturer_norm, series, model, model_norm,
                    lifecycle_status, catalog_status, verification_status,
                    last_verified, confidence, effective_date,
                    superseded_revision, ingestion_timestamp, conflict_status,
                    created_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    record.catalog_id, record.revision, record.equipment_type,
                    record.manufacturer, normalize_identity(record.manufacturer),
                    record.series, record.model, normalize_identity(record.model),
                    record.lifecycle_status, record.catalog_status,
                    record.verification_status, _iso(record.last_verified),
                    record.confidence, _iso(record.effective_date),
                    record.superseded_revision, _iso(record.ingestion_timestamp),
                    record.conflict_status, now,
                ),
            )
            fields = _SPEC_FIELDS[record.equipment_type]
            columns = ["catalog_id", "revision"] + [_DB_FIELD.get(f, f) for f in fields]
            values = [record.catalog_id, record.revision] + [
                _spec_value(f, payload.get(f)) for f in fields
            ]
            marks = ",".join("?" for _ in columns)
            con.execute(
                f"INSERT INTO {_TABLES[record.equipment_type]} "
                f"({','.join(columns)}) VALUES ({marks})",
                values,
            )
            for source in record.sources:
                con.execute(
                    """INSERT INTO equipment_source (
                        source_id, catalog_id, revision, source_type,
                        source_reference, source_date, document_hash,
                        document_revision, verification_status, last_verified,
                        confidence, notes
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        source.source_id, record.catalog_id, record.revision,
                        source.source_type, source.source_reference,
                        _iso(source.source_date), source.document_hash,
                        source.document_revision, source.verification_status,
                        _iso(source.last_verified), source.confidence, source.notes,
                    ),
                )
            for item in record.parameter_provenance:
                con.execute(
                    """INSERT INTO equipment_parameter_provenance (
                        catalog_id, revision, parameter_name, source_id, page,
                        raw_label, raw_value, normalized_value, unit,
                        extraction_method, verification_status, confidence
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        record.catalog_id, record.revision, item.parameter_name,
                        item.source_id, item.page, item.raw_label, item.raw_value,
                        item.normalized_value, item.unit, item.extraction_method,
                        item.verification_status, item.confidence,
                    ),
                )
            inserted += 1
            if inserted % chunk_size == 0:
                con.commit()
    return {
        "inserted_records": inserted,
        "skipped_existing": skipped,
        **catalog_status(db_path),
    }


def postgres_backend():
    """Return the real opt-in PostgreSQL gateway; does not switch SQLite APIs.

    Use only after selecting the PostgreSQL backend in an isolated test
    environment. Full domain API parity is tracked separately.
    """
    from .engineering_postgres_repository import EngineeringRepository

    return EngineeringRepository("equipment")
