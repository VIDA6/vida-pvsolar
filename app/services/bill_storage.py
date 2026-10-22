"""Local immutable bill storage; analysis APIs remain parse-only unless explicitly persisted."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from ..platform.bills import (
    BillAnalysisResult, BillCorrection, BillRecord, BillValidationIssue,
)
from .bill_common import account_key as _account_key, billing_period as _period
from .sqlite_common import connect as _connect

_SCHEMA = Path(__file__).resolve().parents[1] / 'sql' / 'bill_intelligence.sql'
_SCHEMA_VERSION = '1.0'
_MIGRATION_VERSION = 1


def initialize_store(db_path: str | Path) -> dict:
    path = Path(db_path)
    schema = _SCHEMA.read_text(encoding='utf-8')
    now = datetime.now(timezone.utc).isoformat()
    with _connect(path) as con:
        con.executescript(schema)
        con.execute(
            '''INSERT INTO bill_schema_version (
                   singleton_id, schema_version, migration_version, updated_at
               ) VALUES (1, ?, ?, ?)
               ON CONFLICT(singleton_id) DO UPDATE SET
                   schema_version=excluded.schema_version,
                   migration_version=excluded.migration_version,
                   updated_at=excluded.updated_at''',
            (_SCHEMA_VERSION, _MIGRATION_VERSION, now),
        )
    return store_status(path)


def store_status(db_path: str | Path) -> dict:
    path = Path(db_path)
    if not path.exists():
        return {
            'state': 'EMPTY_NOT_INITIALIZED',
            'schema_version': _SCHEMA_VERSION,
            'migration_version': _MIGRATION_VERSION,
            'bill_count': 0,
            'document_count': 0,
        }
    with _connect(path) as con:
        bills = con.execute('SELECT COUNT(*) FROM bill_record').fetchone()[0]
        docs = con.execute('SELECT COUNT(*) FROM bill_document').fetchone()[0]
        ver = con.execute(
            'SELECT schema_version, migration_version FROM bill_schema_version WHERE singleton_id=1'
        ).fetchone()
    return {
        'state': 'READY',
        'schema_version': ver['schema_version'] if ver else _SCHEMA_VERSION,
        'migration_version': ver['migration_version'] if ver else _MIGRATION_VERSION,
        'bill_count': bills,
        'document_count': docs,
    }


def detect_duplicate(
    db_path: str | Path, analysis: BillAnalysisResult
) -> tuple[bool, str | None]:
    path = Path(db_path)
    if not path.exists():
        return False, None
    bill = analysis.bill
    start, end = _period(bill)
    with _connect(path) as con:
        exact = con.execute(
            'SELECT bill_id FROM bill_document d JOIN bill_record b USING(document_id) WHERE d.sha256=?',
            (analysis.document.sha256,),
        ).fetchone()
        if exact:
            return True, f"HASH:{exact['bill_id']}"
        rows = con.execute(
            '''SELECT bill_id, account_key, meter_id, bill_identifier,
                      period_start, period_end, consumption_kwh
               FROM bill_record''',
        ).fetchall()
    for row in rows:
        if bill.bill_identifier and row['bill_identifier'] == bill.bill_identifier:
            return True, f"BILL_IDENTIFIER:{row['bill_id']}"
        same_account = (
            _account_key(bill) is not None
            and row['account_key'] == _account_key(bill)
        )
        same_meter = bill.meter_id is not None and row['meter_id'] == bill.meter_id
        same_period = (
            start is not None and end is not None
            and row['period_start'] == start.isoformat()
            and row['period_end'] == end.isoformat()
        )
        same_energy = (
            bill.consumption_kwh is not None
            and row['consumption_kwh'] is not None
            and abs(row['consumption_kwh'] - bill.consumption_kwh) <= 1e-6
        )
        if (same_account or same_meter) and same_period and same_energy:
            return True, f"SEMANTIC:{row['bill_id']}"
    return False, None


def detect_overlap(
    db_path: str | Path, bill: BillRecord
) -> list[str]:
    path = Path(db_path)
    start, end = _period(bill)
    key = _account_key(bill)
    if not path.exists() or key is None or start is None or end is None:
        return []
    with _connect(path) as con:
        rows = con.execute(
            '''SELECT bill_id, period_start, period_end
               FROM bill_record
               WHERE account_key=? AND period_start IS NOT NULL AND period_end IS NOT NULL''',
            (key,),
        ).fetchall()
    overlaps = []
    for row in rows:
        other_start = datetime.fromisoformat(row['period_start']).date()
        other_end = datetime.fromisoformat(row['period_end']).date()
        if start < other_end and end > other_start:
            overlaps.append(row['bill_id'])
    return overlaps
def _analysis_with_overlap(
    analysis: BillAnalysisResult, overlaps: list[str]
) -> BillAnalysisResult:
    if not overlaps:
        return analysis
    issues = list(analysis.validation.issues)
    issues.append(BillValidationIssue(
        code='OVERLAPPING_BILL_PERIOD',
        severity='WARNING',
        message='Billing period overlaps persisted bill(s); history must not silently double-count it.',
        actual=','.join(overlaps),
    ))
    flags = list(dict.fromkeys([
        *analysis.validation.review_flags, 'OVERLAPPING_BILL_PERIOD'
    ]))
    validation = analysis.validation.model_copy(update={
        'status': (
            analysis.validation.status
            if analysis.validation.status == 'REJECTED'
            else 'REVIEW_REQUIRED'
        ),
        'confidence': analysis.validation.confidence * .85,
        'issues': issues,
        'review_flags': flags,
    })
    bill = analysis.bill.model_copy(update={
        'verification_status': validation.status,
        'confidence': validation.confidence,
        'review_flags': list(dict.fromkeys([
            *analysis.bill.review_flags, 'OVERLAPPING_BILL_PERIOD'
        ])),
    })
    return analysis.model_copy(update={
        'bill': bill, 'validation': validation,
    })


def persist_analysis(
    db_path: str | Path, analysis: BillAnalysisResult
) -> BillAnalysisResult:
    duplicate, reason = detect_duplicate(db_path, analysis)
    if duplicate:
        raise ValueError(f'DUPLICATE_BILL:{reason}')
    initialize_store(db_path)
    analysis = _analysis_with_overlap(
        analysis, detect_overlap(db_path, analysis.bill)
    )
    bill = analysis.bill
    start, end = _period(bill)
    account_key = _account_key(bill)
    now = datetime.now(timezone.utc).isoformat()
    with _connect(db_path) as con:
        con.execute(
            '''INSERT INTO bill_document (
                   document_id, sha256, filename, mime_type, size_bytes,
                   page_count, ingested_at, storage_reference, raw_extraction_json
               ) VALUES (?,?,?,?,?,?,?,?,?)''',
            (
                analysis.document.document_id, analysis.document.sha256,
                analysis.document.filename, analysis.document.mime_type,
                analysis.document.size_bytes, analysis.document.page_count,
                analysis.document.ingested_at.isoformat(),
                analysis.document.storage_reference,
                analysis.document_extraction.model_dump_json(),
            ),
        )
        con.execute(
            '''INSERT INTO bill_record (
                   bill_id, document_id, account_key, meter_id, bill_identifier,
                   period_start, period_end, consumption_kwh, total_amount,
                   currency, verification_status, confidence, record_json, created_at
               ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (
                bill.bill_id, bill.document_id, account_key, bill.meter_id,
                bill.bill_identifier,
                start.isoformat() if start else None,
                end.isoformat() if end else None,
                bill.consumption_kwh, bill.total_amount, bill.currency,
                analysis.validation.status, analysis.validation.confidence,
                bill.model_dump_json(), now,
            ),
        )
        for field in bill.field_provenance:
            con.execute(
                '''INSERT INTO bill_field_provenance (
                       bill_id, field_name, raw_label, raw_value,
                       normalized_value, unit, page, bounding_box_json,
                       extraction_method, source_text, confidence,
                       verification_status, needs_review
                   ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                (
                    bill.bill_id, field.field_name, field.raw_label,
                    field.raw_value, field.normalized_value, field.unit,
                    field.page,
                    field.bounding_box.model_dump_json()
                    if field.bounding_box else None,
                    field.extraction_method, field.source_text,
                    field.confidence, field.verification_status,
                    int(field.needs_review),
                ),
            )
        for index, issue in enumerate(analysis.validation.issues):
            con.execute(
                '''INSERT INTO bill_validation_issue (
                       bill_id, issue_index, code, severity, field_name,
                       message, expected, actual
                   ) VALUES (?,?,?,?,?,?,?,?)''',
                (
                    bill.bill_id, index, issue.code, issue.severity,
                    issue.field_name, issue.message, issue.expected, issue.actual,
                ),
            )
        if (
            start is not None and end is not None
            and bill.billing_days is not None and bill.billing_days > 0
            and bill.consumption_kwh is not None
            and analysis.validation.status != 'REJECTED'
        ):
            blended = (
                bill.total_amount / bill.consumption_kwh
                if bill.total_amount is not None and bill.consumption_kwh > 0
                else None
            )
            con.execute(
                '''INSERT INTO consumption_history (
                       bill_id, account_key, period_start, period_end,
                       billing_days, kwh, peak_kwh, mid_peak_kwh,
                       off_peak_kwh, demand_kw, cost, currency, kwh_per_day,
                       effective_blended_cost_per_kwh, confidence
                   ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                (
                    bill.bill_id, account_key, start.isoformat(), end.isoformat(),
                    bill.billing_days, bill.consumption_kwh, bill.peak_kwh,
                    bill.mid_peak_kwh, bill.off_peak_kwh,
                    bill.maximum_demand_kw, bill.total_amount, bill.currency,
                    bill.consumption_kwh / bill.billing_days,
                    blended, analysis.validation.confidence,
                ),
            )
    return analysis.model_copy(update={'persisted': True})
def get_bill(db_path: str | Path, bill_id: str) -> BillRecord | None:
    path = Path(db_path)
    if not path.exists():
        return None
    with _connect(path) as con:
        row = con.execute(
            'SELECT record_json FROM bill_record WHERE bill_id=?', (bill_id,)
        ).fetchone()
    return BillRecord.model_validate_json(row['record_json']) if row else None


def get_fields(db_path: str | Path, bill_id: str) -> list[dict]:
    path = Path(db_path)
    if not path.exists():
        return []
    with _connect(path) as con:
        rows = con.execute(
            '''SELECT field_name, raw_label, raw_value, normalized_value,
                      unit, page, bounding_box_json, extraction_method,
                      source_text, confidence, verification_status, needs_review
               FROM bill_field_provenance
               WHERE bill_id=? ORDER BY field_name''',
            (bill_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def add_correction(
    db_path: str | Path, correction: BillCorrection
) -> dict:
    if get_bill(db_path, correction.bill_id) is None:
        raise ValueError('Bill record not found')
    material = (
        f'{correction.bill_id}|{correction.field_name}|'
        f'{correction.correction_timestamp.isoformat()}|{correction.corrected_value}'
    )
    correction_id = 'corr.' + hashlib.sha256(
        material.encode('utf-8')
    ).hexdigest()[:24]
    with _connect(db_path) as con:
        con.execute(
            '''INSERT INTO bill_correction (
                   correction_id, bill_id, field_name, original_value,
                   corrected_value, corrected_by, correction_timestamp,
                   extraction_method
               ) VALUES (?,?,?,?,?,?,?,?)''',
            (
                correction_id, correction.bill_id, correction.field_name,
                correction.original_value, correction.corrected_value,
                correction.corrected_by,
                correction.correction_timestamp.isoformat(),
                correction.extraction_method,
            ),
        )
    return {
        'correction_id': correction_id,
        **correction.model_dump(mode='json'),
    }


def list_history_rows(
    db_path: str | Path, *, account_key: str | None = None
) -> list[dict]:
    path = Path(db_path)
    if not path.exists():
        return []
    sql = 'SELECT * FROM consumption_history'
    params: list[object] = []
    if account_key:
        sql += ' WHERE account_key=?'
        params.append(account_key)
    sql += ' ORDER BY period_start, bill_id'
    with _connect(path) as con:
        return [dict(r) for r in con.execute(sql, params).fetchall()]


def list_bills(
    db_path: str | Path, *, account_key: str | None = None
) -> list[BillRecord]:
    path = Path(db_path)
    if not path.exists():
        return []
    sql = 'SELECT record_json, account_key FROM bill_record'
    params: list[object] = []
    if account_key:
        sql += ' WHERE account_key=?'
        params.append(account_key)
    sql += ' ORDER BY period_start, bill_id'
    with _connect(path) as con:
        rows = con.execute(sql, params).fetchall()
    return [
        BillRecord.model_validate_json(row['record_json'])
        for row in rows
    ]


def postgres_backend():
    """Return the real opt-in PostgreSQL gateway; does not switch SQLite APIs.

    Use only after selecting the PostgreSQL backend in an isolated test
    environment. Full domain API parity is tracked separately.
    """
    from .engineering_postgres_repository import EngineeringRepository

    return EngineeringRepository("bills")
