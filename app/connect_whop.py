"""Public Connect browser flow. Checkout query strings never authorize access."""
from __future__ import annotations

import os
import re
import secrets
import sqlite3
from html import escape

import psycopg
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool

from .services.whop_oauth_client import WhopOAuthError, authorization_url, exchange_code_and_get_identity
from .services.whop_oauth_flow import OAuthFlowRejected, consume_flow, issue_flow
from .services.whop_live_access import WhopAccessUnavailable, check_product_access

CONNECT_REDIRECT_URI = "https://vida-pvsolar.onrender.com/connect/whop/callback"
EXPERT_PRODUCT_ID = "prod_XmqLVW2UqjUuL"
PLUGIN_URL = "https://chatgpt.com/plugins/plugin_asdk_app_6ad1f2da8e108191bd40627fe05b22d2"
CONNECT_CHECKOUTS = {
    "monthly": "https://whop.com/checkout/ch_ZbwXeDqsLJ5FuqS/",
    "yearly": "https://whop.com/checkout/ch_vh8ijC9lK5VpMoK/",
    "one_time": "https://whop.com/checkout/ch_QHTZzhbssCzX0lH/",
}
router = APIRouter(tags=["chatgpt-connect"])
_COOKIE = "__Host-vida_public_whop"
_UNLINKED_ISSUER = "urn:vida:connect:unlinked"
_HEADERS = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"}


def _page(message: str, status: int = 200):
    labels = {"monthly": "اشتراک ماهانه", "yearly": "اشتراک سالانه", "one_time": "خرید یک‌باره"}
    links = ''.join(f'<p><a href="{url}">{labels[key]}</a></p>' for key, url in CONNECT_CHECKOUTS.items())
    return HTMLResponse('<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>اتصال ویدا</title>'
        '<h1>اتصال ویدا به ChatGPT</h1><p>' + escape(message) + '</p>' + links +
        '<p><a href="/connect/continue">خرید کرده‌ام؛ دوباره تلاش کن</a></p>'
        f'<p><a href="{PLUGIN_URL}">بازگشت به افزونه در ChatGPT</a></p></html>', status_code=status, headers=_HEADERS)


def _config():
    path = os.getenv("VIDA_WHOP_OAUTH_STATE_DB_PATH", "").strip()
    client = os.getenv("VIDA_WHOP_OAUTH_CLIENT_ID", "").strip()
    if client != "app_YjVVYWVL4e8pW0" or (not path and not os.getenv("DATABASE_URL", "").strip()):
        raise HTTPException(503, "Connect OAuth is not configured")
    if (os.getenv("VIDA_WHOP_OAUTH_TOKEN_AUTH_METHOD") != "client_secret_post"
            or not os.getenv("VIDA_WHOP_OAUTH_CLIENT_SECRET")):
        raise HTTPException(503, "Connect confidential OAuth is not configured")
    return path, client


@router.get("/connect/continue")
async def connect_continue(request: Request):
    path, client = _config()
    # A handoff is minted only for an authenticated VIDA principal. An ordinary
    # post-checkout browser has no ChatGPT/Auth0 identity; never invent one.
    ticket = request.query_params.get("ticket", "")
    try:
        if ticket:
            from .services.whop_postgres import consume_handoff
            issuer, subject = await run_in_threadpool(consume_handoff, ticket)
        else:
            issuer, subject = _UNLINKED_ISSUER, secrets.token_urlsafe(32)
        flow = await run_in_threadpool(issue_flow, path, issuer=issuer, subject=subject)
        url = authorization_url(client_id=client, redirect_uri=CONNECT_REDIRECT_URI,
            state=flow.state, nonce=flow.nonce, code_verifier=flow.code_verifier,
            scopes="openid profile email")
    except OAuthFlowRejected:
        return _page("لینک اتصال معتبر نیست یا منقضی شده است؛ از گفت‌وگوی خود لینک جدید بگیرید.", 400)
    except (OSError, ValueError, psycopg.Error, sqlite3.DatabaseError):
        return _page("آغاز اتصال موقتاً ممکن نیست؛ دوباره تلاش کنید.", 503)
    response = RedirectResponse(url, status_code=302, headers=_HEADERS)
    response.set_cookie(_COOKIE, flow.browser_binding, max_age=300, secure=True,
                        httponly=True, samesite="lax", path="/")
    return response


@router.get("/connect/whop/callback")
async def connect_callback(request: Request):
    if request.query_params.get("error"):
        return _page("ورود Whop کامل نشد. " + request.query_params['error'][:100], 400)
    state, code = request.query_params.get("state", ""), request.query_params.get("code", "")
    binding = request.cookies.get(_COOKIE, "")
    if not state or not binding or not code:
        return _page("پاسخ ورود معتبر نیست؛ اتصال را دوباره شروع کنید.", 400)
    path, client = _config()
    try:
        flow = await run_in_threadpool(consume_flow, path, state=state, browser_binding=binding)
    except (OAuthFlowRejected, OSError, psycopg.Error, sqlite3.DatabaseError):
        return _page("درخواست ورود منقضی شده یا قبلاً استفاده شده است.", 400)
    try:
        whop = await exchange_code_and_get_identity(client_id=client, redirect_uri=CONNECT_REDIRECT_URI,
            code=code, code_verifier=flow.code_verifier)
        if not re.fullmatch(r"user_[A-Za-z0-9_]{1,128}", whop.user_id):
            raise WhopOAuthError("Invalid identity")
        allowed = await run_in_threadpool(check_product_access, whop.user_id, EXPERT_PRODUCT_ID,
                                         os.getenv("VIDA_WHOP_API_KEY", ""))
        if not allowed:
            response = _page("دسترسی Expert هنوز تأیید نشده است. اگر تازه پرداخت کرده‌اید، چند ثانیه بعد دوباره تلاش کنید.")
        elif flow.issuer == _UNLINKED_ISSUER:
            # Returning to the plugin does not link identities. The existing
            # authenticated account-link handoff must complete in ChatGPT.
            response = _page("خرید Expert تأیید شد. برای اتصال به حساب خود، به افزونه برگردید و لینک اتصال حساب Whop را از همان گفت‌وگو باز کنید.")
        else:
            from .services.whop_identity_link_dev import (
                AuthenticatedVidaUser, VerifiedWhopUser, initialize, link_verified_accounts)
            links = os.getenv("VIDA_WHOP_DB_PATH", "")
            await run_in_threadpool(initialize, links)
            await run_in_threadpool(link_verified_accounts, links,
                AuthenticatedVidaUser(flow.issuer, flow.subject, verified=True),
                VerifiedWhopUser(whop.user_id, verified=True))
            response = RedirectResponse(PLUGIN_URL, status_code=302, headers=_HEADERS)
    except (WhopOAuthError, WhopAccessUnavailable, OSError, ValueError, psycopg.Error, sqlite3.DatabaseError):
        response = _page("تأیید هویت، اشتراک یا اتصال حساب کامل نشد؛ دوباره تلاش کنید.", 502)
    response.delete_cookie(_COOKIE, secure=True, httponly=True, samesite="lax", path="/")
    return response
