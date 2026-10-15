CREATE TABLE IF NOT EXISTS technical_intake_schema_version (
    singleton INTEGER PRIMARY KEY CHECK(singleton = 1),
    schema_version TEXT NOT NULL,
    migration_version INTEGER NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS technical_intake_revision (
    intake_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    project_id TEXT NOT NULL,
    source_request_id TEXT NOT NULL,
    readiness TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY(intake_id, revision)
);

CREATE INDEX IF NOT EXISTS idx_technical_intake_project
ON technical_intake_revision(project_id, revision);

CREATE INDEX IF NOT EXISTS idx_technical_intake_readiness
ON technical_intake_revision(readiness, project_id);
