"""Public Connect browser flow. Checkout query strings never authorize access."""
from __future__ import annotations

import os
import re
import secrets
import sqlite3
from html import escape
import base64
import hashlib

import psycopg
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool

from .services.whop_oauth_client import WhopOAuthError, authorization_url, exchange_code_and_get_identity
from .services.whop_oauth_flow import OAuthFlowRejected, consume_flow, issue_flow
from .services.whop_live_access import WhopAccessUnavailable, check_product_access

CONNECT_REDIRECT_URI = "https://vida-pvsolar.onrender.com/connect/whop/callback"
EXPERT_PRODUCT_ID = "prod_XmqLVW2UqjUuL"
PLUGIN_URL = "https://chatgpt.com/plugins/plugin_f37bda8813388191989171e89b799413"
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


_PAGE_CSS = """
:root{font-family:Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;color:#172b32;background:#f4f8f6}
*{box-sizing:border-box}body{margin:0;min-height:100vh;background:radial-gradient(circle at 0 100%,#d9ede4,transparent 38%),#f4f8f6}
header{display:flex;justify-content:space-between;align-items:center;padding:22px max(24px,calc((100vw - 1060px)/2));background:#fff;border-bottom:1px solid #e1ebe6}
.logo{font-weight:850;font-size:24px;color:#086a4b;letter-spacing:-.04em}.logo small{display:block;color:#627b74;font-size:12px;letter-spacing:0}
header span{color:#56766c;font-size:13px}main{max-width:1060px;margin:0 auto;padding:72px 24px 48px;display:grid;grid-template-columns:1fr 430px;gap:56px;align-items:center}
.kicker{font-size:12px;font-weight:800;letter-spacing:.13em;color:#0b8b61;text-transform:uppercase}
h1{font-size:clamp(35px,5vw,56px);line-height:1.12;letter-spacing:-.05em;margin:18px 0;color:#142f2a}
.lead{font-size:18px;line-height:1.7;color:#526d65;max-width:540px}.features{display:grid;grid-template-columns:repeat(2,1fr);gap:14px;margin-top:32px}
.feature{padding:18px;background:#fff;border:1px solid #e0ebe5;border-radius:16px;font-weight:650;font-size:14px;color:#25463c}
.panel{padding:32px;background:#fff;border:1px solid #e0ebe5;border-radius:24px;box-shadow:0 18px 60px #1c493019}
.panel h2{font-size:23px;margin:0 0 12px}.notice{border-radius:13px;background:#f0f8f3;border:1px solid #d3eadd;color:#265a47;padding:15px;line-height:1.6;margin:18px 0 24px}
.steps{display:flex;gap:12px;flex-direction:column;margin:20px 0}.step{display:flex;align-items:center;gap:12px;color:#4e6961;font-size:14px}.num{display:grid;place-items:center;background:#e4f5ec;color:#07855b;width:30px;height:30px;border-radius:50%;font-weight:800;flex-shrink:0}
.action{display:block;text-align:center;background:#087451;color:#fff;padding:15px 18px;border-radius:12px;font-weight:750;text-decoration:none;margin-top:12px}.action:hover{background:#065b40}
.secondary{display:block;text-align:center;padding:12px;text-decoration:none;color:#087451;font-weight:700}.plans{display:flex;flex-wrap:wrap;gap:8px;margin-top:24px}.plans a{border:1px solid #d9e8df;border-radius:9px;padding:9px 12px;color:#23624a;text-decoration:none;font-size:12px;font-weight:650}
footer{font-size:12px;color:#7b9189;text-align:center;padding:20px}
@media(max-width:820px){main{grid-template-columns:1fr;gap:28px;padding-top:44px}.panel{padding:24px}.features{margin-top:24px}}@media(max-width:460px){header{padding:18px 22px}.features{grid-template-columns:1fr}h1{font-size:36px}}
"""
_PAGE_CSS_HASH = base64.b64encode(hashlib.sha256(_PAGE_CSS.encode()).digest()).decode()


def _page(message: str, status: int = 200):
    labels = {"monthly": "Monthly plan", "yearly": "Annual plan", "one_time": "One-time purchase"}
    links = "".join(
        f'<a href="{url}" target="_blank" rel="noopener noreferrer">{labels[key]}</a>'
        for key, url in CONNECT_CHECKOUTS.items()
    )
    content = (
        '<!doctype html><html lang="en" dir="ltr"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta name="theme-color" content="#f4f8f6"><title>Connect Whop | VIDA PVSolar Expert</title>'
        '<style>' + _PAGE_CSS + '</style></head><body>'
        '<header><div class="logo">VIDA<small>PVSolar Expert</small></div>'
        '<span>Secure account connection</span></header>'
        '<main><section><div class="kicker">VIDA Energy Intelligence</div>'
        '<h1>Connect VIDA to ChatGPT</h1>'
        '<p class="lead">Bring your Whop membership and advanced solar engineering tools together securely.</p>'
        '<div class="features"><div class="feature">Solar PV design</div>'
        '<div class="feature">System optimization</div>'
        '<div class="feature">Energy storage</div>'
        '<div class="feature">Engineering analysis</div></div></section>'
        '<section class="panel"><h2>Whop account connection</h2>'
        '<p>Complete the steps below to link your verified account.</p>'
        '<div class="steps"><div class="step"><span class="num">1</span>Sign in to Whop</div>'
        '<div class="step"><span class="num">2</span>Verify your account</div>'
        '<div class="step"><span class="num">3</span>Connect your VIDA identity</div></div>'
        '<div class="notice" role="status">' + escape(message) + '</div>'
        '<a class="action" href="/connect/continue">Try connecting again</a>'
        '<a class="secondary" href="' + PLUGIN_URL + '">Return to ChatGPT plugin</a>'
        '<div class="plans">' + links + '</div>'
        '</section></main><footer>VIDA EnergySystems Expert · Secure OAuth connection</footer>'
        '</body></html>'
    )
    return HTMLResponse(content, status_code=status, headers={
        **_HEADERS,
        "Content-Security-Policy": (
            "default-src 'none'; style-src 'sha256-" + _PAGE_CSS_HASH
            + "'; base-uri 'none'; frame-ancestors 'none'"
        ),
    })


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
