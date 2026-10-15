from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Literal

from .config import settings


PersistenceBackend = Literal["sqlite", "postgres"]


@dataclass(frozen=True)
class PersistenceStatus:
    configured_backend: PersistenceBackend
    runtime_state: str
    runtime_ready: bool
    durable_production_ready: bool
    durability_required: bool
    database_url_configured: bool
    sqlite_domains: tuple[str, ...]
    note: str


SQLITE_DOMAINS = (
    "equipment",
    "loads",
    "bills",
    "integrations",
    "market",
)


def configured_backend() -> PersistenceBackend:
    return settings.persistence_backend


def require_sqlite_backend() -> None:
    if configured_backend() != "sqlite":
        raise RuntimeError(
            "PERSISTENCE_BACKEND_NOT_READY:"
            f"{configured_backend()}:SQLite store access is disabled when a non-SQLite "
            "backend is configured; complete the PostgreSQL provider/cutover first."
        )


def persistence_status() -> PersistenceStatus:
    backend = configured_backend()
    durability_required = bool(
        getattr(settings, "require_durable_persistence", False)
    )
    if backend == "sqlite":
        return PersistenceStatus(
            configured_backend=backend,
            runtime_state="LOCAL_SQLITE_ACTIVE",
            runtime_ready=not durability_required,
            durable_production_ready=False,
            durability_required=durability_required,
            database_url_configured=bool(settings.database_url),
            sqlite_domains=SQLITE_DOMAINS,
            note=(
                "SQLite is the active persistence provider. It is suitable for local/"
                "single-instance validation but is not the target production persistence "
                "architecture for multi-instance Render/Supabase operation."
            ),
        )
    return PersistenceStatus(
        configured_backend=backend,
        runtime_state="POSTGRES_PROVIDER_PENDING_PHASE_D",
        runtime_ready=False,
        durable_production_ready=False,
        durability_required=durability_required,
        database_url_configured=bool(settings.database_url),
        sqlite_domains=SQLITE_DOMAINS,
        note=(
            "PostgreSQL was selected but the provider is intentionally fail-closed until "
            "Phase D implements schema/migrations/repositories and parity validation."
        ),
    )


def persistence_status_payload() -> dict:
    status = persistence_status()
    return asdict(status)
