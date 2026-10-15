"""Local daily update/report orchestration. No production scheduler is started here."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from ..platform.market import MarketDailyReport, MarketDailyReportItem, MarketFetchResult
from . import market_storage


async def run_daily_update(provider, db_path: str | Path) -> dict:
    result: MarketFetchResult = await provider.fetch_daily_snapshots()
    if result.state != "LIVE":
        local = market_storage.store_status(db_path)
        tracked = int(local.get("instrument_count", 0))
        return {
            "state": result.state,
            "stored": {"inserted": 0, "idempotent": 0},
            "errors": result.errors,
            "warnings": result.warnings,
            "report": MarketDailyReport(
                provider=result.provider,
                trading_date=None,
                generated_at=datetime.now(timezone.utc),
                total_tracked=tracked,
                updated=0,
                failed=tracked,
                stale=tracked,
                items=[],
                warnings=[*result.warnings, *result.errors],
            ).model_dump(mode="json"),
        }
    mapper = getattr(provider, "instruments_from_snapshots", None)
    if callable(mapper):
        market_storage.upsert_instruments(db_path, mapper(result.snapshots))
    stored = market_storage.insert_many(db_path, result.snapshots)
    return {
        "state": "CURRENT",
        "stored": stored,
        "errors": [],
        "warnings": result.warnings,
        "report": build_report(result.snapshots).model_dump(mode="json"),
    }


def build_report(snapshots) -> MarketDailyReport:
    rows = []
    dates = {s.trading_date for s in snapshots}
    for snapshot in sorted(snapshots, key=lambda x: (x.symbol, x.instrument)):
        change = None
        change_percent = None
        reference = snapshot.previous_close
        price = snapshot.last if snapshot.last is not None else snapshot.close
        if price is not None and reference is not None:
            change = price - reference
            if reference != 0:
                change_percent = change / reference * 100
        rows.append(MarketDailyReportItem(
            instrument=snapshot.instrument, symbol=snapshot.symbol,
            name=snapshot.name, trading_date=snapshot.trading_date,
            close=snapshot.close, last=snapshot.last,
            absolute_change=change, percent_change=change_percent,
            high=snapshot.high, low=snapshot.low,
            volume=snapshot.volume, value=snapshot.value,
            data_status="CURRENT",
        ))
    market_statuses = {s.market_status for s in snapshots if s.market_status}
    return MarketDailyReport(
        provider="TSETMC",
        trading_date=next(iter(dates)) if len(dates) == 1 else None,
        generated_at=datetime.now(timezone.utc),
        market_status=(
            next(iter(market_statuses)) if len(market_statuses) == 1 else None
        ),
        total_tracked=len(rows),
        updated=len(rows),
        failed=0,
        stale=0,
        items=rows,
        warnings=(
            [] if len(dates) <= 1 else ["MULTIPLE_TRADING_DATES_IN_REPORT"]
        ),
    )
