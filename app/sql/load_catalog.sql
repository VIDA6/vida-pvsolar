PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS load_catalog_schema_version (
    singleton_id INTEGER PRIMARY KEY CHECK (singleton_id = 1),
    schema_version TEXT NOT NULL,
    migration_version INTEGER NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS load_catalog (
    load_id TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision >= 1),
    sector TEXT NOT NULL,
    category TEXT NOT NULL,
    category_norm TEXT NOT NULL,
    subcategory TEXT NOT NULL,
    subcategory_norm TEXT NOT NULL,
    load_type TEXT NOT NULL,
    device_name TEXT NOT NULL,
    device_name_norm TEXT NOT NULL,
    generic_name TEXT NOT NULL,
    generic_name_norm TEXT NOT NULL,
    manufacturer TEXT,
    manufacturer_norm TEXT,
    model TEXT,
    model_norm TEXT,
    rated_power_w REAL,
    typical_power_w REAL,
    min_power_w REAL,
    max_power_w REAL,
    standby_power_w REAL,
    voltage_v REAL,
    phase TEXT,
    frequency_hz REAL,
    power_factor REAL,
    efficiency REAL,
    motor_load INTEGER NOT NULL DEFAULT 0,
    criticality TEXT NOT NULL,
    interruptible_load INTEGER NOT NULL DEFAULT 0,
    cycling_json TEXT NOT NULL,
    operating_hours_per_day REAL,
    day_operation INTEGER,
    night_operation INTEGER,
    weekday_profile TEXT,
    weekend_profile TEXT,
    seasonality_json TEXT,
    starting_power_w REAL,
    starting_current_a REAL,
    starting_current_multiplier REAL,
    starting_kva REAL,
    ev_charging_json TEXT,
    stochastic_foundation_json TEXT,
    catalog_status TEXT NOT NULL DEFAULT 'UNKNOWN',
    verification_status TEXT NOT NULL,
    confidence TEXT NOT NULL,
    last_verified TEXT,
    created_at TEXT NOT NULL,
    PRIMARY KEY (load_id, revision)
);

CREATE INDEX IF NOT EXISTS ix_load_catalog_sector
ON load_catalog(sector, category_norm, device_name_norm);

CREATE INDEX IF NOT EXISTS ix_load_catalog_identity
ON load_catalog(manufacturer_norm, model_norm);

CREATE INDEX IF NOT EXISTS ix_load_catalog_taxonomy
ON load_catalog(sector, category_norm, subcategory_norm, device_name_norm);

CREATE INDEX IF NOT EXISTS ix_load_catalog_power
ON load_catalog(typical_power_w, rated_power_w, sector, revision);

CREATE INDEX IF NOT EXISTS ix_load_catalog_status
ON load_catalog(catalog_status, verification_status, sector, revision);
CREATE TABLE IF NOT EXISTS load_source (
    source_id TEXT NOT NULL,
    load_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    source_type TEXT NOT NULL,
    source_reference TEXT NOT NULL,
    dataset TEXT,
    document TEXT,
    page INTEGER,
    url TEXT,
    source_revision TEXT,
    source_date TEXT,
    confidence TEXT NOT NULL,
    verification_status TEXT NOT NULL,
    last_verified TEXT,
    notes TEXT,
    PRIMARY KEY (source_id, load_id, revision),
    FOREIGN KEY (load_id, revision)
        REFERENCES load_catalog(load_id, revision)
        ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS load_parameter_provenance (
    load_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    parameter_name TEXT NOT NULL,
    source_id TEXT NOT NULL,
    raw_value TEXT,
    normalized_value TEXT,
    unit TEXT,
    page INTEGER,
    confidence TEXT NOT NULL,
    verification_status TEXT NOT NULL,
    PRIMARY KEY (load_id, revision, parameter_name, source_id),
    FOREIGN KEY (load_id, revision)
        REFERENCES load_catalog(load_id, revision)
        ON DELETE CASCADE,
    FOREIGN KEY (source_id, load_id, revision)
        REFERENCES load_source(source_id, load_id, revision)
        ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS load_profile_template (
    profile_id TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision >= 1),
    name TEXT NOT NULL,
    sector TEXT,
    profile_type TEXT NOT NULL,
    resolution TEXT NOT NULL,
    template_json TEXT NOT NULL,
    source_type TEXT NOT NULL,
    source_reference TEXT NOT NULL,
    confidence TEXT NOT NULL,
    verification_status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (profile_id, revision)
);

CREATE TABLE IF NOT EXISTS load_schedule_template (
    schedule_id TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision >= 1),
    name TEXT NOT NULL,
    schedule_json TEXT NOT NULL,
    source_type TEXT NOT NULL,
    source_reference TEXT NOT NULL,
    confidence TEXT NOT NULL,
    verification_status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (schedule_id, revision)
);
