CREATE TABLE IF NOT EXISTS support_schema_version (
    singleton INTEGER PRIMARY KEY CHECK(singleton = 1),
    schema_version TEXT NOT NULL,
    migration_version INTEGER NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS support_ticket (
    ticket_id TEXT PRIMARY KEY,
    payload_json TEXT NOT NULL,
    subject_type TEXT NOT NULL,
    subject_id TEXT NOT NULL,
    status TEXT NOT NULL,
    priority TEXT NOT NULL,
    channel TEXT NOT NULL,
    assigned_to TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_support_ticket_subject
ON support_ticket(subject_type, subject_id);

CREATE INDEX IF NOT EXISTS idx_support_ticket_status
ON support_ticket(status, priority);

CREATE TABLE IF NOT EXISTS support_message (
    message_id TEXT PRIMARY KEY,
    ticket_id TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(ticket_id) REFERENCES support_ticket(ticket_id)
);

CREATE INDEX IF NOT EXISTS idx_support_message_ticket
ON support_message(ticket_id, created_at, message_id);

CREATE TABLE IF NOT EXISTS support_inbox (
    inbox_id TEXT PRIMARY KEY,
    payload_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS support_template (
    template_id TEXT PRIMARY KEY,
    payload_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS support_audit_event (
    event_id TEXT PRIMARY KEY,
    ticket_id TEXT NOT NULL,
    action TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    before_hash TEXT,
    after_hash TEXT NOT NULL,
    changed_fields_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_support_audit_ticket
ON support_audit_event(ticket_id, occurred_at, event_id);
