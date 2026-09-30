import os
from dataclasses import dataclass


def _split_csv(value: str) -> list[str]:
    return [x.strip() for x in value.split(",") if x.strip()]


@dataclass(frozen=True)
class Settings:
    api_token: str = os.getenv("VIDA_API_TOKEN", "").strip()
    cors_origins: tuple[str, ...] = tuple(_split_csv(os.getenv("CORS_ORIGINS", "*")))
    earth_engine_project: str = os.getenv("EARTH_ENGINE_PROJECT", "").strip()
    google_service_account_json: str = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
    google_solar_api_key: str = os.getenv("GOOGLE_MAPS_SOLAR_API_KEY", "").strip()
    http_timeout_seconds: float = float(os.getenv("HTTP_TIMEOUT_SECONDS", "25"))


settings = Settings()
