"""Browser-bound Whop OAuth linking; never grants premium entitlement."""
from __future__ import annotations

import os
import sqlite3
import psycopg

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, HTMLResponse, RedirectResponse

from .services.whop_oauth_client import (
    WhopOAuthError, authorization_url, exchange_code_and_get_identity,
)
from .services.whop_oauth_flow import OAuthFlowRejected, consume_flow, issue_flow
from .services.whop_identity_link_dev import (
    AuthenticatedVidaUser, VerifiedWhopUser, IdentityLinkRejected,
    initialize, link_verified_accounts,
)

router = APIRouter(prefix="/v1/auth/whop", tags=["whop-oauth"])
_COOKIE = "__Host-vida_whop_oauth"
_CALLBACK = "/v1/auth/whop/callback"


@router.get("/open")
async def open_whop_link(ticket: str = ""):
    import re
    if not re.fullmatch(r"[A-Za-z0-9_-]{40,64}", ticket):
        raise HTTPException(400, "Invalid account link")
    return HTMLResponse(
        '<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>اتصال حساب ویدا</title><body><h1>اتصال حساب Whop به ویدا</h1>'
        '<p>فقط اگر این لینک را از گفت‌وگوی خودتان با ویدا دریافت کرده‌اید، ادامه دهید. '
        'با ادامه، اشتراک حساب Whop شما به همان حساب ویدا متصل می‌شود.</p>'
        '<form method="post" action="/v1/auth/whop/open">'
        '<input type="hidden" name="ticket" value="' + ticket + '">'
        '<button type="submit">ادامه و اتصال حساب من</button></form></body></html>',
        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                 "Content-Security-Policy": "default-src 'none'; form-action 'self'; frame-ancestors 'none'"},
    )


@router.post("/open")
async def confirm_whop_link(request: Request):
    from .services.whop_postgres import consume_handoff
    if request.headers.get("origin") != "https://vida-pvsolar.onrender.com":
        raise HTTPException(403, "Invalid account link origin")
    _, _, client, redirect = _config()
    form = await request.form()
    ticket = form.get("ticket", "")
    try:
        issuer, subject = consume_handoff(ticket if isinstance(ticket, str) else "")
        flow = issue_flow("", issuer=issuer, subject=subject)
        url = authorization_url(client_id=client, redirect_uri=redirect,
            state=flow.state, nonce=flow.nonce, code_verifier=flow.code_verifier)
    except OAuthFlowRejected:
        raise HTTPException(400, "Invalid or expired account link") from None
    except (OSError, psycopg.Error, ValueError):
        raise HTTPException(503, "Account linking unavailable") from None
    response = RedirectResponse(url, status_code=303,
        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
    response.set_cookie(_COOKIE, flow.browser_binding, max_age=300, secure=True,
                        httponly=True, samesite="lax", path="/")
    return response


def _config() -> tuple[str, str, str, str]:
    db = os.getenv("VIDA_WHOP_OAUTH_STATE_DB_PATH", "").strip()
    links = os.getenv("VIDA_WHOP_DB_PATH", "").strip()
    client = os.getenv("VIDA_WHOP_OAUTH_CLIENT_ID", "").strip()
    redirect = os.getenv("VIDA_WHOP_OAUTH_REDIRECT_URI", "").strip()
    if (not os.getenv("DATABASE_URL", "").strip() and (not db or not links)) or not client.startswith("app_") or not redirect.startswith("https://") or not redirect.endswith(_CALLBACK):
        raise HTTPException(503, "Whop OAuth not configured")
    return db, links, client, redirect


@router.post("/start")
async def start_whop_link(request: Request):
    principal = getattr(request.state, "principal", None)
    if principal is None or principal.auth_type != "oidc" or not principal.issuer or not principal.subject:
        raise HTTPException(403, "Verified VIDA OIDC identity required")
    db, _, client, redirect = _config()
    try:
        flow = issue_flow(db, issuer=principal.issuer, subject=principal.subject)
        url = authorization_url(
            client_id=client, redirect_uri=redirect, state=flow.state,
            nonce=flow.nonce, code_verifier=flow.code_verifier,
        )
    except (OSError, psycopg.Error, sqlite3.DatabaseError, OAuthFlowRejected, WhopOAuthError):
        raise HTTPException(503, "Whop OAuth initialization failed") from None
    response = JSONResponse({
        "authorization_url": url, "authorization_ready": True,
        "expires_in": 300, "premium_granted": False,
    }, headers={"Cache-Control": "no-store"})
    response.set_cookie(
        _COOKIE, flow.browser_binding, max_age=300, secure=True,
        httponly=True, samesite="lax", path="/",
    )
    return response


@router.get("/callback")
async def whop_callback(request: Request):
    # The callback is reachable without a VIDA bearer token, but only a
    # matching one-time state AND browser-bound secure cookie can proceed.
    state = request.query_params.get("state", "")
    code = request.query_params.get("code", "")
    browser_binding = request.cookies.get(_COOKIE, "")
    if not state or not browser_binding or not code or request.query_params.get("error"):
        raise HTTPException(400, "Invalid OAuth callback")
    db, links, client, redirect = _config()
    try:
        flow = consume_flow(db, state=state, browser_binding=browser_binding)
    except (OAuthFlowRejected, OSError, psycopg.Error, sqlite3.DatabaseError):
        raise HTTPException(400, "Invalid or expired OAuth flow") from None
    try:
        whop = await exchange_code_and_get_identity(
            client_id=client, redirect_uri=redirect,
            code=code, code_verifier=flow.code_verifier,
        )
        initialize(links)
        link_verified_accounts(
            links,
            AuthenticatedVidaUser(issuer=flow.issuer, subject=flow.subject, verified=True),
            VerifiedWhopUser(user_id=whop.user_id, verified=True),
        )
    except IdentityLinkRejected:
        raise HTTPException(409, "Account already linked") from None
    except (WhopOAuthError, OSError, psycopg.Error, sqlite3.DatabaseError):
        raise HTTPException(502, "Whop identity verification failed") from None
    response = JSONResponse({
        "linked": True, "premium_granted": False,
    }, headers={"Cache-Control": "no-store"})
    response.delete_cookie(_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
    return response



@router.get("/status")
async def whop_subscription_status(request: Request):
    from .services.whop_access_policy import enforce_premium_for_principal
    from .services.whop_premium_gate import PremiumRequired
    from .services.subscription_response import subscription_tool_result
    principal = getattr(request.state, "principal", None)
    try:
        enforce_premium_for_principal(principal)
    except PremiumRequired as exc:
        result = subscription_tool_result(principal, str(exc))["structuredContent"]
        return JSONResponse({"active": False, **result}, headers={"Cache-Control": "no-store"})
    return JSONResponse({"active": True, "billing_model": "subscription"},
                        headers={"Cache-Control": "no-store"})
