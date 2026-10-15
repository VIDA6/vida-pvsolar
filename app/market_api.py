"""Market-data API. No scheduler or trading action is exposed."""
from __future__ import annotations

from datetime import date, datetime, timezone

from fastapi import APIRouter, HTTPException, Query

from .config import settings
from .platform.market import MarketDailyReport
from .services import market_daily, market_storage
from .services.tsetmc import TSETMCProvider

router = APIRouter(prefix="/v1/market", tags=["market"])


def _provider() -> TSETMCProvider:
    return TSETMCProvider(
        base_url=settings.tsetmc_base_url,
        timeout_seconds=settings.http_timeout_seconds,
    )


def _refresh_guard() -> None:
    if not settings.api_token:
        raise HTTPException(
            status_code=503,
            detail="MARKET_REFRESH_AUTH_NOT_CONFIGURED",
        )
@router.get("/status")
async def market_status():
    provider = await _provider().status()
    return {
        "provider": provider.model_dump(mode="json"),
        "store": market_storage.store_status(settings.market_db_path),
        "scheduler": {
            "configured_enabled": settings.market_update_enabled,
            "configured_time": settings.market_update_time or None,
            "timezone": settings.market_timezone,
            "provider": settings.market_provider,
            "deployed": False,
        },
    }


@router.get("/providers/status")
async def provider_status():
    return (await _provider().status()).model_dump(mode="json")


@router.get("/instruments")
def market_instruments(
    q: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    return market_storage.list_instruments(
        settings.market_db_path,
        provider="TSETMC",
        query=q,
        limit=limit,
        offset=offset,
    )
@router.get("/watchlist")
def market_watchlist(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    result = market_storage.list_instruments(
        settings.market_db_path,
        provider="TSETMC",
        limit=limit,
        offset=offset,
    )
    return {"mode": "PERSISTED_INSTRUMENTS", **result}


@router.get("/latest")
def market_latest(
    instrument: str | None = None,
    limit: int = Query(default=1000, ge=1, le=5000),
):
    items = market_storage.latest_snapshots(
        settings.market_db_path,
        provider="TSETMC",
        instrument=instrument,
        limit=limit,
    )
    dates = sorted({x.trading_date for x in items})
    return {
        "provider": "TSETMC",
        "state": "CURRENT" if items else "PROVIDER_UNAVAILABLE",
        "as_of_trading_date": dates[-1].isoformat() if dates else None,
        "items": [x.model_dump(mode="json") for x in items],
    }
@router.get("/history")
def market_history_query(
    instrument: str,
    requested_date: date | None = None,
    limit: int = Query(default=365, ge=1, le=5000),
):
    return market_storage.history(
        settings.market_db_path,
        provider="TSETMC",
        instrument=instrument,
        requested_date=requested_date,
        limit=limit,
    ).model_dump(mode="json")


@router.get("/history/{instrument}")
def market_history_legacy(
    instrument: str,
    requested_date: date | None = None,
    limit: int = Query(default=365, ge=1, le=5000),
):
    return market_history_query(
        instrument=instrument,
        requested_date=requested_date,
        limit=limit,
    )


@router.get("/report/latest")
def market_report_latest():
    items = market_storage.latest_snapshots(
        settings.market_db_path,
        provider="TSETMC",
        limit=5000,
    )
    if not items:
        return MarketDailyReport(
            provider="TSETMC",
            trading_date=None,
            generated_at=datetime.now(timezone.utc),
            items=[],
            warnings=["MARKET_STORE_EMPTY"],
        ).model_dump(mode="json")
    return market_daily.build_report(items).model_dump(mode="json")
@router.post("/refresh")
async def market_refresh():
    _refresh_guard()
    try:
        return await market_daily.run_daily_update(
            _provider(), settings.market_db_path
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None


@router.post("/tsetmc/fetch")
async def tsetmc_fetch():
    return (await _provider().fetch_daily_snapshots()).model_dump(mode="json")


@router.post("/tsetmc/update")
async def tsetmc_update():
    return await market_refresh()
