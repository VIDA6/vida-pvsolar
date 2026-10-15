CREATE TABLE IF NOT EXISTS project_delivery_schema_version (
    singleton INTEGER PRIMARY KEY CHECK(singleton = 1),
    schema_version TEXT NOT NULL,
    migration_version INTEGER NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS commissioning_gate_assessment (
    assessment_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    activation_id TEXT NOT NULL,
    state TEXT NOT NULL,
    policy_hash TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_commissioning_gate_project
ON commissioning_gate_assessment(project_id, created_at);

CREATE TABLE IF NOT EXISTS support_handoff_record (
    handoff_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    handover_id TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_support_handoff_project
ON support_handoff_record(project_id, created_at);

CREATE TABLE IF NOT EXISTS digital_project_twin_revision (
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    twin_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    site_id TEXT NOT NULL,
    study_id TEXT,
    activation_id TEXT NOT NULL,
    lifecycle_state TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, project_id, twin_id, revision)
);

CREATE INDEX IF NOT EXISTS idx_digital_twin_project
ON digital_project_twin_revision(tenant_id, project_id, updated_at);

CREATE INDEX IF NOT EXISTS idx_digital_twin_activation
ON digital_project_twin_revision(tenant_id, project_id, activation_id);

CREATE TABLE IF NOT EXISTS digital_project_twin_audit (
    event_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    twin_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    action TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    from_state TEXT,
    to_state TEXT NOT NULL,
    before_hash TEXT,
    after_hash TEXT NOT NULL,
    occurred_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_digital_twin_audit_project
ON digital_project_twin_audit(tenant_id, project_id, twin_id, occurred_at);


CREATE TABLE IF NOT EXISTS asset_registry_revision (
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    registry_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    site_id TEXT NOT NULL,
    twin_id TEXT,
    payload_hash TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, project_id, registry_id, revision)
);

CREATE INDEX IF NOT EXISTS idx_asset_registry_project
ON asset_registry_revision(tenant_id, project_id, updated_at);

CREATE INDEX IF NOT EXISTS idx_asset_registry_twin
ON asset_registry_revision(tenant_id, project_id, twin_id);

CREATE TABLE IF NOT EXISTS asset_registry_audit (
    event_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    registry_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    actor_id TEXT NOT NULL,
    before_hash TEXT,
    after_hash TEXT NOT NULL,
    occurred_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_asset_registry_audit_project
ON asset_registry_audit(tenant_id, project_id, registry_id, occurred_at);


CREATE TABLE IF NOT EXISTS requirement_traceability_revision (
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    traceability_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    site_id TEXT NOT NULL,
    twin_id TEXT,
    payload_hash TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, project_id, traceability_id, revision)
);

CREATE INDEX IF NOT EXISTS idx_requirement_traceability_project
ON requirement_traceability_revision(tenant_id, project_id, updated_at);

CREATE INDEX IF NOT EXISTS idx_requirement_traceability_twin
ON requirement_traceability_revision(tenant_id, project_id, twin_id);

CREATE TABLE IF NOT EXISTS requirement_traceability_audit (
    event_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    traceability_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    actor_id TEXT NOT NULL,
    before_hash TEXT,
    after_hash TEXT NOT NULL,
    occurred_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_requirement_traceability_audit_project
ON requirement_traceability_audit(
    tenant_id, project_id, traceability_id, occurred_at
);


CREATE TABLE IF NOT EXISTS change_impact_assessment (
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    assessment_id TEXT NOT NULL,
    change_id TEXT NOT NULL,
    site_id TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, project_id, assessment_id)
);

CREATE INDEX IF NOT EXISTS idx_change_impact_project
ON change_impact_assessment(tenant_id, project_id, change_id, created_at);

CREATE TABLE IF NOT EXISTS construction_change_revision (
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    change_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    site_id TEXT NOT NULL,
    status TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, project_id, change_id, revision)
);

CREATE INDEX IF NOT EXISTS idx_construction_change_project
ON construction_change_revision(tenant_id, project_id, change_id, occurred_at);

CREATE TABLE IF NOT EXISTS change_control_audit (
    event_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    change_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    action TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    assessment_id TEXT,
    evidence_json TEXT NOT NULL,
    occurred_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_change_control_audit_project
ON change_control_audit(tenant_id, project_id, change_id, occurred_at);


CREATE TABLE IF NOT EXISTS cad_document_revision (
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    cad_document_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    site_id TEXT NOT NULL,
    study_id TEXT,
    controlled_document_id TEXT NOT NULL,
    controlled_document_revision TEXT NOT NULL,
    geometry_hash TEXT NOT NULL,
    semantic_hash TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, project_id, cad_document_id, revision)
);

CREATE INDEX IF NOT EXISTS idx_cad_document_project
ON cad_document_revision(tenant_id, project_id, updated_at);

CREATE INDEX IF NOT EXISTS idx_cad_document_controlled_document
ON cad_document_revision(
    tenant_id, project_id, controlled_document_id, controlled_document_revision
);

CREATE TABLE IF NOT EXISTS cad_document_audit (
    event_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    cad_document_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    actor_id TEXT NOT NULL,
    geometry_hash TEXT NOT NULL,
    semantic_hash TEXT NOT NULL,
    occurred_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_cad_document_audit_project
ON cad_document_audit(
    tenant_id, project_id, cad_document_id, occurred_at
);


CREATE TABLE IF NOT EXISTS visual_asset_revision (
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    asset_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    site_id TEXT NOT NULL,
    study_id TEXT,
    source_type TEXT NOT NULL,
    evidence_role TEXT NOT NULL,
    source_reference_id TEXT NOT NULL,
    parent_asset_id TEXT,
    original_asset_id TEXT,
    file_hash TEXT NOT NULL,
    semantic_hash TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, project_id, asset_id, revision)
);

CREATE INDEX IF NOT EXISTS idx_visual_asset_project
ON visual_asset_revision(tenant_id, project_id, created_at);

CREATE INDEX IF NOT EXISTS idx_visual_asset_lineage
ON visual_asset_revision(
    tenant_id, project_id, original_asset_id, parent_asset_id
);

CREATE TABLE IF NOT EXISTS visual_asset_audit (
    event_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    asset_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    actor_id TEXT NOT NULL,
    semantic_hash TEXT NOT NULL,
    occurred_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_visual_asset_audit_project
ON visual_asset_audit(
    tenant_id, project_id, asset_id, occurred_at
);


CREATE TABLE IF NOT EXISTS engineering_report_revision (
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    report_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    supersedes_revision INTEGER,
    study_id TEXT,
    site_id TEXT,
    report_type TEXT NOT NULL,
    status TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    issued_at TEXT,
    PRIMARY KEY (tenant_id, project_id, report_id, revision)
);

CREATE INDEX IF NOT EXISTS idx_engineering_report_project
ON engineering_report_revision(
    tenant_id, project_id, report_id, revision
);

CREATE TABLE IF NOT EXISTS engineering_report_audit (
    event_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    report_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    actor_id TEXT NOT NULL,
    status TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    occurred_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_engineering_report_audit_project
ON engineering_report_audit(
    tenant_id, project_id, report_id, occurred_at
);
