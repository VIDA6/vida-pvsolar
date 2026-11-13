"""Serve the corrected VIDA AI SPA without replacing legacy panel or commerce routes."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, HTMLResponse, Response

from .errors import PanelError

router = APIRouter(tags=["vida-ai-frontend"])

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend" / "vida-ui"
PANEL_SITE_HOST = "vida-ai.solarsanj.ir"

# Root SPA paths for the dedicated VIDA AI domain. `/pricing` on other hosts remains
# the existing Whop commerce page registered in commerce_api.py.
SPA_ROUTES = frozenset(
    {
        "",
        "/",
        "/home",
        "/pricing",
        "/login",
        "/signup",
        "/verify-email",
        "/recover-access",
        "/checkout",
        "/dashboard",
        "/chat",
    }
)

ASSET_TYPES = {
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
    ".md": "text/markdown; charset=utf-8",
    ".json": "application/json",
    ".zip": "application/zip",
}

_CSP = (
    "default-src 'self'; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://fonts.bunny.net; "
    "font-src 'self' https://fonts.gstatic.com https://fonts.bunny.net data:; "
    "script-src 'self'; "
    "img-src 'self' data: blob: https://server.arcgisonline.com; "
    "connect-src 'self'; "
    "base-uri 'none'; "
    "frame-ancestors 'none'; "
    "form-action 'self'"
)

FRONTEND_MODULES = frozenset(
    {
        "app.js",
        "flows.js",
        "plans.js",
        "scene.js",
        "engineering.js",
        "wordmark.js",
        "demo.js",
        "auth-demo.js",
        "auth-api.js",
        "chat-api.js",
        "vida-chat.js",
        "conversation-state.js",
        "stage3-bridge.js",
        "project-views.js",
        "api-client.js",
        "style.css",
        "TRANSFER.md",
        "TESTING.md",
        "DNS_SETUP.md",
    }
)


def _html_bytes() -> bytes:
    index = FRONTEND / "index.html"
    if not index.is_file():
        return b"VIDA AI UI missing"
    return index.read_text(encoding="utf-8").encode("utf-8")


def _html() -> HTMLResponse:
    index = FRONTEND / "index.html"
    if not index.is_file():
        raise PanelError(404, "UI_MISSING", "رابط کاربری VIDA AI پیدا نشد.")
    return HTMLResponse(
        index.read_text(encoding="utf-8"),
        headers={
            "Content-Security-Policy": _CSP,
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Cache-Control": "no-store",
        },
    )


def _safe_file(relative: str) -> Path:
    target = (FRONTEND / relative).resolve()
    if not str(target).startswith(str(FRONTEND.resolve())):
        raise PanelError(404, "ASSET_NOT_FOUND", "پرونده پیدا نشد.")
    if not target.is_file():
        raise PanelError(404, "ASSET_NOT_FOUND", "پرونده پیدا نشد.")
    return target


def _asset_response(relative: str) -> Response:
    path = _safe_file(relative)
    media = ASSET_TYPES.get(path.suffix.lower(), "application/octet-stream")
    return FileResponse(path, media_type=media, headers={"Cache-Control": "no-store"})


def _is_panel_host(host: str) -> bool:
    return host.split(":")[0].lower() == PANEL_SITE_HOST


@router.get("/vida-ui")
@router.get("/vida-ui/")
def vida_ui_home():
    return _html()


@router.get("/vida-ui/{path:path}")
def vida_ui_path(path: str):
    cleaned = path.strip("/")
    if cleaned in {item.strip("/") for item in SPA_ROUTES} or cleaned == "":
        return _html()
    return _asset_response(cleaned)


@router.get("/assets/{name}")
def frontend_asset(name: str):
    return _asset_response(f"assets/{name}")


@router.get("/login")
@router.get("/signup")
@router.get("/verify-email")
@router.get("/recover-access")
@router.get("/checkout")
@router.get("/dashboard")
@router.get("/chat")
def spa_pages_nonconflicting():
    """SPA routes that do not collide with commerce `/pricing`."""
    return _html()


@router.get("/app.js")
@router.get("/flows.js")
@router.get("/plans.js")
@router.get("/scene.js")
@router.get("/engineering.js")
@router.get("/wordmark.js")
@router.get("/demo.js")
@router.get("/auth-demo.js")
@router.get("/auth-api.js")
@router.get("/chat-api.js")
@router.get("/vida-chat.js")
@router.get("/conversation-state.js")
@router.get("/stage3-bridge.js")
@router.get("/project-views.js")
@router.get("/api-client.js")
@router.get("/style.css")
@router.get("/TRANSFER.md")
@router.get("/TESTING.md")
@router.get("/DNS_SETUP.md")
def frontend_module(request: Request):
    name = request.url.path.lstrip("/")
    if name not in FRONTEND_MODULES:
        raise PanelError(404, "ASSET_NOT_FOUND", "پرونده پیدا نشد.")
    return _asset_response(name)


class FrontendSiteMiddleware:
    """On vida-ai.solarsanj.ir, serve the corrected SPA for public pages.

    Other hosts keep existing behavior, including commerce `/pricing`.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            path = scope.get("path") or "/"
            host = ""
            for key, value in scope.get("headers") or ():
                if key == b"host":
                    host = value.decode("latin-1").split(":")[0].lower()
                    break
            if _is_panel_host(host) and path.rstrip("/") in {p.rstrip("/") or "" for p in SPA_ROUTES}:
                # Normalize empty path as home.
                body = _html_bytes()
                headers = [
                    (b"content-type", b"text/html; charset=utf-8"),
                    (b"content-length", str(len(body)).encode("ascii")),
                    (b"cache-control", b"no-store"),
                    (b"content-security-policy", _CSP.encode("utf-8")),
                    (b"x-content-type-options", b"nosniff"),
                    (b"referrer-policy", b"no-referrer"),
                ]
                await send({"type": "http.response.start", "status": 200, "headers": headers})
                await send({"type": "http.response.body", "body": body})
                return
        await self.app(scope, receive, send)
