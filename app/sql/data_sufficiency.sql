CREATE TABLE IF NOT EXISTS data_sufficiency_schema_version (
    singleton INTEGER PRIMARY KEY CHECK(singleton = 1),
    schema_version TEXT NOT NULL,
    migration_version INTEGER NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS data_sufficiency_assessment (
    assessment_id TEXT PRIMARY KEY,
    intake_id TEXT NOT NULL,
    intake_revision INTEGER NOT NULL,
    readiness TEXT NOT NULL,
    requirement_set_hash TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_data_sufficiency_intake
ON data_sufficiency_assessment(intake_id, intake_revision, created_at);

CREATE INDEX IF NOT EXISTS idx_data_sufficiency_readiness
ON data_sufficiency_assessment(readiness, created_at);
