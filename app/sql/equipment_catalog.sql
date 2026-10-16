PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS equipment_record (
    catalog_id TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision >= 1),
    equipment_type TEXT NOT NULL CHECK (
        equipment_type IN ('PV_MODULE','INVERTER','BATTERY')
    ),
    manufacturer TEXT NOT NULL,
    manufacturer_norm TEXT NOT NULL,
    series TEXT,
    model TEXT NOT NULL,
    model_norm TEXT NOT NULL,
    lifecycle_status TEXT NOT NULL CHECK (
        lifecycle_status IN ('ACTIVE','DISCONTINUED','UNKNOWN')
    ),
    catalog_status TEXT NOT NULL DEFAULT 'UNKNOWN' CHECK (
        catalog_status IN ('VERIFIED','LEGACY_VERIFIED_SOURCE','UNVERIFIED','CONFLICTED','DISCONTINUED','OBSOLETE','UNKNOWN')
    ),
    verification_status TEXT NOT NULL CHECK (
        verification_status IN ('UNVERIFIED','VERIFIED','STALE','CONFLICTING')
    ),
    last_verified TEXT,
    confidence TEXT NOT NULL CHECK (
        confidence IN ('HIGH','MEDIUM','LOW','UNKNOWN')
    ),
    effective_date TEXT,
    superseded_revision INTEGER CHECK (superseded_revision >= 1 OR superseded_revision IS NULL),
    ingestion_timestamp TEXT,
    conflict_status TEXT NOT NULL DEFAULT 'NONE' CHECK (
        conflict_status IN ('NONE','OPEN','RESOLVED','ACCEPTED_DIFFERENCE')
    ),
    created_at TEXT NOT NULL,
    PRIMARY KEY (catalog_id, revision)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_equipment_identity_revision
ON equipment_record(equipment_type, manufacturer_norm, model_norm, revision);

CREATE INDEX IF NOT EXISTS ix_equipment_search
ON equipment_record(equipment_type, manufacturer_norm, model_norm);

CREATE INDEX IF NOT EXISTS ix_equipment_status_search
ON equipment_record(
    equipment_type, catalog_status, verification_status, revision
);
CREATE TABLE IF NOT EXISTS equipment_source (
    source_id TEXT NOT NULL,
    catalog_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    source_type TEXT NOT NULL CHECK (
        source_type IN (
            'CEC','SAM','PVSYST_PAN','PVSYST_OND',
            'OFFICIAL_MANUFACTURER','MANUFACTURER_DATASHEET',
            'MANUFACTURER_MANUAL','CERTIFICATION',
            'OFFICIAL_DISTRIBUTOR','THIRD_PARTY','REFERENCE_DATASET',
            'ENGINEERING_DEFAULT','USER_SUPPLIED'
        )
    ),
    source_reference TEXT NOT NULL,
    source_date TEXT,
    document_hash TEXT,
    document_revision TEXT,
    verification_status TEXT NOT NULL CHECK (
        verification_status IN ('UNVERIFIED','VERIFIED','STALE','CONFLICTING')
    ),
    last_verified TEXT,
    confidence TEXT NOT NULL CHECK (
        confidence IN ('HIGH','MEDIUM','LOW','UNKNOWN')
    ),
    notes TEXT,
    PRIMARY KEY (source_id, catalog_id, revision),
    FOREIGN KEY (catalog_id, revision)
        REFERENCES equipment_record(catalog_id, revision)
        ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS ix_equipment_source_record
ON equipment_source(catalog_id, revision);
CREATE TABLE IF NOT EXISTS pv_module_spec (
    catalog_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    technology TEXT,
    cell_type TEXT,
    pmax_w REAL,
    voc_v REAL,
    vmp_v REAL,
    isc_a REAL,
    imp_a REAL,
    efficiency_fraction REAL,
    pmax_temp_coeff_per_c REAL,
    voc_temp_coeff_per_c REAL,
    vmp_temp_coeff_per_c REAL,
    isc_temp_coeff_per_c REAL,
    noct_c REAL,
    nmot_c REAL,
    max_system_voltage_v REAL,
    max_fuse_a REAL,
    width_m REAL,
    height_m REAL,
    thickness_m REAL,
    weight_kg REAL,
    cell_count INTEGER,
    connector TEXT,
    mechanical_load_pa REAL,
    operating_temperature_min_c REAL,
    operating_temperature_max_c REAL,
    bifacial INTEGER CHECK (bifacial IN (0,1) OR bifacial IS NULL),
    bifaciality_fraction REAL,
    warranty_years REAL,
    certifications_json TEXT NOT NULL DEFAULT '[]',
    PRIMARY KEY (catalog_id, revision),
    FOREIGN KEY (catalog_id, revision)
        REFERENCES equipment_record(catalog_id, revision)
        ON DELETE RESTRICT
);
CREATE INDEX IF NOT EXISTS ix_pv_module_power_search
ON pv_module_spec(pmax_w, catalog_id, revision);

CREATE INDEX IF NOT EXISTS ix_pv_module_technology_search
ON pv_module_spec(technology, bifacial, catalog_id, revision);

CREATE TABLE IF NOT EXISTS inverter_spec (
    catalog_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    inverter_type TEXT,
    operating_mode TEXT,
    rated_ac_power_kw REAL,
    max_ac_power_kw REAL,
    max_apparent_power_kva REAL,
    ac_voltage_v REAL,
    ac_phase TEXT,
    frequency_hz REAL,
    rated_ac_current_a REAL,
    grid_connection TEXT,
    rated_dc_power_kw REAL,
    max_dc_power_kw REAL,
    max_dc_voltage_v REAL,
    startup_voltage_v REAL,
    nominal_dc_voltage_v REAL,
    mppt_min_voltage_v REAL,
    mppt_max_voltage_v REAL,
    full_power_mppt_min_voltage_v REAL,
    full_power_mppt_max_voltage_v REAL,
    mppt_count INTEGER,
    inputs_per_mppt INTEGER,
    input_count INTEGER,
    max_current_per_mppt_a REAL,
    max_isc_per_mppt_a REAL,
    efficiency_fraction REAL,
    euro_efficiency_fraction REAL,
    power_factor_min REAL,
    power_factor_max REAL,
    thd_fraction REAL,
    surge_power_kw REAL,
    surge_apparent_power_kva REAL,
    overload_fraction REAL,
    battery_voltage_min_v REAL,
    battery_voltage_max_v REAL,
    battery_current_max_a REAL,
    charge_current_max_a REAL,
    discharge_current_max_a REAL,
    battery_charge_power_max_kw REAL,
    battery_discharge_power_max_kw REAL,
    surge_duration_s REAL,
    can_supported INTEGER,
    rs485_supported INTEGER,
    modbus_supported INTEGER,
    supported_battery_chemistries_json TEXT NOT NULL DEFAULT '[]',
    approved_batteries_json TEXT NOT NULL DEFAULT '[]',
    incompatible_batteries_json TEXT NOT NULL DEFAULT '[]',
    minimum_bms_firmware TEXT,
    protocol_version TEXT,
    ip_rating TEXT,
    operating_temperature_min_c REAL,
    operating_temperature_max_c REAL,
    width_m REAL,
    height_m REAL,
    depth_m REAL,
    weight_kg REAL,
    PRIMARY KEY (catalog_id, revision),
    FOREIGN KEY (catalog_id, revision)
        REFERENCES equipment_record(catalog_id, revision)
        ON DELETE RESTRICT
);
CREATE INDEX IF NOT EXISTS ix_inverter_power_search
ON inverter_spec(rated_ac_power_kw, catalog_id, revision);

CREATE INDEX IF NOT EXISTS ix_inverter_type_phase_search
ON inverter_spec(inverter_type, ac_phase, mppt_count, catalog_id, revision);

CREATE TABLE IF NOT EXISTS battery_spec (
    catalog_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    battery_architecture TEXT,
    chemistry TEXT,
    vmin_v REAL,
    vnom_v REAL,
    vmax_v REAL,
    capacity_ah REAL,
    nominal_energy_kwh REAL,
    usable_energy_kwh REAL,
    continuous_current_a REAL,
    peak_current_a REAL,
    charge_current_max_a REAL,
    discharge_current_max_a REAL,
    continuous_power_kw REAL,
    peak_power_kw REAL,
    charge_power_max_kw REAL,
    peak_duration_s REAL,
    c_rate REAL,
    charge_c_rate REAL,
    discharge_c_rate REAL,
    dod_fraction REAL,
    soc_min_fraction REAL,
    soc_max_fraction REAL,
    round_trip_efficiency REAL,
    cycle_life REAL,
    series_limit INTEGER,
    parallel_limit INTEGER,
    bms TEXT,
    can_supported INTEGER,
    rs485_supported INTEGER,
    modbus_supported INTEGER,
    minimum_inverter_firmware TEXT,
    protocol_version TEXT,
    ip_rating TEXT,
    operating_temperature_min_c REAL,
    operating_temperature_max_c REAL,
    width_m REAL,
    height_m REAL,
    depth_m REAL,
    weight_kg REAL,
    warranty_years REAL,
    compatible_inverters_json TEXT NOT NULL DEFAULT '[]',
    incompatible_inverters_json TEXT NOT NULL DEFAULT '[]',
    PRIMARY KEY (catalog_id, revision),
    FOREIGN KEY (catalog_id, revision)
        REFERENCES equipment_record(catalog_id, revision)
        ON DELETE RESTRICT
);



CREATE INDEX IF NOT EXISTS ix_battery_energy_search
ON battery_spec(nominal_energy_kwh, catalog_id, revision);

CREATE INDEX IF NOT EXISTS ix_battery_chemistry_voltage_search
ON battery_spec(chemistry, vnom_v, catalog_id, revision);

CREATE TABLE IF NOT EXISTS equipment_parameter_provenance (
    catalog_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    parameter_name TEXT NOT NULL,
    source_id TEXT NOT NULL,
    page INTEGER CHECK (page >= 1 OR page IS NULL),
    raw_label TEXT,
    raw_value TEXT,
    normalized_value TEXT,
    unit TEXT,
    extraction_method TEXT NOT NULL,
    verification_status TEXT NOT NULL CHECK (
        verification_status IN ('UNVERIFIED','VERIFIED','STALE','CONFLICTING')
    ),
    confidence TEXT NOT NULL CHECK (
        confidence IN ('HIGH','MEDIUM','LOW','UNKNOWN')
    ),
    PRIMARY KEY (
        catalog_id, revision, parameter_name, source_id,
        extraction_method
    ),
    FOREIGN KEY (catalog_id, revision)
        REFERENCES equipment_record(catalog_id, revision)
        ON DELETE RESTRICT,
    FOREIGN KEY (source_id, catalog_id, revision)
        REFERENCES equipment_source(source_id, catalog_id, revision)
        ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS ix_parameter_provenance_record
ON equipment_parameter_provenance(catalog_id, revision, parameter_name);

CREATE TABLE IF NOT EXISTS catalog_schema_version (
    singleton_id INTEGER PRIMARY KEY CHECK (singleton_id = 1),
    schema_version TEXT NOT NULL,
    migration_version INTEGER NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dataset_source (
    dataset_source_id TEXT PRIMARY KEY,
    source_type TEXT NOT NULL,
    source_name TEXT NOT NULL,
    source_version TEXT,
    source_date TEXT,
    source_reference TEXT NOT NULL,
    freshness_status TEXT NOT NULL CHECK (
        freshness_status IN ('CURRENT','LEGACY_VERIFIED_SOURCE','UNKNOWN')
    ),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS import_batch (
    import_batch_id TEXT PRIMARY KEY,
    dataset_source_id TEXT NOT NULL,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    status TEXT NOT NULL CHECK (
        status IN ('RUNNING','SUCCEEDED','PARTIAL','FAILED')
    ),
    record_count INTEGER NOT NULL DEFAULT 0,
    rejected_records INTEGER NOT NULL DEFAULT 0,
    warning_count INTEGER NOT NULL DEFAULT 0,
    conflict_count INTEGER NOT NULL DEFAULT 0,
    notes TEXT,
    FOREIGN KEY (dataset_source_id)
        REFERENCES dataset_source(dataset_source_id)
        ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS import_job (
    import_job_id TEXT PRIMARY KEY,
    import_batch_id TEXT NOT NULL,
    source_item_reference TEXT,
    status TEXT NOT NULL CHECK (
        status IN ('IMPORTED','REJECTED','CONFLICTING')
    ),
    equipment_type TEXT,
    manufacturer TEXT,
    model TEXT,
    catalog_id TEXT,
    revision INTEGER,
    warnings_json TEXT NOT NULL DEFAULT '[]',
    error_message TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (import_batch_id)
        REFERENCES import_batch(import_batch_id)
        ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS ix_import_job_batch
ON import_job(import_batch_id);

CREATE TABLE IF NOT EXISTS manufacturer_alias (
    alias_norm TEXT PRIMARY KEY,
    canonical_manufacturer TEXT NOT NULL,
    source_reference TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS model_alias (
    equipment_type TEXT NOT NULL,
    manufacturer_norm TEXT NOT NULL,
    alias_norm TEXT NOT NULL,
    canonical_model TEXT NOT NULL,
    source_reference TEXT,
    created_at TEXT NOT NULL,
    PRIMARY KEY (equipment_type, manufacturer_norm, alias_norm)
);

CREATE TABLE IF NOT EXISTS equipment_verification_history (
    history_id INTEGER PRIMARY KEY AUTOINCREMENT,
    catalog_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    previous_status TEXT,
    new_status TEXT NOT NULL,
    changed_at TEXT NOT NULL,
    reason TEXT NOT NULL,
    source_reference TEXT,
    FOREIGN KEY (catalog_id, revision)
        REFERENCES equipment_record(catalog_id, revision)
        ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS equipment_spec_conflict (
    conflict_id TEXT PRIMARY KEY,
    catalog_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    parameter_name TEXT NOT NULL,
    source_a TEXT NOT NULL,
    source_b TEXT NOT NULL,
    revision_a INTEGER NOT NULL,
    revision_b INTEGER NOT NULL,
    value_a TEXT NOT NULL,
    value_b TEXT NOT NULL,
    selected_value TEXT,
    selection_reason TEXT,
    confidence TEXT NOT NULL CHECK (
        confidence IN ('HIGH','MEDIUM','LOW','UNKNOWN')
    ),
    status TEXT NOT NULL CHECK (
        status IN ('OPEN','RESOLVED','ACCEPTED_DIFFERENCE')
    ),
    created_at TEXT NOT NULL,
    FOREIGN KEY (catalog_id, revision)
        REFERENCES equipment_record(catalog_id, revision)
        ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS ix_spec_conflict_record
ON equipment_spec_conflict(catalog_id, revision, status);
