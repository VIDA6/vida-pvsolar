"""Typed market-data contracts used by provider adapters and reporting."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal, Protocol

from pydantic import Field, model_validator

from .models import Model

Money = Annotated[Decimal, Field(ge=0)]
Quantity = Annotated[Decimal, Field(ge=0)]
NonNegativeInt = Annotated[int, Field(ge=0)]
MarketProviderName = Literal["TSETMC"]
MarketDataState = Literal[
    "LIVE", "CURRENT", "STALE", "FETCH_FAILED", "PROVIDER_UNAVAILABLE"
]


class MarketInstrument(Model):
    provider: MarketProviderName
    instrument_id: str = Field(min_length=1, max_length=128)
    provider_instrument_id: str = Field(min_length=1, max_length=128)
    symbol: str = Field(min_length=1, max_length=128)
    name: str | None = Field(default=None, max_length=512)
    market: str | None = Field(default=None, max_length=128)
    board: str | None = Field(default=None, max_length=128)
    instrument_type: str | None = Field(default=None, max_length=128)
    isin: str | None = Field(default=None, max_length=64)
    currency: str = Field(default="IRR", max_length=16)
    status: str | None = Field(default=None, max_length=128)
    source: str = Field(min_length=1, max_length=1024)
    last_verified: datetime


class MarketSnapshot(Model):
    provider: MarketProviderName
    instrument: str = Field(min_length=1, max_length=128)
    symbol: str = Field(min_length=1, max_length=128)
    name: str | None = Field(default=None, max_length=512)
    trading_date: date
    open: Money | None = None
    high: Money | None = None
    low: Money | None = None
    close: Money | None = None
    last: Money | None = None
    previous_close: Money | None = None
    volume: Quantity | None = None
    value: Money | None = None
    trade_count: NonNegativeInt | None = None
    best_bid: Money | None = None
    best_ask: Money | None = None
    upper_limit: Money | None = None
    lower_limit: Money | None = None
    market_status: str | None = Field(default=None, max_length=128)
    provider_timestamp: datetime | None = None
    retrieved_at: datetime
    source: str = Field(min_length=1, max_length=1024)
    raw_reference: str | None = Field(default=None, max_length=512)

    @model_validator(mode="after")
    def ranges(self):
        if self.low is not None and self.high is not None and self.low > self.high:
            raise ValueError("Market low cannot exceed high")
        return self


class MarketFetchResult(Model):
    provider: MarketProviderName
    state: MarketDataState
    snapshots: list[MarketSnapshot] = Field(default_factory=list, max_length=100000)
    retrieved_at: datetime
    source: str
    errors: list[str] = Field(default_factory=list, max_length=100)
    warnings: list[str] = Field(default_factory=list, max_length=100)


class MarketDailyReportItem(Model):
    instrument: str
    symbol: str
    name: str | None = None
    trading_date: date
    close: Money | None = None
    last: Money | None = None
    absolute_change: Decimal | None = None
    percent_change: Decimal | None = None
    high: Money | None = None
    low: Money | None = None
    volume: Quantity | None = None
    value: Money | None = None
    data_status: MarketDataState


class MarketDailyReport(Model):
    provider: MarketProviderName
    trading_date: date | None
    generated_at: datetime
    market_status: str | None = None
    total_tracked: NonNegativeInt = 0
    updated: NonNegativeInt = 0
    failed: NonNegativeInt = 0
    stale: NonNegativeInt = 0
    items: list[MarketDailyReportItem]
    warnings: list[str] = Field(default_factory=list)


class MarketHistory(Model):
    provider: MarketProviderName
    instrument: str
    items: list[MarketSnapshot]
    state: MarketDataState
    requested_date: date | None = None
    latest_trading_date: date | None = None
    warnings: list[str] = Field(default_factory=list)


class MarketProviderStatus(Model):
    provider: MarketProviderName
    implementation_status: Literal["IMPLEMENTED", "FOUNDATION_ONLY", "NOT_IMPLEMENTED"]
    connection_state: Literal["UNKNOWN", "LIVE", "UNAVAILABLE"]
    source: str
    details: str | None = None


class MarketDataProvider(Protocol):
    provider_name: MarketProviderName

    async def fetch_daily_snapshots(self) -> MarketFetchResult:
        ...
