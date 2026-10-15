"""Browser-bound Whop OAuth linking; never grants premium entitlement."""
from __future__ import annotations

import os
import sqlite3

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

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


def _config() -> tuple[str, str, str, str]:
    db = os.getenv("VIDA_WHOP_OAUTH_STATE_DB_PATH", "").strip()
    links = os.getenv("VIDA_WHOP_DB_PATH", "").strip()
    client = os.getenv("VIDA_WHOP_OAUTH_CLIENT_ID", "").strip()
    redirect = os.getenv("VIDA_WHOP_OAUTH_REDIRECT_URI", "").strip()
    if not db or not links or not client.startswith("app_") or not redirect.startswith("https://") or not redirect.endswith(_CALLBACK):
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
    except (OSError, sqlite3.DatabaseError, OAuthFlowRejected, WhopOAuthError):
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
    except (OAuthFlowRejected, OSError, sqlite3.DatabaseError):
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
    except (WhopOAuthError, OSError, sqlite3.DatabaseError):
        raise HTTPException(502, "Whop identity verification failed") from None
    response = JSONResponse({
        "linked": True, "premium_granted": False,
    }, headers={"Cache-Control": "no-store"})
    response.delete_cookie(_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
    return response
