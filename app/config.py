import os
import math
from datetime import time as dt_time
from dataclasses import dataclass, field
from urllib.parse import urlparse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def _split_csv(value: str) -> list[str]:
    return [x.strip() for x in value.split(",") if x.strip()]


def _csv_env(name: str, default: str) -> tuple[str, ...]:
    raw = os.getenv(name)
    if raw is None:
        raw = default
    return tuple(_split_csv(raw))


def _float_env(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return float(raw)


_DEFAULT_MCP_HOSTS = ",".join(
    (
        "localhost",
        "localhost:*",
        "127.0.0.1",
        "127.0.0.1:*",
        "[::1]",
        "[::1]:*",
    )
)
_DEFAULT_CHATGPT_ORIGINS = "https://chatgpt.com,https://chat.openai.com"


def _bool_env(name: str, default: bool) -> bool:
    raw = os.getenv(name, "").strip().lower()
    if not raw:
        return default
    if raw in {"true", "1", "yes"}:
        return True
    if raw in {"false", "0", "no"}:
        return False
    raise ValueError(f"{name} must be true or false")


def _is_secure_http_url(value: str) -> bool:
    try:
        parsed = urlparse(value)
    except ValueError:
        return False
    if parsed.scheme == "https" and bool(parsed.netloc):
        return True
    return (
        parsed.scheme == "http"
        and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
    )


@dataclass(frozen=True)
class Settings:
    api_token: str = field(default_factory=lambda: os.getenv("VIDA_API_TOKEN", "").strip())
    environment: str = field(default_factory=lambda: os.getenv(
        "VIDA_ENVIRONMENT",
        "production" if os.getenv("RENDER", "").strip().lower() == "true" else "development",
    ).strip().lower())
    auth_mode: str = field(default_factory=lambda: os.getenv(
        "VIDA_AUTH_MODE",
        "oidc" if os.getenv("RENDER", "").strip().lower() == "true" else "development",
    ).strip().lower())
    oidc_issuer: str = field(default_factory=lambda: os.getenv(
        "VIDA_OIDC_ISSUER", ""
    ).strip().rstrip("/"))
    oidc_jwks_url: str = field(default_factory=lambda: os.getenv(
        "VIDA_OIDC_JWKS_URL", ""
    ).strip())
    oidc_audience: str = field(default_factory=lambda: os.getenv(
        "VIDA_OIDC_AUDIENCE", ""
    ).strip())
    oidc_algorithms: tuple[str, ...] = field(default_factory=lambda: _csv_env(
        "VIDA_OIDC_ALGORITHMS", "RS256"
    ))
    oidc_roles_claim: str = field(default_factory=lambda: os.getenv(
        "VIDA_OIDC_ROLES_CLAIM", "roles"
    ).strip())
    oidc_resources_claim: str = field(default_factory=lambda: os.getenv(
        "VIDA_OIDC_RESOURCES_CLAIM", "vida_resources"
    ).strip())
    oidc_leeway_seconds: int = field(default_factory=lambda: int(os.getenv(
        "VIDA_OIDC_LEEWAY_SECONDS", "30"
    )))
    mcp_resource_url: str = field(default_factory=lambda: os.getenv(
        "VIDA_MCP_RESOURCE_URL", ""
    ).strip().rstrip("/"))
    cors_origins: tuple[str, ...] = field(default_factory=lambda: _csv_env("CORS_ORIGINS", _DEFAULT_CHATGPT_ORIGINS))
    earth_engine_project: str = field(default_factory=lambda: os.getenv("EARTH_ENGINE_PROJECT", "").strip())
    google_service_account_json: str = field(default_factory=lambda: os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip())
    google_solar_api_key: str = field(default_factory=lambda: os.getenv("GOOGLE_MAPS_SOLAR_API_KEY", "").strip())
    persistence_backend: str = field(default_factory=lambda: os.getenv(
        "VIDA_PERSISTENCE_BACKEND", "sqlite"
    ).strip().lower())
    database_url: str = field(default_factory=lambda: os.getenv(
        "VIDA_DATABASE_URL", ""
    ).strip())
    require_durable_persistence: bool = field(
        default_factory=lambda: _bool_env("VIDA_REQUIRE_DURABLE_PERSISTENCE", False)
    )
    equipment_db_path: str = field(default_factory=lambda: os.getenv(
        "VIDA_EQUIPMENT_DB_PATH", "data/equipment_catalog.sqlite3"
    ).strip())
    load_db_path: str = field(default_factory=lambda: os.getenv(
        "VIDA_LOAD_DB_PATH", "data/load_catalog.sqlite3"
    ).strip())
    bill_db_path: str = field(default_factory=lambda: os.getenv(
        "VIDA_BILL_DB_PATH", "data/bill_intelligence.sqlite3"
    ).strip())
    integration_db_path: str = field(default_factory=lambda: os.getenv(
        "VIDA_INTEGRATION_DB_PATH", "data/integrations.sqlite3"
    ).strip())
    crm_db_path: str = field(default_factory=lambda: os.getenv(
        "VIDA_CRM_DB_PATH", "data/crm.sqlite3"
    ).strip())
    support_db_path: str = field(default_factory=lambda: os.getenv(
        "VIDA_SUPPORT_DB_PATH", "data/support.sqlite3"
    ).strip())
    technical_intake_db_path: str = field(default_factory=lambda: os.getenv(
        "VIDA_TECHNICAL_INTAKE_DB_PATH", "data/technical_intake.sqlite3"
    ).strip())
    data_sufficiency_db_path: str = field(default_factory=lambda: os.getenv(
        "VIDA_DATA_SUFFICIENCY_DB_PATH", "data/data_sufficiency.sqlite3"
    ).strip())
    study_orchestrator_db_path: str = field(default_factory=lambda: os.getenv(
        "VIDA_STUDY_ORCHESTRATOR_DB_PATH", "data/study_orchestrator.sqlite3"
    ).strip())
    commercial_lifecycle_db_path: str = field(default_factory=lambda: os.getenv(
        "VIDA_COMMERCIAL_LIFECYCLE_DB_PATH", "data/commercial_lifecycle.sqlite3"
    ).strip())
    project_delivery_db_path: str = field(default_factory=lambda: os.getenv(
        "VIDA_PROJECT_DELIVERY_DB_PATH", "data/project_delivery.sqlite3"
    ).strip())
    market_db_path: str = field(default_factory=lambda: os.getenv(
        "VIDA_MARKET_DB_PATH", "data/market_data.sqlite3"
    ).strip())
    tsetmc_base_url: str = field(default_factory=lambda: os.getenv(
        "VIDA_TSETMC_BASE_URL", "https://cdn.tsetmc.com"
    ).strip())
    market_update_enabled: bool = field(default_factory=lambda: _bool_env(
        "MARKET_UPDATE_ENABLED", False
    ))
    market_update_time: str = field(default_factory=lambda: os.getenv(
        "MARKET_UPDATE_TIME", ""
    ).strip())
    market_timezone: str = field(default_factory=lambda: os.getenv(
        "MARKET_TIMEZONE", "Asia/Tehran"
    ).strip())
    market_provider: str = field(default_factory=lambda: os.getenv(
        "MARKET_PROVIDER", "TSETMC"
    ).strip().upper())
    solarsanj_webhook_secret: str = field(default_factory=lambda: os.getenv(
        "VIDA_SOLARSANJ_WEBHOOK_SECRET", ""
    ).strip())
    pars_energy_webhook_secret: str = field(default_factory=lambda: os.getenv(
        "VIDA_PARS_ENERGY_WEBHOOK_SECRET", ""
    ).strip())
    stripe_webhook_secret: str = field(default_factory=lambda: os.getenv(
        "STRIPE_WEBHOOK_SECRET", ""
    ).strip())
    webhook_max_skew_seconds: int = field(default_factory=lambda: int(os.getenv(
        "VIDA_WEBHOOK_MAX_SKEW_SECONDS", "300"
    )))
    integration_max_body_bytes: int = field(default_factory=lambda: int(os.getenv(
        "VIDA_INTEGRATION_MAX_BODY_BYTES", str(2 * 1024 * 1024)
    )))
    bill_max_file_bytes: int = field(default_factory=lambda: int(os.getenv(
        "VIDA_BILL_MAX_FILE_BYTES", str(20 * 1024 * 1024)
    )))
    bill_max_pages: int = field(default_factory=lambda: int(os.getenv(
        "VIDA_BILL_MAX_PAGES", "100"
    )))
    bill_native_text_min_chars: int = field(default_factory=lambda: int(os.getenv(
        "VIDA_BILL_NATIVE_TEXT_MIN_CHARS", "40"
    )))
    document_max_file_bytes: int = field(default_factory=lambda: int(os.getenv(
        "VIDA_DOCUMENT_MAX_FILE_BYTES", str(20 * 1024 * 1024)
    )))
    document_max_pages: int = field(default_factory=lambda: int(os.getenv(
        "VIDA_DOCUMENT_MAX_PAGES", "100"
    )))
    document_native_text_min_chars: int = field(default_factory=lambda: int(os.getenv(
        "VIDA_DOCUMENT_NATIVE_TEXT_MIN_CHARS", "80"
    )))
    ocr_service_url: str = field(default_factory=lambda: os.getenv(
        "VIDA_OCR_SERVICE_URL", ""
    ).strip())
    ocr_service_token: str = field(default_factory=lambda: os.getenv(
        "VIDA_OCR_SERVICE_TOKEN", ""
    ).strip())
    request_max_body_bytes: int = field(default_factory=lambda: int(os.getenv(
        "VIDA_REQUEST_MAX_BODY_BYTES", str(32 * 1024 * 1024)
    )))
    gis_max_coordinates: int = field(default_factory=lambda: int(os.getenv(
        "VIDA_GIS_MAX_COORDINATES", "50000"
    )))
    http_timeout_seconds: float = field(default_factory=lambda: _float_env("HTTP_TIMEOUT_SECONDS", 25.0))
    mcp_allowed_hosts: tuple[str, ...] = field(default_factory=lambda: _csv_env("MCP_ALLOWED_HOSTS", _DEFAULT_MCP_HOSTS))
    mcp_allowed_origins: tuple[str, ...] = field(default_factory=lambda: _csv_env(
        "MCP_ALLOWED_ORIGINS", ",".join(_csv_env("CORS_ORIGINS", _DEFAULT_CHATGPT_ORIGINS))
    ))
    mcp_stateless_http: bool = field(default_factory=lambda: _bool_env("MCP_STATELESS_HTTP", True))

    def __post_init__(self):
        if self.environment not in {"development", "test", "production"}:
            raise ValueError("VIDA_ENVIRONMENT must be development, test, or production")
        if self.auth_mode not in {"development", "oidc"}:
            raise ValueError("VIDA_AUTH_MODE must be development or oidc")
        if self.environment == "production" and self.auth_mode != "oidc":
            raise ValueError("Production requires VIDA_AUTH_MODE=oidc")
        if not self.oidc_roles_claim:
            raise ValueError("VIDA_OIDC_ROLES_CLAIM must not be empty")
        if not self.oidc_resources_claim:
            raise ValueError("VIDA_OIDC_RESOURCES_CLAIM must not be empty")
        if self.oidc_leeway_seconds < 0 or self.oidc_leeway_seconds > 300:
            raise ValueError("VIDA_OIDC_LEEWAY_SECONDS must be between 0 and 300")
        allowed_algorithms = {"RS256", "RS384", "RS512", "PS256", "PS384", "PS512", "ES256", "ES384", "ES512", "EdDSA"}
        if not self.oidc_algorithms or not set(self.oidc_algorithms) <= allowed_algorithms:
            raise ValueError("VIDA_OIDC_ALGORITHMS contains an unsupported or symmetric algorithm")
        if self.auth_mode == "oidc":
            required = {
                "VIDA_OIDC_ISSUER": self.oidc_issuer,
                "VIDA_OIDC_JWKS_URL": self.oidc_jwks_url,
                "VIDA_OIDC_AUDIENCE": self.oidc_audience,
                "VIDA_MCP_RESOURCE_URL": self.mcp_resource_url,
            }
            missing = sorted(name for name, value in required.items() if not value)
            if missing:
                raise ValueError(f"OIDC configuration missing: {', '.join(missing)}")
            for name, value in (
                ("VIDA_OIDC_ISSUER", self.oidc_issuer),
                ("VIDA_OIDC_JWKS_URL", self.oidc_jwks_url),
                ("VIDA_MCP_RESOURCE_URL", self.mcp_resource_url),
            ):
                if not _is_secure_http_url(value):
                    raise ValueError(f"{name} must be HTTPS (HTTP allowed only for loopback testing)")
        if self.persistence_backend not in {"sqlite", "postgres"}:
            raise ValueError("VIDA_PERSISTENCE_BACKEND must be sqlite or postgres")
        if self.persistence_backend == "postgres" and not self.database_url:
            raise ValueError("VIDA_DATABASE_URL is required when VIDA_PERSISTENCE_BACKEND=postgres")
        if self.database_url and not self.database_url.startswith(("postgresql://", "postgres://")):
            raise ValueError("VIDA_DATABASE_URL must be a PostgreSQL URL when provided")
        if not self.equipment_db_path:
            raise ValueError('VIDA_EQUIPMENT_DB_PATH must not be empty')
        if not self.load_db_path:
            raise ValueError('VIDA_LOAD_DB_PATH must not be empty')
        if not self.bill_db_path:
            raise ValueError('VIDA_BILL_DB_PATH must not be empty')
        if not self.integration_db_path:
            raise ValueError('VIDA_INTEGRATION_DB_PATH must not be empty')
        if not self.market_db_path:
            raise ValueError('VIDA_MARKET_DB_PATH must not be empty')
        if not self.tsetmc_base_url.startswith(("http://", "https://")):
            raise ValueError('VIDA_TSETMC_BASE_URL must be an HTTP(S) URL')
        if self.market_provider != "TSETMC":
            raise ValueError('MARKET_PROVIDER currently supports only TSETMC')
        try:
            ZoneInfo(self.market_timezone)
        except ZoneInfoNotFoundError:
            raise ValueError('MARKET_TIMEZONE must be a valid IANA timezone') from None
        if self.market_update_enabled:
            if not self.market_update_time:
                raise ValueError('MARKET_UPDATE_TIME is required when MARKET_UPDATE_ENABLED=true')
            try:
                dt_time.fromisoformat(self.market_update_time)
            except ValueError:
                raise ValueError('MARKET_UPDATE_TIME must be HH:MM or HH:MM:SS') from None
        if self.webhook_max_skew_seconds < 1 or self.webhook_max_skew_seconds > 3600:
            raise ValueError('VIDA_WEBHOOK_MAX_SKEW_SECONDS must be between 1 and 3600')
        if self.integration_max_body_bytes < 1024:
            raise ValueError('VIDA_INTEGRATION_MAX_BODY_BYTES must be at least 1024')
        if self.bill_max_file_bytes < 1024:
            raise ValueError('VIDA_BILL_MAX_FILE_BYTES must be at least 1024')
        if self.bill_max_pages < 1 or self.bill_max_pages > 1000:
            raise ValueError('VIDA_BILL_MAX_PAGES must be between 1 and 1000')
        if self.bill_native_text_min_chars < 1:
            raise ValueError('VIDA_BILL_NATIVE_TEXT_MIN_CHARS must be positive')
        if self.document_max_file_bytes < 1024:
            raise ValueError('VIDA_DOCUMENT_MAX_FILE_BYTES must be at least 1024')
        if self.document_max_pages < 1 or self.document_max_pages > 1000:
            raise ValueError('VIDA_DOCUMENT_MAX_PAGES must be between 1 and 1000')
        if self.document_native_text_min_chars < 1:
            raise ValueError('VIDA_DOCUMENT_NATIVE_TEXT_MIN_CHARS must be positive')
        if self.request_max_body_bytes < 1024 or self.request_max_body_bytes > 128 * 1024 * 1024:
            raise ValueError('VIDA_REQUEST_MAX_BODY_BYTES must be between 1024 and 134217728')
        if self.gis_max_coordinates < 100 or self.gis_max_coordinates > 200000:
            raise ValueError('VIDA_GIS_MAX_COORDINATES must be between 100 and 200000')
        if not math.isfinite(self.http_timeout_seconds) or self.http_timeout_seconds <= 0:
            raise ValueError('HTTP_TIMEOUT_SECONDS must be finite and positive')


settings = Settings()
