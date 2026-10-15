from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import httpx
import pytest
from fastapi.testclient import TestClient

from app import market_api, security
from app.main import app
from app.platform.market import MarketFetchResult, MarketProviderStatus
from app.services import market_daily, market_storage
from app.services.tsetmc import (
    TSETMCProvider,
    instruments_from_snapshots,
    parse_public_payloads,
)


NOW = datetime(2026, 9, 30, 12, 0, tzinfo=timezone.utc)


def sample_snapshots(retrieved_at=NOW):
    trade = {
        "tradeTop": [{
            "insCode": "61227236005217790",
            "instrument": {
                "insCode": "61227236005217790",
                "lVal18AFC": "Monthly Base Load 14050801",
            },
            "dEven": 20260930,
            "priceFirst": 57000.0,
            "priceMax": 57100.0,
            "priceMin": 56800.0,
            "pClosing": 57000.0,
            "pDrCotVal": 57000.0,
            "priceYesterday": 56953.0,
            "qTotTran5J": 500.0,
            "qTotCap": 20520000000.0,
            "zTotTran": 1.0,
        }]
    }
    overview = {"powerOverview": {"marketStateTitle": "Open"}}
    buy = {
        "bestLimitsTop": [{
            "insCode": "61227236005217790",
            "powerInstrumentDate": {
                "insCode": "61227236005217790",
                "energySymbol": "DGP00PFBEXM050801",
            },
        }]
    }
    return parse_public_payloads(
        trade, overview, buy, {}, retrieved_at=retrieved_at
    )
def test_har_mapping_to_daily_snapshot():
    snapshots = sample_snapshots()
    assert len(snapshots) == 1
    row = snapshots[0]
    assert row.instrument == "61227236005217790"
    assert row.symbol == "DGP00PFBEXM050801"
    assert row.trading_date == date(2026, 9, 30)
    assert row.open == 57000
    assert row.high == 57100
    assert row.low == 56800
    assert row.close == 57000
    assert row.last == 57000
    assert row.previous_close == 56953
    assert row.volume == 500
    assert row.value == 20520000000
    assert row.trade_count == 1
    assert row.market_status == "Open"


def test_market_storage_is_append_only_and_retry_idempotent(tmp_path):
    db = tmp_path / "market.sqlite3"
    row = sample_snapshots()[0]
    assert market_storage.insert_snapshot(db, row) == "INSERTED"

    same_data_later = row.model_copy(
        update={"retrieved_at": NOW + timedelta(minutes=5)}
    )
    assert market_storage.insert_snapshot(db, same_data_later) == "IDEMPOTENT"

    changed = row.model_copy(update={"close": Decimal("58000")})
    with pytest.raises(ValueError, match="MARKET_SNAPSHOT_CONFLICT"):
        market_storage.insert_snapshot(db, changed)


def test_history_marks_missing_requested_day_stale(tmp_path):
    db = tmp_path / "market.sqlite3"
    row = sample_snapshots()[0]
    market_storage.insert_snapshot(db, row)
    current = market_storage.history(
        db, provider="TSETMC", instrument=row.instrument,
        requested_date=row.trading_date,
    )
    stale = market_storage.history(
        db, provider="TSETMC", instrument=row.instrument,
        requested_date=row.trading_date + timedelta(days=1),
    )
    assert current.state == "CURRENT"
    assert stale.state == "STALE"
    assert stale.latest_trading_date == row.trading_date
    assert "REQUESTED_TRADING_DATE_NOT_AVAILABLE" in stale.warnings
def test_daily_report_calculates_change_without_recommendation():
    report = market_daily.build_report(sample_snapshots())
    assert report.trading_date == date(2026, 9, 30)
    item = report.items[0]
    assert item.absolute_change == Decimal("47.0")
    assert item.percent_change == (
        Decimal("47") / Decimal("56953") * Decimal("100")
    )
    assert item.data_status == "CURRENT"
    assert report.total_tracked == 1
    assert report.updated == 1


class FailingProvider(TSETMCProvider):
    async def _get_json(self, client, path):
        raise httpx.ConnectError("pytest unavailable")


def test_provider_failure_is_explicit_and_not_stored(tmp_path):
    provider = FailingProvider(base_url="https://example.invalid")
    result = asyncio.run(provider.fetch_daily_snapshots())
    assert result.state == "PROVIDER_UNAVAILABLE"
    assert result.snapshots == []

    update = asyncio.run(market_daily.run_daily_update(
        provider, tmp_path / "market.sqlite3"
    ))
    assert update["state"] == "PROVIDER_UNAVAILABLE"
    assert update["stored"] == {"inserted": 0, "idempotent": 0}
    assert update["report"]["items"] == []
class FakeProvider:
    def instruments_from_snapshots(self, snapshots):
        return instruments_from_snapshots(snapshots)

    async def status(self):
        return MarketProviderStatus(
            provider="TSETMC",
            implementation_status="IMPLEMENTED",
            connection_state="LIVE",
            source="pytest",
            details="1 snapshot",
        )

    async def fetch_daily_snapshots(self):
        return MarketFetchResult(
            provider="TSETMC",
            state="LIVE",
            snapshots=sample_snapshots(),
            retrieved_at=NOW,
            source="pytest",
        )


def test_market_api_contract(monkeypatch, tmp_path):
    db = tmp_path / "market.sqlite3"
    cfg = replace(
        market_api.settings,
        market_db_path=str(db),
        api_token="market-test-token",
    )
    monkeypatch.setattr(market_api, "settings", cfg)
    monkeypatch.setattr(security, "settings", cfg)
    monkeypatch.setattr(market_api, "_provider", lambda: FakeProvider())
    client = TestClient(app)
    auth = {"authorization": "Bearer market-test-token"}

    unauthorized = client.post("/v1/market/refresh")
    assert unauthorized.status_code == 401

    update = client.post("/v1/market/refresh", headers=auth)
    assert update.status_code == 200
    assert update.json()["state"] == "CURRENT"
    assert update.json()["stored"]["inserted"] == 1

    status = client.get("/v1/market/status", headers=auth)
    assert status.status_code == 200
    assert status.json()["provider"]["connection_state"] == "LIVE"
    assert status.json()["scheduler"]["deployed"] is False

    instruments = client.get("/v1/market/instruments", headers=auth)
    assert instruments.status_code == 200
    assert instruments.json()["total"] == 1

    watchlist = client.get("/v1/market/watchlist", headers=auth)
    assert watchlist.status_code == 200
    assert watchlist.json()["mode"] == "PERSISTED_INSTRUMENTS"

    latest = client.get("/v1/market/latest", headers=auth)
    assert latest.status_code == 200
    assert latest.json()["as_of_trading_date"] == "2026-09-30"
    assert latest.json()["items"][0]["symbol"] == "DGP00PFBEXM050801"

    instrument = "61227236005217790"
    history = client.get(
        "/v1/market/history",
        params={"instrument": instrument, "requested_date": "2026-09-30"},
        headers=auth,
    )
    assert history.status_code == 200
    assert history.json()["state"] == "CURRENT"

    report = client.get("/v1/market/report/latest", headers=auth)
    assert report.status_code == 200
    assert report.json()["total_tracked"] == 1
    assert report.json()["items"][0]["data_status"] == "CURRENT"

    legacy = client.get(
        f"/v1/market/history/{instrument}",
        params={"requested_date": "2026-09-30"},
        headers=auth,
    )
    assert legacy.status_code == 200

def test_decimal_roundtrip_preserves_precision(tmp_path):
    db = tmp_path / "market-decimal.sqlite3"
    exact = Decimal("57000.123456789012345678")
    row = sample_snapshots()[0].model_copy(
        update={"close": exact, "last": exact}
    )
    assert market_storage.insert_snapshot(db, row) == "INSERTED"
    restored = market_storage.history(
        db,
        provider="TSETMC",
        instrument=row.instrument,
        requested_date=row.trading_date,
    )
    assert restored.items[0].close == exact
    assert restored.items[0].last == exact


def test_refresh_requires_configured_auth(monkeypatch, tmp_path):
    cfg = replace(
        market_api.settings,
        market_db_path=str(tmp_path / "market.sqlite3"),
        api_token="",
    )
    monkeypatch.setattr(market_api, "settings", cfg)
    monkeypatch.setattr(security, "settings", cfg)
    monkeypatch.setattr(market_api, "_provider", lambda: FakeProvider())
    client = TestClient(app)
    response = client.post("/v1/market/refresh")
    assert response.status_code == 503
    assert response.json()["detail"] == "MARKET_REFRESH_AUTH_NOT_CONFIGURED"
