"""Separate local Universal Load Catalog. Public API is read-only."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from ..platform.loads import (
    LoadCatalogRecord, SECTOR_CATEGORY_FOUNDATION, SUPPORTED_SECTORS,
)
from .equipment_catalog import normalize_identity
from .sqlite_common import (
    apply_column_migrations,
    connect as _connect,
    escape_like as _escape_like,
    iso_value as _iso,
)

_SCHEMA = Path(__file__).resolve().parents[1] / 'sql' / 'load_catalog.sql'
_SCHEMA_VERSION = '1.1'
_MIGRATION_VERSION = 2
_COLUMN_MIGRATIONS = {
    'load_catalog': {
        'catalog_status': "TEXT NOT NULL DEFAULT 'UNKNOWN'",
    },
}

_JSON_FIELDS = {
    'cycling': 'cycling_json',
    'seasonality': 'seasonality_json',
    'ev_charging': 'ev_charging_json',
    'stochastic_foundation': 'stochastic_foundation_json',
}
_BOOL_FIELDS = {'motor_load', 'interruptible_load', 'day_operation', 'night_operation'}


def initialize_catalog(db_path: str | Path) -> dict:
    path = Path(db_path)
    schema = _SCHEMA.read_text(encoding='utf-8')
    now = datetime.now(timezone.utc).isoformat()
    with _connect(path) as con:
        con.executescript(schema)
        apply_column_migrations(con, _COLUMN_MIGRATIONS)
        con.execute(
            '''INSERT INTO load_catalog_schema_version (
                   singleton_id, schema_version, migration_version, updated_at
               ) VALUES (1, ?, ?, ?)
               ON CONFLICT(singleton_id) DO UPDATE SET
                   schema_version=excluded.schema_version,
                   migration_version=excluded.migration_version,
                   updated_at=excluded.updated_at''',
            (_SCHEMA_VERSION, _MIGRATION_VERSION, now),
        )
    return _status_existing(path)


def _status_existing(path: Path) -> dict:
    with _connect(path) as con:
        count = con.execute('SELECT COUNT(*) FROM load_catalog').fetchone()[0]
        rows = con.execute(
            'SELECT sector, COUNT(*) AS n FROM load_catalog GROUP BY sector ORDER BY sector'
        ).fetchall()
        version = con.execute(
            'SELECT schema_version, migration_version FROM load_catalog_schema_version WHERE singleton_id=1'
        ).fetchone()
    return {
        'state': 'READY',
        'path': str(path),
        'schema_version': version['schema_version'] if version else _SCHEMA_VERSION,
        'migration_version': version['migration_version'] if version else _MIGRATION_VERSION,
        'record_count': count,
        'counts_by_sector': {r['sector']: r['n'] for r in rows},
        'supported_sector_count': len(SUPPORTED_SECTORS),
    }
def catalog_status(db_path: str | Path) -> dict:
    path = Path(db_path)
    if not path.exists():
        return {
            'state': 'EMPTY_NOT_INITIALIZED',
            'path': str(path),
            'schema_version': _SCHEMA_VERSION,
            'migration_version': _MIGRATION_VERSION,
            'record_count': 0,
            'counts_by_sector': {},
            'supported_sector_count': len(SUPPORTED_SECTORS),
        }
    return _status_existing(path)


def categories() -> dict:
    return {
        'sectors': list(SUPPORTED_SECTORS),
        'category_foundation': {
            sector: list(SECTOR_CATEGORY_FOUNDATION.get(
                sector,
                ('General Electrical Load', 'Lighting', 'HVAC', 'Motor', 'Controls')
            ))
            for sector in SUPPORTED_SECTORS
        },
        'note': (
            'Taxonomy is broader than the seeded catalog. Category names do not imply '
            'authoritative power values; catalog records require explicit provenance.'
        ),
    }


def _json(value):
    if value is None:
        return None
    if hasattr(value, 'model_dump'):
        value = value.model_dump(mode='json')
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


def insert_revision(db_path: str | Path, record: LoadCatalogRecord) -> dict:
    """Controlled internal insertion for verified/import pipelines and tests."""
    initialize_catalog(db_path)
    now = datetime.now(timezone.utc).isoformat()
    data = record.model_dump(mode='python')
    columns = [
        'load_id', 'revision', 'sector', 'category', 'category_norm',
        'subcategory', 'subcategory_norm', 'load_type',
        'device_name', 'device_name_norm', 'generic_name', 'generic_name_norm',
        'manufacturer', 'manufacturer_norm', 'model', 'model_norm',
        'rated_power_w', 'typical_power_w', 'min_power_w', 'max_power_w',
        'standby_power_w', 'voltage_v', 'phase', 'frequency_hz',
        'power_factor', 'efficiency', 'motor_load', 'criticality',
        'interruptible_load', 'cycling_json', 'operating_hours_per_day',
        'day_operation', 'night_operation', 'weekday_profile', 'weekend_profile',
        'seasonality_json', 'starting_power_w', 'starting_current_a',
        'starting_current_multiplier', 'starting_kva', 'ev_charging_json',
        'stochastic_foundation_json', 'catalog_status', 'verification_status', 'confidence',
        'last_verified', 'created_at',
    ]
    values = [
        record.load_id, record.revision, record.sector,
        record.category, normalize_identity(record.category),
        record.subcategory, normalize_identity(record.subcategory),
        record.load_type, record.device_name, normalize_identity(record.device_name),
        record.generic_name, normalize_identity(record.generic_name),
        record.manufacturer,
        normalize_identity(record.manufacturer) if record.manufacturer else None,
        record.model, normalize_identity(record.model) if record.model else None,
        record.rated_power_w, record.typical_power_w, record.min_power_w,
        record.max_power_w, record.standby_power_w, record.voltage_v,
        record.phase, record.frequency_hz, record.power_factor, record.efficiency,
        int(record.motor_load), record.criticality, int(record.interruptible_load),
        _json(record.cycling), record.operating_hours_per_day,
        None if record.day_operation is None else int(record.day_operation),
        None if record.night_operation is None else int(record.night_operation),
        record.weekday_profile, record.weekend_profile, _json(record.seasonality),
        record.starting_power_w, record.starting_current_a,
        record.starting_current_multiplier, record.starting_kva,
        _json(record.ev_charging), _json(record.stochastic_foundation),
        record.catalog_status, record.verification_status, record.confidence,
        _iso(record.last_verified), now,
    ]
    marks = ','.join('?' for _ in columns)
    try:
        with _connect(db_path) as con:
            con.execute(
                f"INSERT INTO load_catalog ({','.join(columns)}) VALUES ({marks})",
                values,
            )
            for source in record.sources:
                con.execute(
                    '''INSERT INTO load_source (
                           source_id, load_id, revision, source_type,
                           source_reference, dataset, document, page, url,
                           source_revision, source_date, confidence,
                           verification_status, last_verified, notes
                       ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                    (
                        source.source_id, record.load_id, record.revision,
                        source.source_type, source.source_reference,
                        source.dataset, source.document, source.page, source.url,
                        source.revision, _iso(source.source_date), source.confidence,
                        source.verification_status, _iso(source.last_verified),
                        source.notes,
                    ),
                )
            for item in record.parameter_provenance:
                con.execute(
                    '''INSERT INTO load_parameter_provenance (
                           load_id, revision, parameter_name, source_id,
                           raw_value, normalized_value, unit, page,
                           confidence, verification_status
                       ) VALUES (?,?,?,?,?,?,?,?,?,?)''',
                    (
                        record.load_id, record.revision, item.parameter_name,
                        item.source_id, item.raw_value, item.normalized_value,
                        item.unit, item.page, item.confidence,
                        item.verification_status,
                    ),
                )
    except sqlite3.IntegrityError as exc:
        if 'UNIQUE constraint failed' in str(exc):
            raise ValueError('Load catalog revision already exists and is immutable') from None
        raise
    return get_load(db_path, record.load_id, record.revision)
def _decode_common(row: sqlite3.Row) -> dict:
    out = dict(row)
    for field, column in _JSON_FIELDS.items():
        raw = out.pop(column)
        out[field] = json.loads(raw) if raw else None
    for field in _BOOL_FIELDS:
        if out.get(field) is not None:
            out[field] = bool(out[field])
    out.pop('category_norm', None)
    out.pop('subcategory_norm', None)
    out.pop('device_name_norm', None)
    out.pop('generic_name_norm', None)
    out.pop('manufacturer_norm', None)
    out.pop('model_norm', None)
    out.pop('created_at', None)
    return out


def get_load(
    db_path: str | Path, load_id: str, revision: int | None = None
) -> dict | None:
    path = Path(db_path)
    if not path.exists():
        return None
    with _connect(path) as con:
        if revision is None:
            row = con.execute(
                'SELECT * FROM load_catalog WHERE load_id=? ORDER BY revision DESC LIMIT 1',
                (load_id,),
            ).fetchone()
        else:
            row = con.execute(
                'SELECT * FROM load_catalog WHERE load_id=? AND revision=?',
                (load_id, revision),
            ).fetchone()
        if row is None:
            return None
        sources = [
            dict(x) for x in con.execute(
                '''SELECT source_id, source_type, source_reference, dataset,
                          document, page, url, source_revision AS revision,
                          source_date, confidence, verification_status,
                          last_verified, notes
                   FROM load_source WHERE load_id=? AND revision=?
                   ORDER BY source_id''',
                (row['load_id'], row['revision']),
            ).fetchall()
        ]
        provenance = [
            dict(x) for x in con.execute(
                '''SELECT parameter_name, source_id, raw_value,
                          normalized_value, unit, page, confidence,
                          verification_status
                   FROM load_parameter_provenance
                   WHERE load_id=? AND revision=?
                   ORDER BY parameter_name, source_id''',
                (row['load_id'], row['revision']),
            ).fetchall()
        ]
    payload = _decode_common(row)
    payload['sources'] = sources
    payload['parameter_provenance'] = provenance
    return LoadCatalogRecord.model_validate(payload).model_dump(mode='json')
def search_loads(
    db_path: str | Path, *, query: str | None = None,
    sector: str | None = None, load_type: str | None = None,
    manufacturer: str | None = None, limit: int = 20,
) -> list[dict]:
    if limit < 1 or limit > 100:
        raise ValueError('limit must be between 1 and 100')
    path = Path(db_path)
    if not path.exists():
        return []
    clauses = [
        '''l.revision = (
             SELECT MAX(l2.revision) FROM load_catalog l2
             WHERE l2.load_id=l.load_id
           )'''
    ]
    params: list[object] = []
    if sector:
        if sector not in SUPPORTED_SECTORS:
            raise ValueError('Unsupported sector')
        clauses.append('l.sector=?')
        params.append(sector)
    if load_type:
        clauses.append('l.load_type=?')
        params.append(load_type)
    if manufacturer:
        clauses.append('l.manufacturer_norm=?')
        params.append(normalize_identity(manufacturer))
    if query:
        needle = '%' + _escape_like(normalize_identity(query)) + '%'
        clauses.append(
            "(l.device_name_norm LIKE ? ESCAPE '\\' OR "
            "l.generic_name_norm LIKE ? ESCAPE '\\' OR "
            "l.category_norm LIKE ? ESCAPE '\\' OR "
            "l.subcategory_norm LIKE ? ESCAPE '\\' OR "
            "coalesce(l.manufacturer_norm,'') LIKE ? ESCAPE '\\' OR "
            "coalesce(l.model_norm,'') LIKE ? ESCAPE '\\')"
        )
        params.extend([needle] * 6)
    params.append(limit)
    sql = (
        '''SELECT load_id, revision, sector, category, subcategory, load_type,
                  device_name, generic_name, manufacturer, model,
                  typical_power_w, rated_power_w, motor_load, criticality,
                  catalog_status, verification_status, confidence
           FROM load_catalog l WHERE ''' + ' AND '.join(clauses) +
        ' ORDER BY sector, category_norm, device_name_norm LIMIT ?'
    )
    with _connect(path) as con:
        return [dict(row) for row in con.execute(sql, params).fetchall()]


def resolve_exact(
    db_path: str | Path, *, sector: str, device_name: str,
    manufacturer: str | None = None, model: str | None = None,
) -> dict | None:
    path = Path(db_path)
    if not path.exists():
        return None
    clauses = ['sector=?', 'device_name_norm=?']
    params: list[object] = [sector, normalize_identity(device_name)]
    if manufacturer is not None:
        clauses.append('manufacturer_norm=?')
        params.append(normalize_identity(manufacturer))
    else:
        clauses.append('manufacturer IS NULL')
    if model is not None:
        clauses.append('model_norm=?')
        params.append(normalize_identity(model))
    else:
        clauses.append('model IS NULL')
    sql = (
        'SELECT load_id, revision FROM load_catalog WHERE ' +
        ' AND '.join(clauses) + ' ORDER BY revision DESC LIMIT 1'
    )
    with _connect(path) as con:
        row = con.execute(sql, params).fetchone()
    if row is None:
        return None
    return get_load(db_path, row['load_id'], row['revision'])


def postgres_backend():
    """Return the real opt-in PostgreSQL gateway; does not switch SQLite APIs.

    Use only after selecting the PostgreSQL backend in an isolated test
    environment. Full domain API parity is tracked separately.
    """
    from .engineering_postgres_repository import EngineeringRepository

    return EngineeringRepository("loads")
