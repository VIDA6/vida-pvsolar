"""SQLite persistence for the VIDA AI panel.

The database is separate from the engineering catalogs, MCP session store, and
the existing integration database. Schema creation is additive.
"""
from __future__ import annotations

import logging
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import settings
from .errors import PanelError

_guard = threading.Lock()
_ready: set[str] = set()
_resolved_paths: dict[str, Path] = {}
_log = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    display_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('user', 'admin')),
    google_sub TEXT UNIQUE,
    email_verified INTEGER NOT NULL DEFAULT 0,
    theme TEXT NOT NULL DEFAULT 'system' CHECK(theme IN ('system', 'light', 'dark')),
    disabled INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS email_codes (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL,
    code_hash TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL,
    consumed_at TEXT,
    created_at TEXT NOT NULL,
    request_ip TEXT
);

CREATE TABLE IF NOT EXISTS sessions (
    id_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    csrf_token TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    absolute_expires_at TEXT NOT NULL,
    revoked_at TEXT,
    user_agent TEXT
);

CREATE TABLE IF NOT EXISTS oauth_states (
    state_hash TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    consumed_at TEXT
);

CREATE TABLE IF NOT EXISTS rate_hits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bucket TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS security_events (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    event TEXT NOT NULL,
    outcome TEXT NOT NULL,
    actor_user_id TEXT,
    ip TEXT,
    detail TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    location_note TEXT NOT NULL DEFAULT '',
    external_source TEXT,
    external_project_id TEXT,
    external_snapshot_json TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    archived INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    project_id TEXT REFERENCES projects(id),
    title TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES conversations(id),
    user_id TEXT NOT NULL REFERENCES users(id),
    role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    tool_key TEXT,
    analysis_id TEXT,
    meta_json TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chat_turn_receipts (
    user_id TEXT NOT NULL,
    conversation_id TEXT NOT NULL,
    client_turn_id TEXT NOT NULL,
    response_json TEXT,
    created_at TEXT NOT NULL,
    PRIMARY KEY (user_id, conversation_id, client_turn_id)
);

CREATE TABLE IF NOT EXISTS analyses (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    project_id TEXT REFERENCES projects(id),
    conversation_id TEXT REFERENCES conversations(id),
    tool_key TEXT NOT NULL,
    inputs_json TEXT NOT NULL,
    result_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    stale INTEGER NOT NULL DEFAULT 0,
    basis_json TEXT
);

CREATE TABLE IF NOT EXISTS plan_settings (
    plan_key TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    name_fa TEXT NOT NULL,
    price_eur TEXT NOT NULL,
    price_usd TEXT,
    price_irr INTEGER,
    duration_days INTEGER,
    quota_limit INTEGER NOT NULL CHECK(quota_limit >= 0),
    fair_use_note TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS subscriptions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    plan_key TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('active', 'expired', 'cancelled', 'superseded')),
    activated_at TEXT,
    expires_at TEXT,
    quota_used INTEGER NOT NULL DEFAULT 0,
    quota_period_start TEXT,
    quota_period_end TEXT,
    source TEXT NOT NULL CHECK(source IN ('payment', 'trial', 'admin')),
    payment_id TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS transactions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    plan_key TEXT NOT NULL,
    gateway TEXT NOT NULL CHECK(gateway IN ('zarinpal', 'yekpay')),
    amount_minor INTEGER NOT NULL,
    currency TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN (
        'pending', 'failed', 'verified_live', 'verified_sandbox'
    )),
    settlement_mode TEXT NOT NULL CHECK(settlement_mode IN ('live', 'sandbox', 'disabled')),
    authority TEXT,
    gateway_ref TEXT,
    idempotency_key TEXT NOT NULL UNIQUE,
    subscription_id TEXT,
    billing_json TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    verified_at TEXT,
    failure_reason TEXT
);

CREATE TABLE IF NOT EXISTS connector_requests (
    id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    external_subject TEXT NOT NULL,
    external_project_id TEXT NOT NULL,
    vida_user_email TEXT,
    vida_user_id TEXT,
    status TEXT NOT NULL CHECK(status IN ('pending', 'approved', 'rejected', 'revoked')),
    payload_json TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS connector_grants (
    id TEXT PRIMARY KEY,
    request_id TEXT NOT NULL REFERENCES connector_requests(id),
    user_id TEXT NOT NULL REFERENCES users(id),
    project_id TEXT NOT NULL REFERENCES projects(id),
    status TEXT NOT NULL CHECK(status IN ('active', 'revoked')),
    created_at TEXT NOT NULL,
    revoked_at TEXT
);

CREATE TABLE IF NOT EXISTS usage_events (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    tool_key TEXT NOT NULL,
    quota_charged INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    subscription_id TEXT
);

CREATE TABLE IF NOT EXISTS assistant_files (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    filename TEXT NOT NULL,
    media_type TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    payload BLOB NOT NULL,
    extraction_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    conversation_id TEXT
);

CREATE TABLE IF NOT EXISTS solarsanj_project_transfers (
    user_id TEXT NOT NULL REFERENCES users(id),
    transfer_id TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    project_id TEXT NOT NULL,
    conversation_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (user_id, transfer_id),
    UNIQUE (user_id, content_hash)
);

CREATE TABLE IF NOT EXISTS project_visualizations (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    project_id TEXT NOT NULL REFERENCES projects(id),
    content_hash TEXT NOT NULL,
    source_hash TEXT NOT NULL,
    inputs_json TEXT NOT NULL,
    result_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(user_id,project_id,content_hash)
);

CREATE TABLE IF NOT EXISTS project_records (
    project_id TEXT PRIMARY KEY REFERENCES projects(id),
    user_id TEXT NOT NULL REFERENCES users(id),
    revision INTEGER NOT NULL,
    document_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS project_record_revisions (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id),
    user_id TEXT NOT NULL REFERENCES users(id),
    revision INTEGER NOT NULL,
    document_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (project_id, revision)
);

CREATE INDEX IF NOT EXISTS idx_codes_email ON email_codes(email, created_at);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_projects_user ON projects(user_id, updated_at);
CREATE INDEX IF NOT EXISTS idx_analyses_user ON analyses(user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_subscriptions_user ON subscriptions(user_id, status);
CREATE INDEX IF NOT EXISTS idx_assistant_files_user ON assistant_files(user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_transactions_user ON transactions(user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_rate_hits ON rate_hits(bucket, created_at);
CREATE UNIQUE INDEX IF NOT EXISTS idx_tx_authority
    ON transactions(gateway, authority) WHERE authority IS NOT NULL;
"""


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(moment: datetime | None = None) -> str:
    value = moment or utcnow()
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat(timespec="seconds")


def parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value)


def add_days(moment: datetime, days: int) -> datetime:
    return moment + timedelta(days=days)


def _directory_writable(directory: Path) -> bool:
    probe = directory / ".vida-write-probe"
    try:
        directory.mkdir(parents=True, exist_ok=True)
        probe.touch()
        probe.unlink()
        return True
    except OSError:
        return False


def _openable_db_path() -> Path:
    """Return a database path the process can create.

    The image runs as an unprivileged user. The default path is under the
    application directory, which is not writable unless the image creates it.
    An explicit VIDA_PANEL_DB_PATH is never replaced. The default path may fall
    back to the account home directory so sign-in can open a database.
    """
    configured = settings.db_path()
    cache_key = str(configured)
    cached = _resolved_paths.get(cache_key)
    if cached is not None:
        return cached
    if _directory_writable(configured.parent):
        _resolved_paths[cache_key] = configured
        return configured
    if settings._raw("VIDA_PANEL_DB_PATH"):
        raise PanelError(
            503,
            "PANEL_DB_UNAVAILABLE",
            "مسیر پایگاه ورود قابل نوشتن نیست. VIDA_PANEL_DB_PATH باید روی دیسک قابل نوشتن باشد.",
        )
    fallback = Path.home() / ".vida" / configured.name
    if _directory_writable(fallback.parent):
        _log.warning("Default panel database directory is not writable; using the service home directory")
        _resolved_paths[cache_key] = fallback
        return fallback
    raise PanelError(
        503,
        "PANEL_DB_UNAVAILABLE",
        "مسیر پایگاه ورود قابل نوشتن نیست. یک پوشهٔ قابل نوشتن برای VIDA_PANEL_DB_PATH تنظیم کنید.",
    )


def connect() -> sqlite3.Connection:
    path = _openable_db_path()
    try:
        connection = sqlite3.connect(path, timeout=30, isolation_level=None)
    except sqlite3.OperationalError:
        raise PanelError(
            503,
            "PANEL_DB_UNAVAILABLE",
            "پایگاه ورود باز نشد. مسیر پایگاه باید برای کاربر سرویس قابل نوشتن باشد.",
        ) from None
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 5000")
    key = str(path.resolve())
    with _guard:
        if key not in _ready:
            connection.executescript(SCHEMA)
            _migrate(connection)
            _seed_plans(connection)
            _ready.add(key)
    return connection


def _migrate(connection: sqlite3.Connection) -> None:
    columns = {row[1] for row in connection.execute("PRAGMA table_info(users)")}
    if "ui_language" not in columns:
        connection.execute("ALTER TABLE users ADD COLUMN ui_language TEXT")
    plan_columns = {row[1] for row in connection.execute("PRAGMA table_info(plan_settings)")}
    if "price_usd" not in plan_columns:
        # Additive only: mirror numeric plan amounts for the new USD-facing UI.
        connection.execute("ALTER TABLE plan_settings ADD COLUMN price_usd TEXT")
        connection.execute(
            "UPDATE plan_settings SET price_usd = price_eur WHERE price_usd IS NULL OR price_usd = ''"
        )
    message_columns = {row[1] for row in connection.execute("PRAGMA table_info(messages)")}
    if "meta_json" not in message_columns:
        connection.execute("ALTER TABLE messages ADD COLUMN meta_json TEXT")
    analysis_columns = {row[1] for row in connection.execute("PRAGMA table_info(analyses)")}
    if "stale" not in analysis_columns:
        connection.execute("ALTER TABLE analyses ADD COLUMN stale INTEGER NOT NULL DEFAULT 0")
    if "basis_json" not in analysis_columns:
        connection.execute("ALTER TABLE analyses ADD COLUMN basis_json TEXT")
    file_columns = {row[1] for row in connection.execute("PRAGMA table_info(assistant_files)")}
    if file_columns and "conversation_id" not in file_columns:
        connection.execute("ALTER TABLE assistant_files ADD COLUMN conversation_id TEXT")
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS chat_turn_receipts (
            user_id TEXT NOT NULL,
            conversation_id TEXT NOT NULL,
            client_turn_id TEXT NOT NULL,
            response_json TEXT,
            created_at TEXT NOT NULL,
            PRIMARY KEY (user_id, conversation_id, client_turn_id)
        )
        """
    )


def reset_ready_cache() -> None:
    with _guard:
        _ready.clear()
        _resolved_paths.clear()


@contextmanager
def transaction() -> Iterator[sqlite3.Connection]:
    connection = connect()
    try:
        connection.execute("BEGIN IMMEDIATE")
        yield connection
        connection.execute("COMMIT")
    except Exception:
        connection.execute("ROLLBACK")
        raise
    finally:
        connection.close()


@contextmanager
def read() -> Iterator[sqlite3.Connection]:
    connection = connect()
    try:
        yield connection
    finally:
        connection.close()


def _seed_plans(connection: sqlite3.Connection) -> None:
    now = iso()
    for key, plan in settings.PLAN_CATALOG.items():
        connection.execute(
            """
            INSERT INTO plan_settings (
                plan_key, name, name_fa, price_eur, price_usd, price_irr, duration_days,
                quota_limit, fair_use_note, updated_at
            ) VALUES (?, ?, ?, ?, ?, NULL, ?, ?, ?, ?)
            ON CONFLICT(plan_key) DO NOTHING
            """,
            (
                key,
                plan["name"],
                plan["name_fa"],
                f"{plan['price_eur']:.2f}",
                f"{plan['price_eur']:.2f}",
                plan["duration_days"],
                plan["quota_limit"],
                plan["fair_use_note"],
                now,
            ),
        )


def secret() -> bytes:
    env = settings._raw("VIDA_PANEL_SECRET")
    if env:
        return env.encode("utf-8")
    if settings.production():
        raise PanelError(
            503,
            "PANEL_SECRET_MISSING",
            "ورود در محیط تولید به تنظیم VIDA_PANEL_SECRET نیاز دارد. مقدار آن در پاسخ‌ها نمایش داده نمی‌شود.",
        )
    connection = connect()
    try:
        row = connection.execute(
            "SELECT value FROM meta WHERE key = 'dev_secret'"
        ).fetchone()
        if row:
            return row["value"].encode("utf-8")
        import secrets as secrets_mod

        generated = secrets_mod.token_urlsafe(32)
        connection.execute(
            "INSERT INTO meta (key, value) VALUES ('dev_secret', ?)",
            (generated,),
        )
        return generated.encode("utf-8")
    finally:
        connection.close()
