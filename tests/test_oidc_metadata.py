from __future__ import annotations

import pytest

from scripts.verify_oidc_metadata import validate_authorization_server_metadata


ISSUER = "https://issuer.example.com"
JWKS = "https://issuer.example.com/.well-known/jwks.json"


def good_metadata() -> dict:
    return {
        "issuer": ISSUER,
        "authorization_endpoint": "https://issuer.example.com/authorize",
        "token_endpoint": "https://issuer.example.com/token",
        "jwks_uri": JWKS,
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "id_token_signing_alg_values_supported": ["RS256"],
    }


def test_oauth21_metadata_requires_authorization_code_and_pkce_s256():
    result = validate_authorization_server_metadata(
        good_metadata(),
        expected_issuer=ISSUER,
        expected_jwks_url=JWKS,
    )
    assert result["status"] == "PASS"
    assert result["authorization_code"] is True
    assert result["pkce_s256"] is True


@pytest.mark.parametrize(
    ("field", "value", "error"),
    [
        ("issuer", "https://evil.example", "OIDC_ISSUER_MISMATCH"),
        (
            "authorization_endpoint",
            "http://issuer.example.com/authorize",
            "OIDC_AUTHORIZATION_ENDPOINT_MUST_BE_HTTPS",
        ),
        (
            "token_endpoint",
            "http://issuer.example.com/token",
            "OIDC_TOKEN_ENDPOINT_MUST_BE_HTTPS",
        ),
        ("jwks_uri", "https://evil.example/jwks", "OIDC_JWKS_URI_MISMATCH"),
        (
            "response_types_supported",
            ["token"],
            "OIDC_AUTHORIZATION_CODE_RESPONSE_TYPE_REQUIRED",
        ),
        (
            "grant_types_supported",
            ["client_credentials"],
            "OIDC_AUTHORIZATION_CODE_GRANT_REQUIRED",
        ),
        (
            "code_challenge_methods_supported",
            ["plain"],
            "OIDC_PKCE_S256_REQUIRED",
        ),
    ],
)
def test_oauth21_metadata_fails_closed(field, value, error):
    payload = good_metadata()
    payload[field] = value
    with pytest.raises(ValueError, match=error):
        validate_authorization_server_metadata(
            payload,
            expected_issuer=ISSUER,
            expected_jwks_url=JWKS,
        )


def test_symmetric_only_id_token_algorithms_are_rejected():
    payload = good_metadata()
    payload["id_token_signing_alg_values_supported"] = ["HS256"]
    with pytest.raises(
        ValueError,
        match="OIDC_ASYMMETRIC_SIGNING_ALGORITHM_REQUIRED",
    ):
        validate_authorization_server_metadata(
            payload,
            expected_issuer=ISSUER,
            expected_jwks_url=JWKS,
        )
