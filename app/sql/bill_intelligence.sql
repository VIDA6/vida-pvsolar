PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS bill_schema_version (
    singleton_id INTEGER PRIMARY KEY CHECK (singleton_id = 1),
    schema_version TEXT NOT NULL,
    migration_version INTEGER NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bill_document (
    document_id TEXT PRIMARY KEY,
    sha256 TEXT NOT NULL UNIQUE,
    filename TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    page_count INTEGER,
    ingested_at TEXT NOT NULL,
    storage_reference TEXT,
    raw_extraction_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bill_record (
    bill_id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL UNIQUE,
    account_key TEXT,
    meter_id TEXT,
    bill_identifier TEXT,
    period_start TEXT,
    period_end TEXT,
    consumption_kwh REAL,
    total_amount REAL,
    currency TEXT NOT NULL,
    verification_status TEXT NOT NULL,
    confidence REAL NOT NULL,
    record_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (document_id) REFERENCES bill_document(document_id)
);

CREATE INDEX IF NOT EXISTS ix_bill_record_account_period
ON bill_record(account_key, period_start, period_end);

CREATE INDEX IF NOT EXISTS ix_bill_record_meter_period
ON bill_record(meter_id, period_start, period_end);

CREATE TABLE IF NOT EXISTS bill_field_provenance (
    bill_id TEXT NOT NULL,
    field_name TEXT NOT NULL,
    raw_label TEXT,
    raw_value TEXT NOT NULL,
    normalized_value TEXT,
    unit TEXT,
    page INTEGER NOT NULL,
    bounding_box_json TEXT,
    extraction_method TEXT NOT NULL,
    source_text TEXT,
    confidence REAL NOT NULL,
    verification_status TEXT NOT NULL,
    needs_review INTEGER NOT NULL,
    PRIMARY KEY (bill_id, field_name),
    FOREIGN KEY (bill_id) REFERENCES bill_record(bill_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS bill_validation_issue (
    bill_id TEXT NOT NULL,
    issue_index INTEGER NOT NULL,
    code TEXT NOT NULL,
    severity TEXT NOT NULL,
    field_name TEXT,
    message TEXT NOT NULL,
    expected TEXT,
    actual TEXT,
    PRIMARY KEY (bill_id, issue_index),
    FOREIGN KEY (bill_id) REFERENCES bill_record(bill_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS bill_correction (
    correction_id TEXT PRIMARY KEY,
    bill_id TEXT NOT NULL,
    field_name TEXT NOT NULL,
    original_value TEXT,
    corrected_value TEXT NOT NULL,
    corrected_by TEXT NOT NULL,
    correction_timestamp TEXT NOT NULL,
    extraction_method TEXT NOT NULL,
    FOREIGN KEY (bill_id) REFERENCES bill_record(bill_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS consumption_history (
    bill_id TEXT PRIMARY KEY,
    account_key TEXT,
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    billing_days INTEGER NOT NULL,
    kwh REAL NOT NULL,
    peak_kwh REAL,
    mid_peak_kwh REAL,
    off_peak_kwh REAL,
    demand_kw REAL,
    cost REAL,
    currency TEXT NOT NULL,
    kwh_per_day REAL NOT NULL,
    effective_blended_cost_per_kwh REAL,
    confidence REAL NOT NULL,
    FOREIGN KEY (bill_id) REFERENCES bill_record(bill_id) ON DELETE CASCADE
);
