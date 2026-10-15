# Stage E — TSETMC Market Data

Date: 2026-10-03
Repository: `D:\vida-pvsolar`

## HAR Review

Located read-only source:

`C:\Users\Technical1\Downloads\tsetmc.ir(2).har`

The HAR itself was not copied into the repository.

Sanitization rule:

- do not copy cookies
- do not copy session tokens
- do not copy temporary authentication
- do not copy browser fingerprints or personal identifiers
Observed public host:

`cdn.tsetmc.com`

Observed data endpoints used by the adapter:

- `GET /api/ClosingPrice/GetTradeTop/EnergyPowerTrade/69/99`
- `GET /api/Energy/GetPowerOverview/69`
- `GET /api/BestLimits/GetBestLimitsTopPower/EnergyPowerBuy/69/4/0`
- `GET /api/BestLimits/GetBestLimitsTopPower/EnergyPowerSell/69/4/0`

Telemetry endpoint `/api/StaticData/SetClickRecord` was classified as telemetry and excluded.
## Daily Snapshot Mapping

Canonical fields:

- instrument <- `insCode`
- symbol <- `powerInstrumentDate.energySymbol` when available
- trading_date <- `dEven`
- open <- `priceFirst`
- high <- `priceMax`
- low <- `priceMin`
- close <- `pClosing`
- last <- `pDrCotVal`
- previous_close <- `priceYesterday`
- volume <- `qTotTran5J`
- value <- `qTotCap`
- trade_count <- `zTotTran`
- market_status <- `powerOverview.marketStateTitle`

Raw endpoint reference is preserved, not browser/session metadata.
## Storage / Failure Policy

Separate local SQLite:

`data/market_data.sqlite3`

Unique key:

`provider + instrument + trading_date`

Existing snapshots are never silently overwritten.

Same market values fetched later are idempotent even when `retrieved_at` differs.

Conflicting values for the same provider/instrument/day raise:

`MARKET_SNAPSHOT_CONFLICT`

Failure states:

- STALE
- FETCH_FAILED
- PROVIDER_UNAVAILABLE

A previous trading day is never relabeled as the requested/current day.
## Daily Update / Report

Local orchestration:

```text
Fetch
↓
Validate
↓
Store snapshot
↓
Build daily report
```

Report fields include symbol/name/close/last/change/change %/high/low/volume/value/status.

No investment recommendation is produced.

No production scheduler is deployed.
## Runtime Verification

Focused tests:

**6 passed, 0 failed, 1 known warning**

Live read-only smoke on 2026-10-03:

- provider state: LIVE
- snapshots: 2
- trading date: 2026-10-03
- symbols observed:
  - DGP00PFBEXW050718
  - DGP00PFBEXM050801

No snapshot was persisted during the live smoke.
