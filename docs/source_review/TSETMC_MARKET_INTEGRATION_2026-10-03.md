# Stage E — TSETMC Market Integration

Date: 2026-10-03
Repository: `D:\vida-pvsolar`
Branch: `vida-v1.1.0-rc2-hardening`

## HAR Review

Source reviewed read-only:

`C:\Users\Technical1\Downloads\tsetmc.ir(2).har`

The HAR file itself was not copied into the repository.

Sanitization rule:

- no cookies
- no session identifiers
- no temporary tokens
- no browser fingerprints
- no personal identifiers
- no authentication headers persisted

Only public request/response structure needed for provider implementation was retained.
## Sanitized Public Endpoints

Observed host:

`cdn.tsetmc.com`

Observed data endpoints used by the adapter:

- `/api/ClosingPrice/GetTradeTop/EnergyPowerTrade/69/99`
- `/api/Energy/GetPowerOverview/69`
- `/api/BestLimits/GetBestLimitsTopPower/EnergyPowerBuy/69/4/0`
- `/api/BestLimits/GetBestLimitsTopPower/EnergyPowerSell/69/4/0`

Telemetry such as `SetClickRecord` was classified as non-market-data telemetry and is not used.

Public response fields mapped include:

- insCode
- dEven
- priceFirst
- priceMax / priceMin
- pClosing
- pDrCotVal
- priceYesterday
- qTotTran5J
- qTotCap
- zTotTran
- energySymbol
- marketStateTitle
## Architecture

```text
MarketDataProvider
↓
TSETMCProvider
↓
Validate / Normalize
↓
MarketInstrument + MarketSnapshot
↓
Append-only SQLite
↓
Latest / History / Daily Report
```

TSETMC-specific endpoint knowledge is isolated in `app/services/tsetmc.py`.

Finance/EPC code does not hard-code TSETMC endpoint details.

## Numeric Safety

Currency-sensitive and quantity values are represented as `Decimal`.

SQLite persistence stores those values as canonical TEXT, not REAL.

A canonical JSON snapshot is persisted for exact round-trip reconstruction.

Focused tests verify a value with extended decimal precision survives insert/read without binary-float loss.
## History and Stale Policy

Snapshot identity:

```text
provider + instrument + trading_date
```

Existing trading-day records are never silently overwritten.

Same semantic snapshot retry returns `IDEMPOTENT`.

Different data for the same identity returns `MARKET_SNAPSHOT_CONFLICT`.

If a requested trading day is unavailable:

- STALE is returned when an older snapshot exists
- PROVIDER_UNAVAILABLE is returned when no usable data exists

A provider failure does not relabel stored yesterday data as today's data.

## Daily Report

Per instrument:

- symbol / name
- close / last
- absolute_change
- percent_change
- high / low
- volume / value
- data_status

No investment recommendation, ranking, trading signal or order action is produced.
## API

Current routes:

- GET `/v1/market/status`
- GET `/v1/market/instruments`
- GET `/v1/market/watchlist`
- GET `/v1/market/latest`
- GET `/v1/market/history`
- GET `/v1/market/report/latest`
- POST `/v1/market/refresh`

Backward-compatible aliases remain:

- GET `/v1/market/providers/status`
- GET `/v1/market/history/{instrument}`
- POST `/v1/market/tsetmc/fetch`
- POST `/v1/market/tsetmc/update`

`refresh` and legacy `update` refuse to run when VIDA bearer auth is not configured.

When VIDA_API_TOKEN is configured, ordinary /v1 bearer middleware protects refresh/update.
## Scheduler Status

Configuration exists for future scheduling:

- MARKET_UPDATE_ENABLED
- MARKET_UPDATE_TIME
- MARKET_TIMEZONE
- MARKET_PROVIDER

Default timezone:

`Asia/Tehran`

No scheduler/cron/worker is started or deployed by this stage.

Capability therefore remains:

`market_daily_scheduler = FOUNDATION_ONLY`

## Focused Tests

Coverage includes:

- sanitized HAR field mapping
- Decimal-safe snapshot storage
- idempotent retry and conflict detection
- stale requested-date behavior
- daily report derived metrics
- provider failure handling
- provider-scoped instrument directory
- protected refresh
- instruments/watchlist/latest/history/report API contract
- exact high-precision Decimal round-trip
- missing refresh auth -> explicit 503

Focused result:

**8 passed, 0 failed, 1 known warning**
