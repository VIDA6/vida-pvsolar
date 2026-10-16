"""Server-side Whop OAuth 2.1 PKCE exchange and verified userinfo lookup.

Do not log tokens or raw response bodies. The verified Whop identity comes from
userinfo fetched using the newly exchanged access token, never from query params.
"""
from __future__ import annotations

import base64
import hashlib
import secrets
import os
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx

AUTHORIZE_URL = "https://api.whop.com/oauth/authorize"
TOKEN_URL = "https://api.whop.com/oauth/token"
USERINFO_URL = "https://api.whop.com/oauth/userinfo"


class WhopOAuthError(ValueError):
    pass


@dataclass(frozen=True)
class WhopOAuthIdentity:
    user_id: str
    verified: bool = True


def generate_pkce_verifier() -> str:
    return secrets.token_urlsafe(48)


def pkce_challenge(verifier: str) -> str:
    if not 43 <= len(verifier) <= 128 or not verifier.isascii():
        raise WhopOAuthError("Invalid PKCE verifier")
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")


def authorization_url(*, client_id: str, redirect_uri: str, state: str, nonce: str, code_verifier: str, scopes: str | None = None) -> str:
    if not all((client_id.startswith("app_"), redirect_uri.startswith("https://"), state, nonce)):
        raise WhopOAuthError("Invalid OAuth configuration")
    params = {
        "response_type": "code", "client_id": client_id,
        "redirect_uri": redirect_uri, "scope": scopes or os.getenv("VIDA_WHOP_OAUTH_SCOPES", "openid profile"),
        "state": state, "nonce": nonce,
        "code_challenge": pkce_challenge(code_verifier),
        "code_challenge_method": "S256",
    }
    return AUTHORIZE_URL + "?" + urlencode(params)


async def exchange_code_and_get_identity(
    *, client_id: str, redirect_uri: str, code: str, code_verifier: str,
    transport: httpx.AsyncBaseTransport | None = None,
) -> WhopOAuthIdentity:
    """Fail closed on any non-200 response, malformed JSON, or missing user ID.

    Whop's published PKCE example exchanges client_id and code_verifier,
    without client_secret in the token request.
    """
    if not client_id.startswith("app_") or not redirect_uri.startswith("https://") or not code or len(code) > 4096:
        raise WhopOAuthError("Invalid OAuth exchange inputs")
    pkce_challenge(code_verifier)
    method = os.getenv("VIDA_WHOP_OAUTH_TOKEN_AUTH_METHOD", "none")
    secret = os.getenv("VIDA_WHOP_OAUTH_CLIENT_SECRET", "")
    if method not in {"none", "client_secret_basic", "client_secret_post"}:
        raise WhopOAuthError("Unsupported Whop token authentication method")
    if method != "none" and not secret:
        raise WhopOAuthError("Whop confidential client secret is not configured")
    try:
        async with httpx.AsyncClient(timeout=8.0, follow_redirects=False, transport=transport) as client:
            token_body = {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
                "client_id": client_id,
                "code_verifier": code_verifier,
            }
            # Preserve existing public PKCE clients. Confidential clients must
            # explicitly select the method advertised by their provider.
            auth = None
            if method in {"client_secret_basic", "client_secret_post"}:
                if method == "client_secret_basic":
                    auth = httpx.BasicAuth(client_id, secret)
                else:
                    token_body["client_secret"] = secret
            response = await client.post(TOKEN_URL, json=token_body, auth=auth)
            if response.status_code != 200:
                raise WhopOAuthError("Whop token exchange rejected")
            payload = response.json()
            if not isinstance(payload, dict) or payload.get("token_type", "").lower() != "bearer":
                raise WhopOAuthError("Invalid Whop token response")
            token = payload.get("access_token")
            if not isinstance(token, str) or not token or len(token) > 8192:
                raise WhopOAuthError("Invalid Whop access token")
            user_response = await client.get(USERINFO_URL, headers={"Authorization": f"Bearer {token}"})
            if user_response.status_code != 200:
                raise WhopOAuthError("Whop userinfo rejected")
            user = user_response.json()
            subject = user.get("sub") if isinstance(user, dict) else None
            if not isinstance(subject, str) or not subject.startswith("user_") or len(subject) > 256:
                raise WhopOAuthError("Invalid Whop user identity")
            return WhopOAuthIdentity(user_id=subject)
    except (httpx.HTTPError, ValueError, TypeError, AttributeError) as exc:
        if isinstance(exc, WhopOAuthError):
            raise
        raise WhopOAuthError("Whop OAuth verification failed") from None

