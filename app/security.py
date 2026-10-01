from fastapi import Request
from fastapi.responses import JSONResponse
from .config import settings


async def bearer_guard(request: Request, call_next):
    """Protect /v1 routes when VIDA_API_TOKEN is configured."""
    if settings.api_token and request.url.path.startswith("/v1/"):
        auth = request.headers.get("authorization", "")
        expected = f"Bearer {settings.api_token}"
        if auth != expected:
            return JSONResponse(status_code=401, content={"detail": "Unauthorized"})
    return await call_next(request)
