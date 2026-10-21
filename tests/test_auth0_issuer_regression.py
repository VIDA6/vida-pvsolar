from __future__ import annotations

import asyncio
import time
from dataclasses import replace
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app.auth import OIDCTokenVerifier
from app.config import Settings

ISSUER = "https://dev-4vy5lhugkcnacnvv.us.auth0.com/"
RESOURCE = "https://vida-pvsolar.onrender.com/mcp"


def test_settings_preserve_exact_configured_issuer(monkeypatch):
    monkeypatch.setenv("VIDA_OIDC_ISSUER", "  " + ISSUER + "  ")
    assert Settings().oidc_issuer == ISSUER


@pytest.mark.parametrize("case", ["valid", "wrong_issuer", "wrong_audience", "expired", "wrong_signature"])
def test_auth0_issuer_verification_fails_closed(case, monkeypatch, caplog):
    monkeypatch.setenv("VIDA_OIDC_ISSUER", ISSUER)
    settings = replace(
        Settings(), environment="test", auth_mode="oidc",
        oidc_jwks_url=ISSUER + ".well-known/jwks.json",
        oidc_audience=RESOURCE, mcp_resource_url=RESOURCE,
    )
    verifier = OIDCTokenVerifier(settings, audience=RESOURCE, resource=RESOURCE)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(verifier._jwks, "get_signing_key_from_jwt",
                        lambda token: SimpleNamespace(key=key.public_key()))
    now = int(time.time())
    claims = {"iss": ISSUER, "sub": "test-user", "aud": RESOURCE,
              "iat": now, "exp": now + 600}
    if case == "wrong_issuer":
        claims["iss"] = ISSUER.rstrip("/")
    if case == "wrong_audience":
        claims["aud"] = "https://other.example/mcp"
    if case == "expired":
        claims["exp"] = now - 600
    signing_key = (rsa.generate_private_key(public_exponent=65537, key_size=2048)
                   if case == "wrong_signature" else key)
    token = jwt.encode(claims, signing_key, algorithm="RS256", headers={"kid": "test"})
    result = asyncio.run(verifier.decode_claims(token))
    assert (result is not None) == (case == "valid")
    if case != "valid":
        assert "oidc_token_rejected reason=" in caplog.text
        assert token not in caplog.text
        assert "test-user" not in caplog.text
