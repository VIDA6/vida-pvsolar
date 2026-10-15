-- GENERATED FILE. Source of truth: app/sql/*.sql + scripts/generate_postgres_schema.py
-- Phase D PostgreSQL/Supabase architecture. Do not hand-edit.
CREATE SCHEMA IF NOT EXISTS vida_core;
CREATE SCHEMA IF NOT EXISTS vida_api;
REVOKE ALL ON SCHEMA vida_core FROM PUBLIC;
REVOKE ALL ON SCHEMA vida_api FROM PUBLIC;
ALTER DEFAULT PRIVILEGES IN SCHEMA vida_core REVOKE ALL ON TABLES FROM PUBLIC;
ALTER DEFAULT PRIVILEGES IN SCHEMA vida_core REVOKE ALL ON SEQUENCES FROM PUBLIC;
ALTER DEFAULT PRIVILEGES IN SCHEMA vida_core REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
ALTER DEFAULT PRIVILEGES IN SCHEMA vida_api REVOKE ALL ON TABLES FROM PUBLIC;
ALTER DEFAULT PRIVILEGES IN SCHEMA vida_api REVOKE ALL ON SEQUENCES FROM PUBLIC;
ALTER DEFAULT PRIVILEGES IN SCHEMA vida_api REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
    EXECUTE 'REVOKE ALL ON SCHEMA vida_core FROM anon';
    EXECUTE 'REVOKE ALL ON SCHEMA vida_api FROM anon';
  END IF;
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
    EXECUTE 'REVOKE ALL ON SCHEMA vida_core FROM authenticated';
    EXECUTE 'REVOKE ALL ON SCHEMA vida_api FROM authenticated';
  END IF;
END
$$;

CREATE TABLE IF NOT EXISTS vida_core.vida_schema_migration (
    migration_name text PRIMARY KEY,
    sha256 text NOT NULL,
    applied_at timestamptz NOT NULL DEFAULT now()
);

-- Source: equipment_catalog.sql
CREATE TABLE IF NOT EXISTS vida_core.equipment_record (
    catalog_id text NOT NULL,
    revision integer NOT NULL CHECK (revision >= 1),
    equipment_type text NOT NULL CHECK ( equipment_type IN ('PV_MODULE','INVERTER','BATTERY') ),
    manufacturer text NOT NULL,
    manufacturer_norm text NOT NULL,
    series text,
    model text NOT NULL,
    model_norm text NOT NULL,
    lifecycle_status text NOT NULL CHECK ( lifecycle_status IN ('ACTIVE','DISCONTINUED','UNKNOWN') ),
    catalog_status text NOT NULL DEFAULT 'UNKNOWN' CHECK ( catalog_status IN ('VERIFIED','LEGACY_VERIFIED_SOURCE','UNVERIFIED','CONFLICTED','DISCONTINUED','OBSOLETE','UNKNOWN') ),
    verification_status text NOT NULL CHECK ( verification_status IN ('UNVERIFIED','VERIFIED','STALE','CONFLICTING') ),
    last_verified timestamptz,
    confidence text NOT NULL CHECK ( confidence IN ('HIGH','MEDIUM','LOW','UNKNOWN') ),
    effective_date date,
    superseded_revision integer CHECK (superseded_revision >= 1 OR superseded_revision IS NULL),
    ingestion_timestamp timestamptz,
    conflict_status text NOT NULL DEFAULT 'NONE' CHECK ( conflict_status IN ('NONE','OPEN','RESOLVED','ACCEPTED_DIFFERENCE') ),
    created_at timestamptz NOT NULL,
    PRIMARY KEY (catalog_id, revision)
);

CREATE TABLE IF NOT EXISTS vida_core.equipment_source (
    source_id text NOT NULL,
    catalog_id text NOT NULL,
    revision integer NOT NULL,
    source_type text NOT NULL CHECK ( source_type IN ( 'CEC','SAM','PVSYST_PAN','PVSYST_OND', 'OFFICIAL_MANUFACTURER','MANUFACTURER_DATASHEET', 'MANUFACTURER_MANUAL','CERTIFICATION', 'OFFICIAL_DISTRIBUTOR','THIRD_PARTY','REFERENCE_DATASET', 'ENGINEERING_DEFAULT','USER_SUPPLIED' ) ),
    source_reference text NOT NULL,
    source_date date,
    document_hash text,
    document_revision text,
    verification_status text NOT NULL CHECK ( verification_status IN ('UNVERIFIED','VERIFIED','STALE','CONFLICTING') ),
    last_verified timestamptz,
    confidence text NOT NULL CHECK ( confidence IN ('HIGH','MEDIUM','LOW','UNKNOWN') ),
    notes text,
    PRIMARY KEY (source_id, catalog_id, revision),
    FOREIGN KEY (catalog_id, revision) REFERENCES vida_core.equipment_record(catalog_id, revision) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS vida_core.pv_module_spec (
    catalog_id text NOT NULL,
    revision integer NOT NULL,
    technology text,
    cell_type text,
    pmax_w double precision,
    voc_v double precision,
    vmp_v double precision,
    isc_a double precision,
    imp_a double precision,
    efficiency_fraction double precision,
    pmax_temp_coeff_per_c double precision,
    voc_temp_coeff_per_c double precision,
    vmp_temp_coeff_per_c double precision,
    isc_temp_coeff_per_c double precision,
    noct_c double precision,
    nmot_c double precision,
    max_system_voltage_v double precision,
    max_fuse_a double precision,
    width_m double precision,
    height_m double precision,
    thickness_m double precision,
    weight_kg double precision,
    cell_count bigint,
    connector text,
    mechanical_load_pa double precision,
    operating_temperature_min_c double precision,
    operating_temperature_max_c double precision,
    bifacial boolean,
    bifaciality_fraction double precision,
    warranty_years double precision,
    certifications_json jsonb NOT NULL DEFAULT '[]',
    PRIMARY KEY (catalog_id, revision),
    FOREIGN KEY (catalog_id, revision) REFERENCES vida_core.equipment_record(catalog_id, revision) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS vida_core.inverter_spec (
    catalog_id text NOT NULL,
    revision integer NOT NULL,
    inverter_type text,
    operating_mode text,
    rated_ac_power_kw double precision,
    max_ac_power_kw double precision,
    max_apparent_power_kva double precision,
    ac_voltage_v double precision,
    ac_phase text,
    frequency_hz double precision,
    rated_ac_current_a double precision,
    grid_connection text,
    rated_dc_power_kw double precision,
    max_dc_power_kw double precision,
    max_dc_voltage_v double precision,
    startup_voltage_v double precision,
    nominal_dc_voltage_v double precision,
    mppt_min_voltage_v double precision,
    mppt_max_voltage_v double precision,
    full_power_mppt_min_voltage_v double precision,
    full_power_mppt_max_voltage_v double precision,
    mppt_count bigint,
    inputs_per_mppt integer,
    input_count bigint,
    max_current_per_mppt_a double precision,
    max_isc_per_mppt_a double precision,
    efficiency_fraction double precision,
    euro_efficiency_fraction double precision,
    power_factor_min double precision,
    power_factor_max double precision,
    thd_fraction double precision,
    surge_power_kw double precision,
    surge_apparent_power_kva double precision,
    overload_fraction double precision,
    battery_voltage_min_v double precision,
    battery_voltage_max_v double precision,
    battery_current_max_a double precision,
    charge_current_max_a double precision,
    discharge_current_max_a double precision,
    battery_charge_power_max_kw double precision,
    battery_discharge_power_max_kw double precision,
    surge_duration_s double precision,
    can_supported boolean,
    rs485_supported boolean,
    modbus_supported boolean,
    supported_battery_chemistries_json jsonb NOT NULL DEFAULT '[]',
    approved_batteries_json jsonb NOT NULL DEFAULT '[]',
    incompatible_batteries_json jsonb NOT NULL DEFAULT '[]',
    minimum_bms_firmware text,
    protocol_version text,
    ip_rating text,
    operating_temperature_min_c double precision,
    operating_temperature_max_c double precision,
    width_m double precision,
    height_m double precision,
    depth_m double precision,
    weight_kg double precision,
    PRIMARY KEY (catalog_id, revision),
    FOREIGN KEY (catalog_id, revision) REFERENCES vida_core.equipment_record(catalog_id, revision) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS vida_core.battery_spec (
    catalog_id text NOT NULL,
    revision integer NOT NULL,
    battery_architecture text,
    chemistry text,
    vmin_v double precision,
    vnom_v double precision,
    vmax_v double precision,
    capacity_ah double precision,
    nominal_energy_kwh double precision,
    usable_energy_kwh double precision,
    continuous_current_a double precision,
    peak_current_a double precision,
    charge_current_max_a double precision,
    discharge_current_max_a double precision,
    continuous_power_kw double precision,
    peak_power_kw double precision,
    charge_power_max_kw double precision,
    peak_duration_s double precision,
    c_rate double precision,
    charge_c_rate double precision,
    discharge_c_rate double precision,
    dod_fraction double precision,
    soc_min_fraction double precision,
    soc_max_fraction double precision,
    round_trip_efficiency double precision,
    cycle_life double precision,
    series_limit integer,
    parallel_limit integer,
    bms text,
    can_supported boolean,
    rs485_supported boolean,
    modbus_supported boolean,
    minimum_inverter_firmware text,
    protocol_version text,
    ip_rating text,
    operating_temperature_min_c double precision,
    operating_temperature_max_c double precision,
    width_m double precision,
    height_m double precision,
    depth_m double precision,
    weight_kg double precision,
    warranty_years double precision,
    compatible_inverters_json jsonb NOT NULL DEFAULT '[]',
    incompatible_inverters_json jsonb NOT NULL DEFAULT '[]',
    PRIMARY KEY (catalog_id, revision),
    FOREIGN KEY (catalog_id, revision) REFERENCES vida_core.equipment_record(catalog_id, revision) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS vida_core.equipment_parameter_provenance (
    catalog_id text NOT NULL,
    revision integer NOT NULL,
    parameter_name text NOT NULL,
    source_id text NOT NULL,
    page integer CHECK (page >= 1 OR page IS NULL),
    raw_label text,
    raw_value text,
    normalized_value text,
    unit text,
    extraction_method text NOT NULL,
    verification_status text NOT NULL CHECK ( verification_status IN ('UNVERIFIED','VERIFIED','STALE','CONFLICTING') ),
    confidence text NOT NULL CHECK ( confidence IN ('HIGH','MEDIUM','LOW','UNKNOWN') ),
    PRIMARY KEY ( catalog_id, revision, parameter_name, source_id, extraction_method ),
    FOREIGN KEY (catalog_id, revision) REFERENCES vida_core.equipment_record(catalog_id, revision) ON DELETE RESTRICT,
    FOREIGN KEY (source_id, catalog_id, revision) REFERENCES vida_core.equipment_source(source_id, catalog_id, revision) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS vida_core.catalog_schema_version (
    singleton_id integer PRIMARY KEY CHECK (singleton_id = 1),
    schema_version text NOT NULL,
    migration_version integer NOT NULL,
    updated_at timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS vida_core.dataset_source (
    dataset_source_id text PRIMARY KEY,
    source_type text NOT NULL,
    source_name text NOT NULL,
    source_version text,
    source_date date,
    source_reference text NOT NULL,
    freshness_status text NOT NULL CHECK ( freshness_status IN ('CURRENT','LEGACY_VERIFIED_SOURCE','UNKNOWN') ),
    created_at timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS vida_core.import_batch (
    import_batch_id text PRIMARY KEY,
    dataset_source_id text NOT NULL,
    started_at timestamptz NOT NULL,
    completed_at timestamptz,
    status text NOT NULL CHECK ( status IN ('RUNNING','SUCCEEDED','PARTIAL','FAILED') ),
    record_count bigint NOT NULL DEFAULT 0,
    rejected_records bigint NOT NULL DEFAULT 0,
    warning_count bigint NOT NULL DEFAULT 0,
    conflict_count bigint NOT NULL DEFAULT 0,
    notes text,
    FOREIGN KEY (dataset_source_id) REFERENCES vida_core.dataset_source(dataset_source_id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS vida_core.import_job (
    import_job_id text PRIMARY KEY,
    import_batch_id text NOT NULL,
    source_item_reference text,
    status text NOT NULL CHECK ( status IN ('IMPORTED','REJECTED','CONFLICTING') ),
    equipment_type text,
    manufacturer text,
    model text,
    catalog_id text,
    revision integer,
    warnings_json jsonb NOT NULL DEFAULT '[]',
    error_message text,
    created_at timestamptz NOT NULL,
    FOREIGN KEY (import_batch_id) REFERENCES vida_core.import_batch(import_batch_id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS vida_core.manufacturer_alias (
    alias_norm text PRIMARY KEY,
    canonical_manufacturer text NOT NULL,
    source_reference text,
    created_at timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS vida_core.model_alias (
    equipment_type text NOT NULL,
    manufacturer_norm text NOT NULL,
    alias_norm text NOT NULL,
    canonical_model text NOT NULL,
    source_reference text,
    created_at timestamptz NOT NULL,
    PRIMARY KEY (equipment_type, manufacturer_norm, alias_norm)
);

CREATE TABLE IF NOT EXISTS vida_core.equipment_verification_history (
    history_id bigint generated by default as identity PRIMARY KEY,
    catalog_id text NOT NULL,
    revision integer NOT NULL,
    previous_status text,
    new_status text NOT NULL,
    changed_at timestamptz NOT NULL,
    reason text NOT NULL,
    source_reference text,
    FOREIGN KEY (catalog_id, revision) REFERENCES vida_core.equipment_record(catalog_id, revision) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS vida_core.equipment_spec_conflict (
    conflict_id text PRIMARY KEY,
    catalog_id text NOT NULL,
    revision integer NOT NULL,
    parameter_name text NOT NULL,
    source_a text NOT NULL,
    source_b text NOT NULL,
    revision_a integer NOT NULL,
    revision_b integer NOT NULL,
    value_a text NOT NULL,
    value_b text NOT NULL,
    selected_value text,
    selection_reason text,
    confidence text NOT NULL CHECK ( confidence IN ('HIGH','MEDIUM','LOW','UNKNOWN') ),
    status text NOT NULL CHECK ( status IN ('OPEN','RESOLVED','ACCEPTED_DIFFERENCE') ),
    created_at timestamptz NOT NULL,
    FOREIGN KEY (catalog_id, revision) REFERENCES vida_core.equipment_record(catalog_id, revision) ON DELETE RESTRICT
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_equipment_identity_revision ON vida_core.equipment_record(equipment_type, manufacturer_norm, model_norm, revision);
CREATE INDEX IF NOT EXISTS ix_equipment_search ON vida_core.equipment_record(equipment_type, manufacturer_norm, model_norm);
CREATE INDEX IF NOT EXISTS ix_equipment_status_search ON vida_core.equipment_record( equipment_type, catalog_status, verification_status, revision );
CREATE INDEX IF NOT EXISTS ix_equipment_source_record ON vida_core.equipment_source(catalog_id, revision);
CREATE INDEX IF NOT EXISTS ix_pv_module_power_search ON vida_core.pv_module_spec(pmax_w, catalog_id, revision);
CREATE INDEX IF NOT EXISTS ix_pv_module_technology_search ON vida_core.pv_module_spec(technology, bifacial, catalog_id, revision);
CREATE INDEX IF NOT EXISTS ix_inverter_power_search ON vida_core.inverter_spec(rated_ac_power_kw, catalog_id, revision);
CREATE INDEX IF NOT EXISTS ix_inverter_type_phase_search ON vida_core.inverter_spec(inverter_type, ac_phase, mppt_count, catalog_id, revision);
CREATE INDEX IF NOT EXISTS ix_battery_energy_search ON vida_core.battery_spec(nominal_energy_kwh, catalog_id, revision);
CREATE INDEX IF NOT EXISTS ix_battery_chemistry_voltage_search ON vida_core.battery_spec(chemistry, vnom_v, catalog_id, revision);
CREATE INDEX IF NOT EXISTS ix_parameter_provenance_record ON vida_core.equipment_parameter_provenance(catalog_id, revision, parameter_name);
CREATE INDEX IF NOT EXISTS ix_import_job_batch ON vida_core.import_job(import_batch_id);
CREATE INDEX IF NOT EXISTS ix_spec_conflict_record ON vida_core.equipment_spec_conflict(catalog_id, revision, status);

-- Source: load_catalog.sql
CREATE TABLE IF NOT EXISTS vida_core.load_catalog_schema_version (
    singleton_id integer PRIMARY KEY CHECK (singleton_id = 1),
    schema_version text NOT NULL,
    migration_version integer NOT NULL,
    updated_at timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS vida_core.load_catalog (
    load_id text NOT NULL,
    revision integer NOT NULL CHECK (revision >= 1),
    sector text NOT NULL,
    category text NOT NULL,
    category_norm text NOT NULL,
    subcategory text NOT NULL,
    subcategory_norm text NOT NULL,
    load_type text NOT NULL,
    device_name text NOT NULL,
    device_name_norm text NOT NULL,
    generic_name text NOT NULL,
    generic_name_norm text NOT NULL,
    manufacturer text,
    manufacturer_norm text,
    model text,
    model_norm text,
    rated_power_w double precision,
    typical_power_w double precision,
    min_power_w double precision,
    max_power_w double precision,
    standby_power_w double precision,
    voltage_v double precision,
    phase text,
    frequency_hz double precision,
    power_factor double precision,
    efficiency double precision,
    motor_load boolean NOT NULL DEFAULT false,
    criticality text NOT NULL,
    interruptible_load boolean NOT NULL DEFAULT false,
    cycling_json jsonb NOT NULL,
    operating_hours_per_day double precision,
    day_operation boolean,
    night_operation boolean,
    weekday_profile text,
    weekend_profile text,
    seasonality_json jsonb,
    starting_power_w double precision,
    starting_current_a double precision,
    starting_current_multiplier double precision,
    starting_kva double precision,
    ev_charging_json jsonb,
    stochastic_foundation_json jsonb,
    catalog_status text NOT NULL DEFAULT 'UNKNOWN',
    verification_status text NOT NULL,
    confidence text NOT NULL,
    last_verified timestamptz,
    created_at timestamptz NOT NULL,
    PRIMARY KEY (load_id, revision)
);

CREATE TABLE IF NOT EXISTS vida_core.load_source (
    source_id text NOT NULL,
    load_id text NOT NULL,
    revision integer NOT NULL,
    source_type text NOT NULL,
    source_reference text NOT NULL,
    dataset text,
    document text,
    page integer,
    url text,
    source_revision text,
    source_date date,
    confidence text NOT NULL,
    verification_status text NOT NULL,
    last_verified timestamptz,
    notes text,
    PRIMARY KEY (source_id, load_id, revision),
    FOREIGN KEY (load_id, revision) REFERENCES vida_core.load_catalog(load_id, revision) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS vida_core.load_parameter_provenance (
    load_id text NOT NULL,
    revision integer NOT NULL,
    parameter_name text NOT NULL,
    source_id text NOT NULL,
    raw_value text,
    normalized_value text,
    unit text,
    page integer,
    confidence text NOT NULL,
    verification_status text NOT NULL,
    PRIMARY KEY (load_id, revision, parameter_name, source_id),
    FOREIGN KEY (load_id, revision) REFERENCES vida_core.load_catalog(load_id, revision) ON DELETE CASCADE,
    FOREIGN KEY (source_id, load_id, revision) REFERENCES vida_core.load_source(source_id, load_id, revision) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS vida_core.load_profile_template (
    profile_id text NOT NULL,
    revision integer NOT NULL CHECK (revision >= 1),
    name text NOT NULL,
    sector text,
    profile_type text NOT NULL,
    resolution text NOT NULL,
    template_json jsonb NOT NULL,
    source_type text NOT NULL,
    source_reference text NOT NULL,
    confidence text NOT NULL,
    verification_status text NOT NULL,
    created_at timestamptz NOT NULL,
    PRIMARY KEY (profile_id, revision)
);

CREATE TABLE IF NOT EXISTS vida_core.load_schedule_template (
    schedule_id text NOT NULL,
    revision integer NOT NULL CHECK (revision >= 1),
    name text NOT NULL,
    schedule_json jsonb NOT NULL,
    source_type text NOT NULL,
    source_reference text NOT NULL,
    confidence text NOT NULL,
    verification_status text NOT NULL,
    created_at timestamptz NOT NULL,
    PRIMARY KEY (schedule_id, revision)
);

CREATE INDEX IF NOT EXISTS ix_load_catalog_sector ON vida_core.load_catalog(sector, category_norm, device_name_norm);
CREATE INDEX IF NOT EXISTS ix_load_catalog_identity ON vida_core.load_catalog(manufacturer_norm, model_norm);
CREATE INDEX IF NOT EXISTS ix_load_catalog_taxonomy ON vida_core.load_catalog(sector, category_norm, subcategory_norm, device_name_norm);
CREATE INDEX IF NOT EXISTS ix_load_catalog_power ON vida_core.load_catalog(typical_power_w, rated_power_w, sector, revision);
CREATE INDEX IF NOT EXISTS ix_load_catalog_status ON vida_core.load_catalog(catalog_status, verification_status, sector, revision);

-- Source: bill_intelligence.sql
CREATE TABLE IF NOT EXISTS vida_core.bill_schema_version (
    singleton_id integer PRIMARY KEY CHECK (singleton_id = 1),
    schema_version text NOT NULL,
    migration_version integer NOT NULL,
    updated_at timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS vida_core.bill_document (
    document_id text PRIMARY KEY,
    sha256 text NOT NULL UNIQUE,
    filename text NOT NULL,
    mime_type text NOT NULL,
    size_bytes bigint NOT NULL,
    page_count bigint,
    ingested_at timestamptz NOT NULL,
    storage_reference text,
    raw_extraction_json jsonb NOT NULL
);

CREATE TABLE IF NOT EXISTS vida_core.bill_record (
    bill_id text PRIMARY KEY,
    document_id text NOT NULL UNIQUE,
    account_key text,
    meter_id text,
    bill_identifier text,
    period_start date,
    period_end date,
    consumption_kwh double precision,
    total_amount double precision,
    currency text NOT NULL,
    verification_status text NOT NULL,
    confidence double precision NOT NULL,
    record_json jsonb NOT NULL,
    created_at timestamptz NOT NULL,
    FOREIGN KEY (document_id) REFERENCES vida_core.bill_document(document_id)
);

CREATE TABLE IF NOT EXISTS vida_core.bill_field_provenance (
    bill_id text NOT NULL,
    field_name text NOT NULL,
    raw_label text,
    raw_value text NOT NULL,
    normalized_value text,
    unit text,
    page integer NOT NULL,
    bounding_box_json jsonb,
    extraction_method text NOT NULL,
    source_text text,
    confidence double precision NOT NULL,
    verification_status text NOT NULL,
    needs_review boolean NOT NULL,
    PRIMARY KEY (bill_id, field_name),
    FOREIGN KEY (bill_id) REFERENCES vida_core.bill_record(bill_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS vida_core.bill_validation_issue (
    bill_id text NOT NULL,
    issue_index integer NOT NULL,
    code text NOT NULL,
    severity text NOT NULL,
    field_name text,
    message text NOT NULL,
    expected text,
    actual text,
    PRIMARY KEY (bill_id, issue_index),
    FOREIGN KEY (bill_id) REFERENCES vida_core.bill_record(bill_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS vida_core.bill_correction (
    correction_id text PRIMARY KEY,
    bill_id text NOT NULL,
    field_name text NOT NULL,
    original_value text,
    corrected_value text NOT NULL,
    corrected_by text NOT NULL,
    correction_timestamp timestamptz NOT NULL,
    extraction_method text NOT NULL,
    FOREIGN KEY (bill_id) REFERENCES vida_core.bill_record(bill_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS vida_core.consumption_history (
    bill_id text PRIMARY KEY,
    account_key text,
    period_start date NOT NULL,
    period_end date NOT NULL,
    billing_days integer NOT NULL,
    kwh double precision NOT NULL,
    peak_kwh double precision,
    mid_peak_kwh double precision,
    off_peak_kwh double precision,
    demand_kw double precision,
    cost double precision,
    currency text NOT NULL,
    kwh_per_day double precision NOT NULL,
    effective_blended_cost_per_kwh double precision,
    confidence double precision NOT NULL,
    FOREIGN KEY (bill_id) REFERENCES vida_core.bill_record(bill_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_bill_record_account_period ON vida_core.bill_record(account_key, period_start, period_end);
CREATE INDEX IF NOT EXISTS ix_bill_record_meter_period ON vida_core.bill_record(meter_id, period_start, period_end);

-- Source: integrations.sql
CREATE TABLE IF NOT EXISTS vida_core.integration_schema_version (
    singleton integer PRIMARY KEY CHECK (singleton = 1),
    schema_version text NOT NULL,
    migration_version integer NOT NULL,
    updated_at timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS vida_core.integration_request (
    request_id text PRIMARY KEY,
    source text NOT NULL CHECK (source IN ('SOLARSANJ','PARS_ENERGY')),
    source_request_id text NOT NULL,
    correlation_id text,
    status text NOT NULL CHECK ( status IN ('RECEIVED','VALIDATED','CONVERTED','INVALID') ),
    engineering_readiness text NOT NULL CHECK ( engineering_readiness IN ( 'READY_FOR_ENGINEERING','NEEDS_INFORMATION','INVALID' ) ),
    blockers_json jsonb NOT NULL DEFAULT '[]',
    received_at timestamptz NOT NULL,
    raw_payload_hash text NOT NULL,
    payload_hash text NOT NULL,
    canonical_payload_json jsonb NOT NULL,
    project_id text,
    converted_at timestamptz,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    UNIQUE(source, source_request_id)
);

CREATE TABLE IF NOT EXISTS vida_core.integration_project_draft (
    project_id text PRIMARY KEY,
    request_id text NOT NULL UNIQUE,
    source text NOT NULL,
    revision integer NOT NULL CHECK (revision >= 1),
    draft_json jsonb NOT NULL,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    FOREIGN KEY (request_id) REFERENCES vida_core.integration_request(request_id)
);

CREATE INDEX IF NOT EXISTS ix_integration_request_inbox ON vida_core.integration_request(source, status, received_at DESC);
CREATE INDEX IF NOT EXISTS ix_integration_request_correlation ON vida_core.integration_request(correlation_id);

-- Source: market_data.sql
CREATE TABLE IF NOT EXISTS vida_core.market_schema_version (
    singleton integer PRIMARY KEY CHECK (singleton = 1),
    schema_version text NOT NULL,
    migration_version integer NOT NULL,
    updated_at timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS vida_core.market_instrument (
    provider text NOT NULL,
    instrument_id text NOT NULL,
    provider_instrument_id text NOT NULL,
    symbol text NOT NULL,
    name text,
    market text,
    board text,
    instrument_type text,
    isin text,
    currency text NOT NULL,
    status text,
    source text NOT NULL,
    last_verified timestamptz NOT NULL,
    PRIMARY KEY (provider, provider_instrument_id)
);

CREATE TABLE IF NOT EXISTS vida_core.market_daily_snapshot (
    provider text NOT NULL,
    instrument text NOT NULL,
    symbol text NOT NULL,
    name text,
    trading_date date NOT NULL,
    open numeric(38,12),
    high numeric(38,12),
    low numeric(38,12),
    close numeric(38,12),
    last numeric(38,12),
    previous_close numeric(38,12),
    volume numeric(38,12),
    value numeric(38,12),
    trade_count bigint,
    best_bid numeric(38,12),
    best_ask numeric(38,12),
    upper_limit numeric(38,12),
    lower_limit numeric(38,12),
    market_status text,
    provider_timestamp timestamptz,
    retrieved_at timestamptz NOT NULL,
    source text NOT NULL,
    raw_reference text,
    snapshot_json jsonb NOT NULL DEFAULT '{}',
    payload_hash text NOT NULL,
    created_at timestamptz NOT NULL,
    PRIMARY KEY (provider, instrument, trading_date)
);

CREATE INDEX IF NOT EXISTS ix_market_instrument_symbol ON vida_core.market_instrument(provider, symbol);
CREATE INDEX IF NOT EXISTS ix_market_symbol_date_v2 ON vida_core.market_daily_snapshot(provider, symbol, trading_date DESC);
CREATE INDEX IF NOT EXISTS ix_market_date_v2 ON vida_core.market_daily_snapshot(provider, trading_date DESC);

REVOKE ALL ON ALL TABLES IN SCHEMA vida_core FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA vida_core FROM PUBLIC;
REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA vida_core FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA vida_api FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA vida_api FROM PUBLIC;
REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA vida_api FROM PUBLIC;

DO $vida_api_roles$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
    EXECUTE 'REVOKE ALL ON ALL TABLES IN SCHEMA vida_core FROM anon';
    EXECUTE 'REVOKE ALL ON ALL SEQUENCES IN SCHEMA vida_core FROM anon';
    EXECUTE 'REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA vida_core FROM anon';
    EXECUTE 'REVOKE ALL ON ALL TABLES IN SCHEMA vida_api FROM anon';
    EXECUTE 'REVOKE ALL ON ALL SEQUENCES IN SCHEMA vida_api FROM anon';
    EXECUTE 'REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA vida_api FROM anon';
  END IF;
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
    EXECUTE 'REVOKE ALL ON ALL TABLES IN SCHEMA vida_core FROM authenticated';
    EXECUTE 'REVOKE ALL ON ALL SEQUENCES IN SCHEMA vida_core FROM authenticated';
    EXECUTE 'REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA vida_core FROM authenticated';
    EXECUTE 'REVOKE ALL ON ALL TABLES IN SCHEMA vida_api FROM authenticated';
    EXECUTE 'REVOKE ALL ON ALL SEQUENCES IN SCHEMA vida_api FROM authenticated';
    EXECUTE 'REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA vida_api FROM authenticated';
  END IF;
END
$vida_api_roles$;

-- Migration filename immutability is enforced by app/postgres.py using the
-- SHA-256 of this generated SQL file. The source-bundle hash below records
-- exactly which SQLite schema sources produced this migration.
-- SQLite source bundle SHA-256: 53039813a44b7b78cc1ec5e845876f56a506365f4a1ea685743a3cb8df390ab2
