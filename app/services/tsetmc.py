"""Public TSETMC energy-market adapter derived from a sanitized HAR review."""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation

import httpx

from ..platform.market import (
    MarketFetchResult,
    MarketInstrument,
    MarketProviderStatus,
    MarketSnapshot,
)

BASE_URL = "https://cdn.tsetmc.com"
PROVIDER_SOURCE = "TSETMC public energy endpoints observed in sanitized HAR review"
TRADE_PATH = "/api/ClosingPrice/GetTradeTop/EnergyPowerTrade/69/99"
OVERVIEW_PATH = "/api/Energy/GetPowerOverview/69"
BUY_LIMITS_PATH = "/api/BestLimits/GetBestLimitsTopPower/EnergyPowerBuy/69/4/0"
SELL_LIMITS_PATH = "/api/BestLimits/GetBestLimitsTopPower/EnergyPowerSell/69/4/0"


def _decimal(value) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError("TSETMC_NUMERIC_VALUE_INVALID") from None


def _int(value) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError("TSETMC_INTEGER_VALUE_INVALID") from None
def _date_from_deven(value) -> date:
    raw = str(int(value))
    if len(raw) != 8:
        raise ValueError("TSETMC_TRADING_DATE_INVALID")
    return datetime.strptime(raw, "%Y%m%d").date()


def _limit_maps(*payloads: dict) -> tuple[dict[str, str], dict[str, Decimal], dict[str, Decimal], dict[str, str]]:
    symbols: dict[str, str] = {}
    bids: dict[str, Decimal] = {}
    asks: dict[str, Decimal] = {}
    names: dict[str, str] = {}
    for payload in payloads:
        for row in payload.get("bestLimitsTop") or []:
            ins = str(row.get("insCode") or "").strip()
            info = row.get("powerInstrumentDate") or {}
            symbol = str(info.get("energySymbol") or "").strip()
            title = str(row.get("title") or info.get("title") or "").strip()
            if not ins:
                continue
            if symbol:
                symbols[ins] = symbol
            if title:
                names[ins] = title
            bid = _decimal(row.get("pMeDem"))
            ask = _decimal(row.get("pMeOf"))
            if bid is not None and bid > 0:
                bids[ins] = bid
            if ask is not None and ask > 0:
                asks[ins] = ask
    return symbols, bids, asks, names
def parse_public_payloads(
    trade_payload: dict,
    overview_payload: dict,
    buy_payload: dict | None = None,
    sell_payload: dict | None = None,
    *,
    retrieved_at: datetime | None = None,
) -> list[MarketSnapshot]:
    retrieved_at = retrieved_at or datetime.now(timezone.utc)
    symbols, bids, asks, limit_names = _limit_maps(
        buy_payload or {}, sell_payload or {}
    )
    overview = overview_payload.get("powerOverview") or {}
    market_status = overview.get("marketStateTitle")
    snapshots: list[MarketSnapshot] = []

    for row in trade_payload.get("tradeTop") or []:
        instrument_info = row.get("instrument") or {}
        instrument = str(
            row.get("insCode") or instrument_info.get("insCode") or ""
        ).strip()
        if not instrument:
            continue
        fallback_name = (
            str(instrument_info.get("lVal18AFC") or "").strip()
            or limit_names.get(instrument)
            or None
        )
        snapshots.append(MarketSnapshot(
            provider="TSETMC",
            instrument=instrument,
            symbol=symbols.get(instrument, instrument),
            name=fallback_name,
            trading_date=_date_from_deven(row.get("dEven")),
            open=_decimal(row.get("priceFirst")),
            high=_decimal(row.get("priceMax")),
            low=_decimal(row.get("priceMin")),
            close=_decimal(row.get("pClosing")),
            last=_decimal(row.get("pDrCotVal")),
            previous_close=_decimal(row.get("priceYesterday")),
            volume=_decimal(row.get("qTotTran5J")),
            value=_decimal(row.get("qTotCap")),
            trade_count=_int(row.get("zTotTran")),
            best_bid=bids.get(instrument),
            best_ask=asks.get(instrument),
            market_status=(
                str(market_status) if market_status is not None else None
            ),
            retrieved_at=retrieved_at,
            source=PROVIDER_SOURCE,
            raw_reference=TRADE_PATH,
        ))
    return snapshots


def instruments_from_snapshots(
    snapshots: list[MarketSnapshot],
    *,
    last_verified: datetime | None = None,
) -> list[MarketInstrument]:
    verified = last_verified or datetime.now(timezone.utc)
    result: list[MarketInstrument] = []
    for row in snapshots:
        result.append(MarketInstrument(
            provider="TSETMC",
            instrument_id=f"TSETMC:{row.instrument}",
            provider_instrument_id=row.instrument,
            symbol=row.symbol,
            name=row.name,
            market="TSETMC ENERGY",
            instrument_type="ENERGY_POWER",
            currency="IRR",
            status=row.market_status,
            source=row.source,
            last_verified=verified,
        ))
    return result
class TSETMCProvider:
    provider_name = "TSETMC"

    def __init__(
        self,
        *,
        base_url: str = BASE_URL,
        timeout_seconds: float = 25.0,
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    async def _get_json(
        self, client: httpx.AsyncClient, path: str
    ) -> dict:
        response = await client.get(path)
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError("TSETMC_RESPONSE_NOT_OBJECT")
        return payload

    async def fetch_daily_snapshots(self) -> MarketFetchResult:
        now = datetime.now(timezone.utc)
        try:
            async with httpx.AsyncClient(
                base_url=self.base_url,
                timeout=self.timeout_seconds,
                follow_redirects=True,
                headers={"Accept": "application/json"},
            ) as client:
                trade = await self._get_json(client, TRADE_PATH)
                overview = await self._get_json(client, OVERVIEW_PATH)
                buy = await self._get_json(client, BUY_LIMITS_PATH)
                sell = await self._get_json(client, SELL_LIMITS_PATH)
            snapshots = parse_public_payloads(
                trade, overview, buy, sell, retrieved_at=now
            )
            if not snapshots:
                return MarketFetchResult(
                    provider="TSETMC",
                    state="FETCH_FAILED",
                    retrieved_at=now,
                    source=PROVIDER_SOURCE,
                    errors=["TSETMC_EMPTY_TRADE_SNAPSHOT"],
                )
            return MarketFetchResult(
                provider="TSETMC",
                state="LIVE",
                snapshots=snapshots,
                retrieved_at=now,
                source=PROVIDER_SOURCE,
            )
        except httpx.HTTPError as exc:
            return MarketFetchResult(
                provider="TSETMC",
                state="PROVIDER_UNAVAILABLE",
                retrieved_at=now,
                source=PROVIDER_SOURCE,
                errors=[f"TSETMC_HTTP_ERROR:{type(exc).__name__}"],
            )
        except Exception as exc:
            return MarketFetchResult(
                provider="TSETMC",
                state="FETCH_FAILED",
                retrieved_at=now,
                source=PROVIDER_SOURCE,
                errors=[f"TSETMC_PARSE_ERROR:{type(exc).__name__}"],
            )

    def instruments_from_snapshots(
        self, snapshots: list[MarketSnapshot]
    ) -> list[MarketInstrument]:
        return instruments_from_snapshots(snapshots)

    async def status(self) -> MarketProviderStatus:
        result = await self.fetch_daily_snapshots()
        return MarketProviderStatus(
            provider="TSETMC",
            implementation_status="IMPLEMENTED",
            connection_state=(
                "LIVE" if result.state == "LIVE" else "UNAVAILABLE"
            ),
            source=PROVIDER_SOURCE,
            details=(
                result.errors[0]
                if result.errors
                else f"{len(result.snapshots)} snapshots"
            ),
        )
