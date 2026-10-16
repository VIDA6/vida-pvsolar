CREATE TABLE IF NOT EXISTS study_orchestrator_schema_version (
    singleton INTEGER PRIMARY KEY CHECK(singleton = 1),
    schema_version TEXT NOT NULL,
    migration_version INTEGER NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS study_orchestration_revision (
    orchestration_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    project_id TEXT NOT NULL,
    intake_id TEXT NOT NULL,
    assessment_id TEXT NOT NULL,
    state TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY(orchestration_id, revision)
);

CREATE INDEX IF NOT EXISTS idx_study_orchestration_project
ON study_orchestration_revision(project_id, revision);

CREATE INDEX IF NOT EXISTS idx_study_orchestration_state
ON study_orchestration_revision(state, updated_at);


-- D1 additive, immutable issued/approved manifest snapshots.
CREATE TABLE IF NOT EXISTS study_manifest_snapshot (
    tenant_id TEXT NOT NULL CHECK(length(trim(tenant_id)) > 0),
    project_id TEXT NOT NULL CHECK(length(trim(project_id)) > 0),
    study_id TEXT NOT NULL CHECK(length(trim(study_id)) > 0),
    revision INTEGER NOT NULL CHECK(revision >= 1),
    payload_json TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    snapshot_at TEXT NOT NULL,
    schema_version TEXT NOT NULL,
    PRIMARY KEY(project_id, study_id, revision)
);
CREATE INDEX IF NOT EXISTS idx_study_manifest_snapshot_tenant_project
ON study_manifest_snapshot(tenant_id, project_id, study_id, revision);
CREATE TRIGGER IF NOT EXISTS trg_study_manifest_snapshot_no_update
BEFORE UPDATE ON study_manifest_snapshot
BEGIN SELECT RAISE(ABORT, 'IMMUTABLE_MANIFEST_SNAPSHOT'); END;
CREATE TRIGGER IF NOT EXISTS trg_study_manifest_snapshot_no_delete
BEFORE DELETE ON study_manifest_snapshot
BEGIN SELECT RAISE(ABORT, 'IMMUTABLE_MANIFEST_SNAPSHOT'); END;
