"""Append-only SQLite persistence for daily market snapshots."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path

from ..platform.market import MarketHistory, MarketInstrument, MarketSnapshot
from .sqlite_common import connect as _connect

_SCHEMA_VERSION = "2.0"
_MIGRATION_VERSION = 2


_DECIMAL_FIELDS = (
    "open", "high", "low", "close", "last", "previous_close",
    "volume", "value", "best_bid", "best_ask", "upper_limit", "lower_limit",
)


def _decimal_text(value):
    return None if value is None else format(value, "f")


def initialize_store(db_path: str | Path) -> None:
    schema_path = Path(__file__).resolve().parents[1] / "sql" / "market_data.sql"
    now = datetime.now(timezone.utc).isoformat()
    with _connect(db_path) as con:
        existing = con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='market_daily_snapshot'"
        ).fetchone()
        if existing:
            columns = {
                row["name"]: str(row["type"]).upper()
                for row in con.execute("PRAGMA table_info(market_daily_snapshot)")
            }
            if columns.get("open") != "TEXT":
                legacy = con.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='market_daily_snapshot_legacy_v1'"
                ).fetchone()
                if legacy is None:
                    con.execute(
                        "ALTER TABLE market_daily_snapshot RENAME TO market_daily_snapshot_legacy_v1"
                    )
        con.executescript(schema_path.read_text(encoding="utf-8"))
        legacy = con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='market_daily_snapshot_legacy_v1'"
        ).fetchone()
        if legacy:
            con.execute(
                """INSERT OR IGNORE INTO market_daily_snapshot (
                    provider,instrument,symbol,name,trading_date,open,high,low,close,last,
                    previous_close,volume,value,trade_count,best_bid,best_ask,upper_limit,
                    lower_limit,market_status,provider_timestamp,retrieved_at,source,
                    raw_reference,snapshot_json,payload_hash,created_at
                )
                SELECT provider,instrument,symbol,name,trading_date,
                    CAST(open AS TEXT),CAST(high AS TEXT),CAST(low AS TEXT),
                    CAST(close AS TEXT),CAST(last AS TEXT),CAST(previous_close AS TEXT),
                    CAST(volume AS TEXT),CAST(value AS TEXT),trade_count,
                    CAST(best_bid AS TEXT),CAST(best_ask AS TEXT),
                    CAST(upper_limit AS TEXT),CAST(lower_limit AS TEXT),
                    market_status,provider_timestamp,retrieved_at,source,
                    raw_reference,snapshot_json,payload_hash,created_at
                FROM market_daily_snapshot_legacy_v1"""
            )
        con.execute(
            """INSERT INTO market_schema_version
               (singleton,schema_version,migration_version,updated_at)
               VALUES (1,?,?,?)
               ON CONFLICT(singleton) DO UPDATE SET
                 schema_version=excluded.schema_version,
                 migration_version=excluded.migration_version,
                 updated_at=excluded.updated_at""",
            (_SCHEMA_VERSION, _MIGRATION_VERSION, now),
        )


def _payload(snapshot: MarketSnapshot) -> str:
    data = snapshot.model_dump(mode="json")
    data.pop("retrieved_at", None)
    return json.dumps(
        data,
        ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    )


def _hash(snapshot: MarketSnapshot) -> str:
    return hashlib.sha256(_payload(snapshot).encode("utf-8")).hexdigest()


def insert_snapshot(db_path: str | Path, snapshot: MarketSnapshot) -> str:
    initialize_store(db_path)
    digest = _hash(snapshot)
    now = datetime.now(timezone.utc).isoformat()
    with _connect(db_path) as con:
        existing = con.execute(
            """SELECT payload_hash FROM market_daily_snapshot
               WHERE provider=? AND instrument=? AND trading_date=?""",
            (snapshot.provider, snapshot.instrument, snapshot.trading_date.isoformat()),
        ).fetchone()
        if existing:
            if existing["payload_hash"] == digest:
                return "IDEMPOTENT"
            raise ValueError("MARKET_SNAPSHOT_CONFLICT")
        canonical = snapshot.model_dump(mode="json")
        con.execute(
            """INSERT INTO market_daily_snapshot (
                provider,instrument,symbol,name,trading_date,open,high,low,close,last,
                previous_close,volume,value,trade_count,best_bid,best_ask,upper_limit,
                lower_limit,market_status,provider_timestamp,retrieved_at,source,
                raw_reference,snapshot_json,payload_hash,created_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                snapshot.provider, snapshot.instrument, snapshot.symbol, snapshot.name,
                snapshot.trading_date.isoformat(),
                _decimal_text(snapshot.open), _decimal_text(snapshot.high),
                _decimal_text(snapshot.low), _decimal_text(snapshot.close),
                _decimal_text(snapshot.last), _decimal_text(snapshot.previous_close),
                _decimal_text(snapshot.volume), _decimal_text(snapshot.value),
                snapshot.trade_count, _decimal_text(snapshot.best_bid),
                _decimal_text(snapshot.best_ask), _decimal_text(snapshot.upper_limit),
                _decimal_text(snapshot.lower_limit), snapshot.market_status,
                snapshot.provider_timestamp.isoformat() if snapshot.provider_timestamp else None,
                snapshot.retrieved_at.isoformat(), snapshot.source,
                snapshot.raw_reference,
                json.dumps(canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
                digest, now,
            ),
        )
    return "INSERTED"
def insert_many(db_path: str | Path, snapshots: list[MarketSnapshot]) -> dict:
    inserted = idempotent = 0
    for snapshot in snapshots:
        state = insert_snapshot(db_path, snapshot)
        inserted += state == "INSERTED"
        idempotent += state == "IDEMPOTENT"
    return {"inserted": inserted, "idempotent": idempotent}


def _row_to_snapshot(row: sqlite3.Row) -> MarketSnapshot:
    raw = row["snapshot_json"]
    if raw and raw != "{}":
        return MarketSnapshot.model_validate(json.loads(raw))
    return MarketSnapshot(
        provider=row["provider"], instrument=row["instrument"], symbol=row["symbol"],
        name=row["name"], trading_date=date.fromisoformat(row["trading_date"]),
        open=row["open"], high=row["high"], low=row["low"], close=row["close"],
        last=row["last"], previous_close=row["previous_close"],
        volume=row["volume"], value=row["value"], trade_count=row["trade_count"],
        best_bid=row["best_bid"], best_ask=row["best_ask"],
        upper_limit=row["upper_limit"], lower_limit=row["lower_limit"],
        market_status=row["market_status"],
        provider_timestamp=(
            datetime.fromisoformat(row["provider_timestamp"])
            if row["provider_timestamp"] else None
        ),
        retrieved_at=datetime.fromisoformat(row["retrieved_at"]),
        source=row["source"], raw_reference=row["raw_reference"],
    )


def history(
    db_path: str | Path,
    *,
    provider: str,
    instrument: str,
    requested_date: date | None = None,
    limit: int = 365,
) -> MarketHistory:
    path = Path(db_path)
    if not path.exists():
        return MarketHistory(
            provider=provider, instrument=instrument, items=[],
            state="PROVIDER_UNAVAILABLE", requested_date=requested_date,
            warnings=["MARKET_STORE_EMPTY"],
        )
    with _connect(path) as con:
        rows = con.execute(
            """SELECT * FROM market_daily_snapshot
               WHERE provider=? AND instrument=?
               ORDER BY trading_date DESC LIMIT ?""",
            (provider, instrument, limit),
        ).fetchall()
    items = [_row_to_snapshot(row) for row in rows]
    latest = items[0].trading_date if items else None
    state = "CURRENT"
    warnings: list[str] = []
    if requested_date is not None and latest != requested_date:
        state = "STALE" if latest is not None and latest < requested_date else "PROVIDER_UNAVAILABLE"
        warnings.append("REQUESTED_TRADING_DATE_NOT_AVAILABLE")
    return MarketHistory(
        provider=provider, instrument=instrument, items=items,
        state=state, requested_date=requested_date,
        latest_trading_date=latest, warnings=warnings,
    )


def upsert_instruments(
    db_path: str | Path, instruments: list[MarketInstrument]
) -> int:
    initialize_store(db_path)
    if not instruments:
        return 0
    with _connect(db_path) as con:
        for item in instruments:
            con.execute(
                """INSERT INTO market_instrument (
                    provider,instrument_id,provider_instrument_id,symbol,name,
                    market,board,instrument_type,isin,currency,status,source,last_verified
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(provider,provider_instrument_id) DO UPDATE SET
                    instrument_id=excluded.instrument_id,
                    symbol=excluded.symbol,name=excluded.name,
                    market=excluded.market,board=excluded.board,
                    instrument_type=excluded.instrument_type,isin=excluded.isin,
                    currency=excluded.currency,status=excluded.status,
                    source=excluded.source,last_verified=excluded.last_verified""",
                (
                    item.provider, item.instrument_id, item.provider_instrument_id,
                    item.symbol, item.name, item.market, item.board,
                    item.instrument_type, item.isin, item.currency, item.status,
                    item.source, item.last_verified.isoformat(),
                ),
            )
    return len(instruments)


def list_instruments(
    db_path: str | Path,
    *,
    provider: str = "TSETMC",
    query: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> dict:
    if limit < 1 or limit > 500 or offset < 0:
        raise ValueError("INVALID_MARKET_PAGINATION")
    path = Path(db_path)
    if not path.exists():
        return {
            "items": [], "total": 0, "limit": limit,
            "offset": offset, "has_more": False,
        }
    clauses = ["provider=?"]
    params: list[object] = [provider]
    if query:
        needle = (
            "%"
            + query.casefold().replace("^", "^^").replace("%", "^%").replace("_", "^_")
            + "%"
        )
        clauses.append(
            "(lower(symbol) LIKE ? ESCAPE '^' OR "
            "lower(coalesce(name,'')) LIKE ? ESCAPE '^' OR "
            "lower(provider_instrument_id) LIKE ? ESCAPE '^')"
        )
        params.extend([needle, needle, needle])
    where = " AND ".join(clauses)
    with _connect(path) as con:
        total = con.execute(
            "SELECT COUNT(*) FROM market_instrument WHERE " + where,
            params,
        ).fetchone()[0]
        rows = con.execute(
            "SELECT * FROM market_instrument WHERE "
            + where
            + " ORDER BY symbol ASC, provider_instrument_id ASC LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
    items = [
        MarketInstrument(
            provider=row["provider"],
            instrument_id=row["instrument_id"],
            provider_instrument_id=row["provider_instrument_id"],
            symbol=row["symbol"],
            name=row["name"],
            market=row["market"],
            board=row["board"],
            instrument_type=row["instrument_type"],
            isin=row["isin"],
            currency=row["currency"],
            status=row["status"],
            source=row["source"],
            last_verified=datetime.fromisoformat(row["last_verified"]),
        ).model_dump(mode="json")
        for row in rows
    ]
    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(items) < total,
    }


def latest_snapshots(
    db_path: str | Path,
    *,
    provider: str = "TSETMC",
    instrument: str | None = None,
    limit: int = 1000,
) -> list[MarketSnapshot]:
    if limit < 1 or limit > 5000:
        raise ValueError("INVALID_MARKET_LIMIT")
    path = Path(db_path)
    if not path.exists():
        return []
    params: list[object] = [provider]
    instrument_clause = ""
    if instrument:
        instrument_clause = " AND s.instrument=?"
        params.append(instrument)
    with _connect(path) as con:
        rows = con.execute(
            """SELECT s.* FROM market_daily_snapshot s
               WHERE s.provider=?"""
            + instrument_clause
            + """ AND s.trading_date=(
                    SELECT MAX(s2.trading_date)
                    FROM market_daily_snapshot s2
                    WHERE s2.provider=s.provider
                      AND s2.instrument=s.instrument
               )
               ORDER BY s.symbol ASC, s.instrument ASC LIMIT ?""",
            [*params, limit],
        ).fetchall()
    return [_row_to_snapshot(row) for row in rows]


def store_status(db_path: str | Path) -> dict:
    path = Path(db_path)
    if not path.exists():
        return {
            "state": "EMPTY",
            "schema_version": _SCHEMA_VERSION,
            "migration_version": _MIGRATION_VERSION,
            "instrument_count": 0,
            "snapshot_count": 0,
            "latest_trading_date": None,
        }
    with _connect(path) as con:
        version = con.execute(
            """SELECT schema_version,migration_version
               FROM market_schema_version WHERE singleton=1"""
        ).fetchone()
        instruments = con.execute(
            "SELECT COUNT(*) FROM market_instrument"
        ).fetchone()[0]
        snapshots = con.execute(
            "SELECT COUNT(*) FROM market_daily_snapshot"
        ).fetchone()[0]
        latest = con.execute(
            "SELECT MAX(trading_date) FROM market_daily_snapshot"
        ).fetchone()[0]
    return {
        "state": "READY",
        "schema_version": version["schema_version"] if version else _SCHEMA_VERSION,
        "migration_version": (
            version["migration_version"] if version else _MIGRATION_VERSION
        ),
        "instrument_count": instruments,
        "snapshot_count": snapshots,
        "latest_trading_date": latest,
    }


def postgres_backend():
    """Return the real opt-in PostgreSQL gateway; does not switch SQLite APIs.

    Use only after selecting the PostgreSQL backend in an isolated test
    environment. Full domain API parity is tracked separately.
    """
    from .engineering_postgres_repository import EngineeringRepository

    return EngineeringRepository("market")
