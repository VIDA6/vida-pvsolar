import os
from dataclasses import dataclass


def _split_csv(value: str) -> list[str]:
    return [x.strip() for x in value.split(",") if x.strip()]


def _csv_env(name: str, default: str) -> tuple[str, ...]:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        raw = default
    return tuple(_split_csv(raw))


def _float_env(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return float(raw)


_DEFAULT_MCP_HOSTS = ",".join(
    (
        "vida-pvsolar.vida.blitz.cloud",
        "vida-pvsolar.vida.blitz.cloud:*",
        "localhost",
        "localhost:*",
        "127.0.0.1",
        "127.0.0.1:*",
        "[::1]",
        "[::1]:*",
    )
)
_DEFAULT_CHATGPT_ORIGINS = "https://chatgpt.com,https://chat.openai.com"


@dataclass(frozen=True)
class Settings:
    api_token: str = os.getenv("VIDA_API_TOKEN", "").strip()
    cors_origins: tuple[str, ...] = _csv_env("CORS_ORIGINS", _DEFAULT_CHATGPT_ORIGINS)
    earth_engine_project: str = os.getenv("EARTH_ENGINE_PROJECT", "").strip()
    google_service_account_json: str = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
    google_solar_api_key: str = os.getenv("GOOGLE_MAPS_SOLAR_API_KEY", "").strip()
    http_timeout_seconds: float = _float_env("HTTP_TIMEOUT_SECONDS", 25.0)
    mcp_allowed_hosts: tuple[str, ...] = _csv_env("MCP_ALLOWED_HOSTS", _DEFAULT_MCP_HOSTS)
    mcp_allowed_origins: tuple[str, ...] = _csv_env("MCP_ALLOWED_ORIGINS", _DEFAULT_CHATGPT_ORIGINS)


settings = Settings()
