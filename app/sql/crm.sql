CREATE TABLE IF NOT EXISTS crm_schema_version (
    singleton INTEGER PRIMARY KEY CHECK(singleton = 1),
    schema_version TEXT NOT NULL,
    migration_version INTEGER NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS crm_record (
    record_type TEXT NOT NULL,
    record_id TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    status TEXT,
    source TEXT,
    subject_type TEXT,
    subject_id TEXT,
    correlation_id TEXT,
    customer_id TEXT,
    company_id TEXT,
    project_id TEXT,
    study_id TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY(record_type, record_id)
);

CREATE INDEX IF NOT EXISTS idx_crm_record_type_status
ON crm_record(record_type, status);

CREATE INDEX IF NOT EXISTS idx_crm_record_customer
ON crm_record(customer_id);

CREATE INDEX IF NOT EXISTS idx_crm_record_company
ON crm_record(company_id);

CREATE INDEX IF NOT EXISTS idx_crm_record_project
ON crm_record(project_id);

CREATE TABLE IF NOT EXISTS crm_external_link (
    source TEXT NOT NULL,
    source_request_id TEXT NOT NULL,
    integration_request_id TEXT NOT NULL,
    lead_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY(source, source_request_id),
    UNIQUE(integration_request_id)
);

CREATE TABLE IF NOT EXISTS crm_audit_event (
    event_id TEXT PRIMARY KEY,
    subject_type TEXT NOT NULL,
    subject_id TEXT NOT NULL,
    action TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    before_hash TEXT,
    after_hash TEXT NOT NULL,
    changed_fields_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_crm_audit_subject
ON crm_audit_event(subject_type, subject_id, occurred_at, event_id);
