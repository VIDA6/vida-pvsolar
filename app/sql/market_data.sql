PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS market_schema_version (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    schema_version TEXT NOT NULL,
    migration_version INTEGER NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS market_instrument (
    provider TEXT NOT NULL,
    instrument_id TEXT NOT NULL,
    provider_instrument_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    name TEXT,
    market TEXT,
    board TEXT,
    instrument_type TEXT,
    isin TEXT,
    currency TEXT NOT NULL,
    status TEXT,
    source TEXT NOT NULL,
    last_verified TEXT NOT NULL,
    PRIMARY KEY (provider, provider_instrument_id)
);
CREATE INDEX IF NOT EXISTS ix_market_instrument_symbol
ON market_instrument(provider, symbol);

CREATE TABLE IF NOT EXISTS market_daily_snapshot (
    provider TEXT NOT NULL,
    instrument TEXT NOT NULL,
    symbol TEXT NOT NULL,
    name TEXT,
    trading_date TEXT NOT NULL,
    open TEXT,
    high TEXT,
    low TEXT,
    close TEXT,
    last TEXT,
    previous_close TEXT,
    volume TEXT,
    value TEXT,
    trade_count INTEGER,
    best_bid TEXT,
    best_ask TEXT,
    upper_limit TEXT,
    lower_limit TEXT,
    market_status TEXT,
    provider_timestamp TEXT,
    retrieved_at TEXT NOT NULL,
    source TEXT NOT NULL,
    raw_reference TEXT,
    snapshot_json TEXT NOT NULL DEFAULT '{}',
    payload_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (provider, instrument, trading_date)
);

CREATE INDEX IF NOT EXISTS ix_market_symbol_date_v2
ON market_daily_snapshot(provider, symbol, trading_date DESC);

CREATE INDEX IF NOT EXISTS ix_market_date_v2
ON market_daily_snapshot(provider, trading_date DESC);
