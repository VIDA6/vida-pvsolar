"""Controlled equipment ingestion; intentionally not exposed as a public endpoint."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

from ..platform.datasheets import DatasetSource, ImportBatchSpec
from ..platform.equipment import CatalogRecord
from .equipment_catalog import (
    get_equipment, initialize_catalog, insert_revision,
    normalize_identity, resolve_exact,
)
from .sqlite_common import connect as _connect

_COMMON = {
    'catalog_id', 'revision', 'equipment_type', 'manufacturer', 'series', 'model',
    'lifecycle_status', 'catalog_status', 'verification_status', 'last_verified', 'confidence',
    'effective_date', 'superseded_revision', 'ingestion_timestamp',
    'conflict_status', 'sources', 'parameter_provenance',
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _json_value(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
def register_dataset_source(db_path: str | Path, source: DatasetSource) -> dict:
    initialize_catalog(db_path)
    with _connect(db_path) as con:
        con.execute(
            '''INSERT INTO dataset_source (
                   dataset_source_id, source_type, source_name, source_version,
                   source_date, source_reference, freshness_status, created_at
               ) VALUES (?,?,?,?,?,?,?,?)''',
            (
                source.dataset_source_id, source.source_type, source.source_name,
                source.source_version,
                source.source_date.isoformat() if source.source_date else None,
                source.source_reference, source.freshness_status, _now(),
            ),
        )
    return source.model_dump(mode='json')


def start_import_batch(db_path: str | Path, spec: ImportBatchSpec) -> dict:
    initialize_catalog(db_path)
    with _connect(db_path) as con:
        source = con.execute(
            'SELECT dataset_source_id FROM dataset_source WHERE dataset_source_id=?',
            (spec.dataset_source_id,),
        ).fetchone()
        if source is None:
            raise ValueError('Unknown dataset_source_id')
        con.execute(
            '''INSERT INTO import_batch (
                   import_batch_id, dataset_source_id, started_at, status, notes
               ) VALUES (?,?,?,'RUNNING',?)''',
            (spec.import_batch_id, spec.dataset_source_id, _now(), spec.notes),
        )
    return get_import_batch(db_path, spec.import_batch_id)


def get_import_batch(db_path: str | Path, import_batch_id: str) -> dict:
    initialize_catalog(db_path)
    with _connect(db_path) as con:
        row = con.execute(
            'SELECT * FROM import_batch WHERE import_batch_id=?',
            (import_batch_id,),
        ).fetchone()
    if row is None:
        raise ValueError('Unknown import_batch_id')
    return dict(row)
def add_manufacturer_alias(
    db_path: str | Path, alias: str, canonical_manufacturer: str,
    source_reference: str | None = None,
) -> None:
    initialize_catalog(db_path)
    with _connect(db_path) as con:
        con.execute(
            '''INSERT INTO manufacturer_alias (
                   alias_norm, canonical_manufacturer, source_reference, created_at
               ) VALUES (?,?,?,?)
               ON CONFLICT(alias_norm) DO UPDATE SET
                   canonical_manufacturer=excluded.canonical_manufacturer,
                   source_reference=excluded.source_reference''',
            (normalize_identity(alias), canonical_manufacturer, source_reference, _now()),
        )


def add_model_alias(
    db_path: str | Path, *, equipment_type: str, manufacturer: str,
    alias: str, canonical_model: str, source_reference: str | None = None,
) -> None:
    initialize_catalog(db_path)
    with _connect(db_path) as con:
        con.execute(
            '''INSERT INTO model_alias (
                   equipment_type, manufacturer_norm, alias_norm, canonical_model,
                   source_reference, created_at
               ) VALUES (?,?,?,?,?,?)
               ON CONFLICT(equipment_type, manufacturer_norm, alias_norm) DO UPDATE SET
                   canonical_model=excluded.canonical_model,
                   source_reference=excluded.source_reference''',
            (
                equipment_type, normalize_identity(manufacturer),
                normalize_identity(alias), canonical_model, source_reference, _now(),
            ),
        )


def _spec_changes(previous: dict | None, record: CatalogRecord) -> list[tuple[str, object, object]]:
    if previous is None:
        return []
    incoming = record.model_dump(mode='json')
    changes = []
    for key, value_b in incoming.items():
        if key in _COMMON:
            continue
        value_a = previous.get(key)
        if value_a is not None and value_b is not None and value_a != value_b:
            changes.append((key, value_a, value_b))
    return changes
def _record_job(
    con: sqlite3.Connection, *, import_batch_id: str, status: str,
    record: CatalogRecord, source_item_reference: str | None,
    warnings: list[str], error_message: str | None = None,
) -> str:
    job_id = f'job.{uuid.uuid4().hex}'
    con.execute(
        '''INSERT INTO import_job (
               import_job_id, import_batch_id, source_item_reference, status,
               equipment_type, manufacturer, model, catalog_id, revision,
               warnings_json, error_message, created_at
           ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)''',
        (
            job_id, import_batch_id, source_item_reference, status,
            record.equipment_type, record.manufacturer, record.model,
            record.catalog_id, record.revision,
            json.dumps(warnings, ensure_ascii=False), error_message, _now(),
        ),
    )
    return job_id


def _assert_running_batch(db_path: str | Path, import_batch_id: str) -> None:
    batch = get_import_batch(db_path, import_batch_id)
    if batch['status'] != 'RUNNING':
        raise ValueError('Import batch is not RUNNING')


def ingest_record(
    db_path: str | Path, *, import_batch_id: str, record: CatalogRecord,
    source_item_reference: str | None = None, warnings: list[str] | None = None,
) -> dict:
    initialize_catalog(db_path)
    _assert_running_batch(db_path, import_batch_id)
    warnings = list(warnings or [])
    previous = resolve_exact(
        db_path, equipment_type=record.equipment_type,
        manufacturer=record.manufacturer, model=record.model,
    )
    if previous is not None and record.revision <= previous['revision']:
        raise ValueError('Incoming revision must be newer than the current catalog revision')

    changes = _spec_changes(previous, record)
    update = {'ingestion_timestamp': datetime.now(timezone.utc)}
    if previous is not None and record.superseded_revision is None:
        update['superseded_revision'] = previous['revision']
    if changes:
        update['conflict_status'] = 'OPEN'
        update['verification_status'] = 'CONFLICTING'
    record = record.model_copy(update=update)
    try:
        inserted = insert_revision(db_path, record)
    except Exception as exc:
        with _connect(db_path) as con:
            _record_job(
                con, import_batch_id=import_batch_id, status='REJECTED',
                record=record, source_item_reference=source_item_reference,
                warnings=warnings, error_message=str(exc),
            )
            con.execute(
                'UPDATE import_batch SET rejected_records=rejected_records+1 WHERE import_batch_id=?',
                (import_batch_id,),
            )
        raise

    source_a = (
        previous['sources'][0]['source_id']
        if previous and previous.get('sources') else 'unknown.previous'
    )
    source_b = record.sources[0].source_id
    with _connect(db_path) as con:
        for parameter, value_a, value_b in changes:
            raw = f'{record.catalog_id}|{record.revision}|{parameter}'
            conflict_id = 'conflict.' + hashlib.sha256(raw.encode()).hexdigest()[:24]
            con.execute(
                '''INSERT INTO equipment_spec_conflict (
                       conflict_id, catalog_id, revision, parameter_name,
                       source_a, source_b, revision_a, revision_b,
                       value_a, value_b, selected_value, selection_reason,
                       confidence, status, created_at
                   ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,'OPEN',?)''',
                (
                    conflict_id, record.catalog_id, record.revision, parameter,
                    source_a, source_b, previous['revision'], record.revision,
                    _json_value(value_a), _json_value(value_b), None, None,
                    'UNKNOWN', _now(),
                ),
            )
        status = 'CONFLICTING' if changes else 'IMPORTED'
        job_id = _record_job(
            con, import_batch_id=import_batch_id, status=status, record=record,
            source_item_reference=source_item_reference, warnings=warnings,
        )
        con.execute(
            '''UPDATE import_batch
               SET record_count=record_count+1,
                   warning_count=warning_count+?,
                   conflict_count=conflict_count+?
               WHERE import_batch_id=?''',
            (len(warnings), len(changes), import_batch_id),
        )
    return {'record': inserted, 'job_id': job_id, 'conflicts': len(changes), 'warnings': warnings}
def finalize_import_batch(db_path: str | Path, import_batch_id: str) -> dict:
    initialize_catalog(db_path)
    with _connect(db_path) as con:
        batch = con.execute(
            'SELECT * FROM import_batch WHERE import_batch_id=?',
            (import_batch_id,),
        ).fetchone()
        if batch is None:
            raise ValueError('Unknown import_batch_id')
        if batch['status'] != 'RUNNING':
            raise ValueError('Import batch is already finalized')
        if batch['record_count'] == 0 and batch['rejected_records'] > 0:
            status = 'FAILED'
        elif batch['rejected_records'] > 0:
            status = 'PARTIAL'
        else:
            status = 'SUCCEEDED'
        con.execute(
            'UPDATE import_batch SET status=?, completed_at=? WHERE import_batch_id=?',
            (status, _now(), import_batch_id),
        )
    return get_import_batch(db_path, import_batch_id)


def list_open_conflicts(
    db_path: str | Path, catalog_id: str | None = None,
) -> list[dict]:
    initialize_catalog(db_path)
    sql = "SELECT * FROM equipment_spec_conflict WHERE status='OPEN'"
    params: tuple[object, ...] = ()
    if catalog_id is not None:
        sql += ' AND catalog_id=?'
        params = (catalog_id,)
    sql += ' ORDER BY catalog_id, revision, parameter_name'
    with _connect(db_path) as con:
        return [dict(row) for row in con.execute(sql, params).fetchall()]

def resolve_spec_conflict(
    db_path: str | Path, *, conflict_id: str, selected_value: str,
    selection_reason: str, confidence: str = 'MEDIUM',
) -> dict:
    if not selection_reason.strip():
        raise ValueError('selection_reason is required')
    if confidence not in {'HIGH', 'MEDIUM', 'LOW', 'UNKNOWN'}:
        raise ValueError('Unsupported confidence')
    initialize_catalog(db_path)
    with _connect(db_path) as con:
        row = con.execute(
            'SELECT * FROM equipment_spec_conflict WHERE conflict_id=?',
            (conflict_id,),
        ).fetchone()
        if row is None:
            raise ValueError('Unknown conflict_id')
        if row['status'] != 'OPEN':
            raise ValueError('Conflict is already resolved')
        con.execute(
            '''UPDATE equipment_spec_conflict
               SET selected_value=?, selection_reason=?, confidence=?, status='RESOLVED'
               WHERE conflict_id=?''',
            (selected_value, selection_reason, confidence, conflict_id),
        )
        remaining = con.execute(
            '''SELECT COUNT(*) FROM equipment_spec_conflict
               WHERE catalog_id=? AND revision=? AND status='OPEN' ''',
            (row['catalog_id'], row['revision']),
        ).fetchone()[0]
        if remaining == 0:
            current = con.execute(
                '''SELECT verification_status FROM equipment_record
                   WHERE catalog_id=? AND revision=?''',
                (row['catalog_id'], row['revision']),
            ).fetchone()
            previous_status = current['verification_status'] if current else None
            con.execute(
                '''UPDATE equipment_record
                   SET conflict_status='RESOLVED',
                       verification_status=CASE
                           WHEN verification_status='CONFLICTING' THEN 'UNVERIFIED'
                           ELSE verification_status
                       END
                   WHERE catalog_id=? AND revision=?''',
                (row['catalog_id'], row['revision']),
            )
            con.execute(
                '''INSERT INTO equipment_verification_history (
                       catalog_id, revision, previous_status, new_status,
                       changed_at, reason, source_reference
                   ) VALUES (?,?,?,?,?,?,?)''',
                (
                    row['catalog_id'], row['revision'], previous_status,
                    'UNVERIFIED' if previous_status == 'CONFLICTING' else previous_status,
                    _now(),
                    'All recorded spec conflicts resolved; independent verification still required.',
                    conflict_id,
                ),
            )
        updated = con.execute(
            'SELECT * FROM equipment_spec_conflict WHERE conflict_id=?',
            (conflict_id,),
        ).fetchone()
    return dict(updated)
