CREATE TABLE IF NOT EXISTS commercial_lifecycle_schema_version (
    singleton INTEGER PRIMARY KEY CHECK(singleton = 1),
    schema_version TEXT NOT NULL,
    migration_version INTEGER NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS commercial_lifecycle_revision (
    record_type TEXT NOT NULL,
    record_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    project_id TEXT NOT NULL,
    status TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY(record_type, record_id, revision)
);

CREATE INDEX IF NOT EXISTS idx_commercial_lifecycle_project
ON commercial_lifecycle_revision(project_id, record_type, revision);

CREATE INDEX IF NOT EXISTS idx_commercial_lifecycle_status
ON commercial_lifecycle_revision(record_type, status, updated_at);
