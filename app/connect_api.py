
"""Auth0 redirect Action -> Whop purchase/link -> original Auth0 transaction.

No OAuth authorization/token endpoint is replaced. Auth0 retains PKCE and the
ChatGPT callback; this router only suspends/resumes its post-login Action.
"""
from __future__ import annotations

import html
import base64
import hashlib
import os
import secrets
import sqlite3
import time
from types import SimpleNamespace
from urllib.parse import urlencode, urlparse

import jwt
import psycopg
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool

from .services.whop_oauth_client import (
    WhopOAuthError,
    authorization_url,
    exchange_code_and_get_identity,
)
from .services.whop_oauth_flow import (
    OAuthFlowRejected,
    issue_flow,
    consume_flow,
)
from .services.whop_identity_link_dev import (
    AuthenticatedVidaUser,
    VerifiedWhopUser,
    IdentityLinkRejected,
    initialize,
    link_verified_accounts,
)
from .services.whop_access_policy import enforce_premium_for_principal
from .services.whop_premium_gate import PremiumRequired
from .services.subscription_response import PURCHASE_URL


router = APIRouter(prefix="/connect", tags=["connect"])

ORIGIN = "https://vida-pvsolar.onrender.com"
CALLBACK = ORIGIN + "/connect/whop/callback"

OWNER_EMAILS = frozenset({"hira.surena@gmail.com", "vida.moshfegh@gmail.com"})

COOKIE = "__Host-vida_connect"
WHOP_COOKIE = "__Host-vida_connect_whop"

CONNECT_CHECKOUTS = {
    "Monthly": "https://whop.com/checkout/ch_ZbwXeDqsLJ5FuqS/",
    "Annual": "https://whop.com/checkout/ch_vh8ijC9lK5VpMoK/",
    "One-time": "https://whop.com/checkout/ch_QHTZzhbssCzX0lH/",
}

HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}

STORAGE_ERRORS = (
    OSError,
    ValueError,
    sqlite3.DatabaseError,
    psycopg.Error,
)


def _config():
    if os.getenv("VIDA_CONNECT_ENABLED", "").lower() != "true":
        raise HTTPException(
            503,
            "Connect onboarding is not enabled",
        )

    secret = os.getenv("VIDA_CONNECT_ACTION_SECRET", "")
    issuer = os.getenv("VIDA_OIDC_ISSUER", "").rstrip("/")
    parsed = urlparse(issuer)

    client = os.getenv("VIDA_WHOP_OAUTH_CLIENT_ID", "")
    state_db = os.getenv("VIDA_WHOP_OAUTH_STATE_DB_PATH", "")
    links_db = os.getenv("VIDA_WHOP_DB_PATH", "")
    product = os.getenv("VIDA_WHOP_PRODUCT_ID", "")

    token_method = os.getenv(
        "VIDA_WHOP_OAUTH_TOKEN_AUTH_METHOD",
        "none",
    )

    if (
        len(secret) < 32
        or parsed.scheme != "https"
        or not parsed.hostname
        or parsed.netloc != parsed.hostname
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
        or not client.startswith("app_")
        or not product.startswith("prod_")
        or token_method not in {
            "client_secret_post",
            "client_secret_basic",
        }
        or not os.getenv("VIDA_WHOP_OAUTH_CLIENT_SECRET", "")
        or (
            not os.getenv("DATABASE_URL", "").strip()
            and not (state_db and links_db)
        )
    ):
        raise HTTPException(
            503,
            "Connect onboarding is not configured",
        )

    return secret, issuer, parsed.hostname, client, state_db, links_db


# Keep the stylesheet static and authorize only its exact hash in the CSP.
CONNECT_CSS = """
:root{color-scheme:dark;font-family:Inter,ui-sans-serif,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
*{box-sizing:border-box}
body{margin:0;min-height:100vh;background:radial-gradient(ellipse at 15% 8%,#164b3b 0,transparent 40%),radial-gradient(ellipse at 85% 95%,#153a42 0,transparent 38%),#071412;color:#eaf7f1;display:grid;place-items:center;padding:30px 16px}
main{width:min(100%,530px);border:1px solid #2d5147;background:linear-gradient(155deg,#112b27,#0b201e);border-radius:24px;padding:36px;box-shadow:0 24px 80px #0008}
.brand{display:flex;align-items:center;gap:13px;margin-bottom:32px}.mark{width:48px;height:48px;display:grid;place-items:center;border-radius:14px;background:linear-gradient(145deg,#39d998,#138c68);color:#05291d;font-weight:900;font-size:19px;letter-spacing:-1px}.brand-name{font-size:16px;font-weight:800;letter-spacing:.045em}.brand-sub{font-size:12px;color:#9abcb0;margin-top:3px}
.eyebrow{color:#72e5b3;font-size:11px;font-weight:800;letter-spacing:.17em;text-transform:uppercase;margin:0 0 12px}
h1{font-size:clamp(24px,5vw,32px);line-height:1.2;letter-spacing:-.035em;margin:0 0 15px;font-weight:800}
p{color:#b8d0c8;font-size:14px;line-height:1.75;margin:0 0 22px}
form{margin:22px 0 0}button{width:100%;border:0;border-radius:12px;padding:16px 20px;background:linear-gradient(105deg,#53e6aa,#2cc78c);color:#073025;font-weight:800;font-size:15px;cursor:pointer;transition:filter .15s,transform .15s}button:hover{filter:brightness(1.08);transform:translateY(-1px)}button:focus-visible,a:focus-visible{outline:3px solid #b4f9dc;outline-offset:3px}
a{color:#76edba;text-underline-offset:4px}a:hover{color:#c2ffe2}
form+p{border-top:1px solid #2b4a41;padding-top:23px;margin-top:27px}
.footer{font-size:12px;color:#83a99b;border-top:1px solid #29483f;padding-top:20px;margin-top:30px;display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap}
@media(max-width:480px){body{padding:16px}main{padding:25px 21px;border-radius:18px}.brand{margin-bottom:26px}}
@media(prefers-reduced-motion:reduce){button{transition:none}}
"""
CONNECT_CSS_HASH = base64.b64encode(hashlib.sha256(CONNECT_CSS.encode("utf-8")).digest()).decode("ascii")


def _page(
    body: str,
    *,
    action_origin: str = "'self'",
    status: int = 200,
):
    return HTMLResponse(
        '<!doctype html>'
        '<html lang="en" dir="ltr">'
        '<head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta name="theme-color" content="#071412">'
        '<title>Connect | VIDA EnergySystems Expert</title>'
        '<style>' + CONNECT_CSS + '</style></head>'
        '<body><main>'
        '<header class="brand"><span class="mark" aria-hidden="true">V</span>'
        '<div><div class="brand-name">VIDA ENERGY</div>'
        '<div class="brand-sub">EnergySystems Expert</div></div></header>'
        '<p class="eyebrow">Secure account connection</p>'
        + body
        + '<footer class="footer"><span>Protected account linking</span>'
        '<span>VIDA EnergySystems Expert</span></footer>'
        + '</main></body></html>',
        status_code=status,
        headers={
            **HEADERS,
            "Content-Security-Policy": (
                "default-src 'none'; "
                "style-src 'sha256-" + CONNECT_CSS_HASH + "'; "
                "base-uri 'none'; "
                "frame-ancestors 'none'; "
                "form-action " + action_origin
            ),
        },
    )


def _session(request: Request):
    secret, issuer, _, _, _, _ = _config()
    token = request.cookies.get(COOKIE, "")

    try:
        if len(token) > 8192:
            raise ValueError()

        payload = jwt.decode(
            token,
            secret,
            algorithms=["HS256"],
            issuer=ORIGIN,
            audience="vida-connect-browser",
            options={
                "require": [
                    "exp",
                    "iat",
                    "sub",
                    "state",
                    "csrf",
                ]
            },
        )

        if (
            payload.get("vida_issuer") != issuer
            or not isinstance(payload["sub"], str)
            or not payload["sub"]
        ):
            raise ValueError()

        return payload

    except (jwt.PyJWTError, ValueError, TypeError):
        raise HTTPException(
            400,
            "Connection expired; start Connect again in ChatGPT",
        ) from None


async def _confirmed(request: Request):
    """
    Validate the browser session and CSRF token.

    Accept the normal same-origin Origin header, a valid
    same-origin Referer when Origin is absent, or the
    observed Origin:null + Sec-Fetch-Site:same-origin case.

    The signed session and CSRF checks remain mandatory.
    """

    session = _session(request)

    form = await request.form()
    csrf = form.get("csrf", "")

    origin = request.headers.get("origin")
    referer = request.headers.get("referer", "")
    fetch_site = request.headers.get("sec-fetch-site")

    origin_valid = origin == ORIGIN

    referer_valid = (
        not origin
        and urlparse(referer).scheme == "https"
        and urlparse(referer).netloc == urlparse(ORIGIN).netloc
    )

    null_origin_valid = (
        origin == "null"
        and fetch_site == "same-origin"
    )

    valid_csrf = (
        isinstance(csrf, str)
        and secrets.compare_digest(
            csrf,
            session["csrf"],
        )
    )

    valid_source = (
        origin_valid
        or referer_valid
        or null_origin_valid
    )

    if not valid_source or not valid_csrf:
        raise HTTPException(
            status_code=403,
            detail="Invalid connection confirmation",
        )

    return session


def _form(session, path, label):
    return (
        '<form method="post" target="_top" action="'
        + path
        + '">'
        + '<input type="hidden" name="csrf" value="'
        + html.escape(session["csrf"], quote=True)
        + '">'
        + '<button type="submit">'
        + label
        + '</button></form>'
    )


def _checkout_links():
    return (
        "<p>"
        + " | ".join(
            '<a target="_top" rel="noopener noreferrer" href="'
            + url
            + '">Purchase '
            + label
            + "</a>"
            for label, url in CONNECT_CHECKOUTS.items()
        )
        + "</p>"
    )


@router.get("/start")
def start(
    state: str = "",
    session_token: str = "",
):
    secret, issuer, hostname, _, _, _ = _config()

    if (
        not state
        or len(state) > 2048
        or len(session_token) > 8192
    ):
        raise HTTPException(
            400,
            "Invalid Auth0 connection",
        )

    try:
        incoming = jwt.decode(
            session_token,
            secret,
            algorithms=["HS256"],
            issuer=hostname,
            audience="vida-connect-start",
            options={
                "require": [
                    "exp",
                    "sub",
                    "purpose",
                ]
            },
        )

        if (
            incoming["purpose"] != "vida-connect-start"
            or not isinstance(incoming["sub"], str)
            or not incoming["sub"]
            or incoming["exp"] > time.time() + 90
        ):
            raise ValueError()

    except (jwt.PyJWTError, TypeError, ValueError):
        raise HTTPException(
            400,
            "Invalid Auth0 connection",
        ) from None

    now = int(time.time())

    cookie = jwt.encode(
        {
            "iss": ORIGIN,
            "aud": "vida-connect-browser",
            "iat": now,
            "exp": now + 1800,
            "sub": incoming["sub"],
            "vida_issuer": issuer,
            "state": state,
            "csrf": secrets.token_urlsafe(32),
            "owner_login": (incoming.get("email_verified") is True
                            and (incoming.get("email") or "").strip().lower() in OWNER_EMAILS),
        },
        secret,
        algorithm="HS256",
    )

    # Auth0 state and identity never travel to Whop storefront.
    response = RedirectResponse(
        PURCHASE_URL,
        status_code=303,
        headers=HEADERS,
    )

    response.set_cookie(
        COOKIE,
        cookie,
        max_age=1800,
        secure=True,
        httponly=True,
        samesite="lax",
        path="/",
    )

    return response


@router.get("/continue")
async def continue_page(request: Request):
    if (
        not request.cookies.get(COOKIE)
        or request.query_params.get("ticket")
    ):
        from .connect_whop import connect_continue
        return await connect_continue(request)

    session = _session(request)

    return _page(
        '<h1>Continue connecting VIDA</h1>'
        '<p>If you started Connect from ChatGPT, '
        'continue to verify your Whop account and subscription. '
        'Only connect a Whop account you own.</p>'
        + _form(
            session,
            "/connect/whop/start",
            "Verify and connect my Whop account",
        )
        + '<p>If you do not have a subscription, choose a plan. '
        'Return here after purchase. '
        'If you have already purchased, do not pay again.</p>'
        + _checkout_links()
        + (_form(session, "/connect/owner-login", "Continue without payment verification")
           if session.get("owner_login") is True else "")
    )


@router.post("/whop/start")
async def start_whop(request: Request):
    session = await _confirmed(request)

    _, issuer, _, client, state_db, _ = _config()

    try:
        flow = await run_in_threadpool(
            issue_flow,
            state_db,
            issuer=issuer,
            subject=session["sub"],
        )

        url = authorization_url(
            client_id=client,
            redirect_uri=CALLBACK,
            state=flow.state,
            nonce=flow.nonce,
            code_verifier=flow.code_verifier,
            scopes="openid profile email",
        )

    except STORAGE_ERRORS:
        raise HTTPException(
            503,
            "Account linking temporarily unavailable",
        ) from None

    response = RedirectResponse(
        url,
        status_code=303,
        headers=HEADERS,
    )

    response.set_cookie(
        WHOP_COOKIE,
        flow.browser_binding,
        max_age=300,
        secure=True,
        httponly=True,
        samesite="lax",
        path="/",
    )

    return response


@router.get("/whop/callback")
async def whop_callback(request: Request):
    from .connect_whop import (
        _COOKIE as public_cookie,
        connect_callback,
    )

    if (
        request.cookies.get(public_cookie)
        or not request.cookies.get(COOKIE)
    ):
        return await connect_callback(request)

    session = _session(request)

    _, issuer, _, client, state_db, links_db = _config()

    state = request.query_params.get("state", "")
    code = request.query_params.get("code", "")

    if (
        not state
        or not code
        or request.query_params.get("error")
    ):
        raise HTTPException(
            400,
            "Whop login was not completed",
        )

    try:
        flow = await run_in_threadpool(
            consume_flow,
            state_db,
            state=state,
            browser_binding=request.cookies.get(
                WHOP_COOKIE,
                "",
            ),
        )

        if (
            flow.issuer != issuer
            or flow.subject != session["sub"]
        ):
            raise OAuthFlowRejected("FLOW_REJECTED")

        identity = await exchange_code_and_get_identity(
            client_id=client,
            redirect_uri=CALLBACK,
            code=code,
            code_verifier=flow.code_verifier,
        )

        await run_in_threadpool(
            initialize,
            links_db,
        )

        await run_in_threadpool(
            link_verified_accounts,
            links_db,
            AuthenticatedVidaUser(
                issuer,
                session["sub"],
                verified=True,
            ),
            VerifiedWhopUser(
                identity.user_id,
                verified=True,
            ),
        )

    except IdentityLinkRejected:
        raise HTTPException(
            409,
            "Account already linked to a different identity",
        ) from None

    except (OAuthFlowRejected, WhopOAuthError):
        raise HTTPException(
            400,
            "Invalid or expired Whop login; restart Connect",
        ) from None

    except STORAGE_ERRORS:
        raise HTTPException(
            503,
            "Account linking temporarily unavailable",
        ) from None

    response = await _finish(session)

    response.delete_cookie(
        WHOP_COOKIE,
        path="/",
        secure=True,
        httponly=True,
        samesite="lax",
    )

    return response


@router.post("/owner-login")
async def owner_login(request: Request):
    session = await _confirmed(request)
    if session.get("owner_login") is not True:
        raise HTTPException(403, "Owner login is not available for this account")
    return await _finish(session, owner_login=True)


@router.post("/finish")
async def finish(request: Request):
    return await _finish(
        await _confirmed(request)
    )


async def _finish(session, *, owner_login=False):
    secret, issuer, hostname, _, _, _ = _config()

    principal = SimpleNamespace(
        issuer=issuer,
        subject=session["sub"],
        auth_type="oidc",
    )

    try:
        if not (owner_login and session.get("owner_login") is True):
            await run_in_threadpool(
                enforce_premium_for_principal,
                principal,
            )

    except PremiumRequired as exc:
        unavailable = str(exc) in {
            "SUBSCRIPTION_CHECK_UNAVAILABLE",
            "WHOP_PLAN_NOT_CONFIGURED",
            "PREMIUM_NOT_CONFIGURED_OR_UNAUTHENTICATED",
        }

        if unavailable:
            return _page(
                '<h1>Subscription verification is temporarily unavailable</h1>'
                '<p>You do not need to pay again. <span lang="fa" dir="rtl">نیازی به پرداخت مجدد نیست</span></p>'
                + _form(
                    session,
                    "/connect/finish",
                    "Check again",
                ),
                status=503,
            )

        return _page(
            '<h1>Active subscription not verified</h1>'
            '<p>Use the same linked Whop account to purchase, '
            'then check your subscription again.</p>'
            + _checkout_links()
            + _form(
                session,
                "/connect/finish",
                "I have paid; check again",
            ),
            status=403,
        )

    now = int(time.time())

    token = jwt.encode(
        {
            "iss": ORIGIN,
            "sub": session["sub"],
            "iat": now,
            "exp": now + 60,
            "state": session["state"],
            "purpose": "vida-connect-complete",
            "access_verified": not owner_login,
            "owner_login": owner_login,
        },
        secret,
        algorithm="HS256",
    )

    # POST the proof without putting it in browser history.
    target = (
        "https://"
        + hostname
        + "/continue?"
        + urlencode({
            "state": session["state"],
        })
    )

    response = _page(
        '<h1>Access verified</h1>'
        '<form method="post" target="_top" action="'
        + html.escape(target, quote=True)
        + '">'
        + '<input type="hidden" name="session_token" value="'
        + html.escape(token, quote=True)
        + '">'
        + '<button type="submit">'
        'Complete connection to ChatGPT'
        '</button></form>',
        # Chrome also checks form-action on the Auth0 redirect to ChatGPT.
        # Keep both destinations explicit; never allow arbitrary HTTPS hosts.
        action_origin="https://" + hostname + " https://chatgpt.com",
    )

    response.delete_cookie(
        COOKIE,
        path="/",
        secure=True,
        httponly=True,
        samesite="lax",
    )

    return response
