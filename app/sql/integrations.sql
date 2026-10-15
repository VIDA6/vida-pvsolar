PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS integration_schema_version (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    schema_version TEXT NOT NULL,
    migration_version INTEGER NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS integration_request (
    request_id TEXT PRIMARY KEY,
    source TEXT NOT NULL CHECK (source IN ('SOLARSANJ','PARS_ENERGY')),
    source_request_id TEXT NOT NULL,
    correlation_id TEXT,
    status TEXT NOT NULL CHECK (
        status IN ('RECEIVED','VALIDATED','CONVERTED','INVALID')
    ),
    engineering_readiness TEXT NOT NULL CHECK (
        engineering_readiness IN (
            'READY_FOR_ENGINEERING','NEEDS_INFORMATION','INVALID'
        )
    ),
    blockers_json TEXT NOT NULL DEFAULT '[]',
    received_at TEXT NOT NULL,
    raw_payload_hash TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    canonical_payload_json TEXT NOT NULL,
    project_id TEXT,
    converted_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(source, source_request_id)
);

CREATE INDEX IF NOT EXISTS ix_integration_request_inbox
ON integration_request(source, status, received_at DESC);

CREATE INDEX IF NOT EXISTS ix_integration_request_correlation
ON integration_request(correlation_id);

CREATE TABLE IF NOT EXISTS integration_project_draft (
    project_id TEXT PRIMARY KEY,
    request_id TEXT NOT NULL UNIQUE,
    source TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision >= 1),
    draft_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (request_id) REFERENCES integration_request(request_id)
);
