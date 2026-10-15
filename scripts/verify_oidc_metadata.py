from __future__ import annotations

import argparse
import json
from urllib.request import Request, urlopen


def validate_authorization_server_metadata(
    payload: dict,
    *,
    expected_issuer: str,
    expected_jwks_url: str,
) -> dict[str, object]:
    issuer = str(payload.get("issuer") or "").rstrip("/")
    if issuer != expected_issuer.rstrip("/"):
        raise ValueError(
            f"OIDC_ISSUER_MISMATCH:{issuer!r}!={expected_issuer.rstrip('/')!r}"
        )

    authorization_endpoint = str(payload.get("authorization_endpoint") or "")
    token_endpoint = str(payload.get("token_endpoint") or "")
    jwks_uri = str(payload.get("jwks_uri") or "")
    if not authorization_endpoint.startswith("https://"):
        raise ValueError("OIDC_AUTHORIZATION_ENDPOINT_MUST_BE_HTTPS")
    if not token_endpoint.startswith("https://"):
        raise ValueError("OIDC_TOKEN_ENDPOINT_MUST_BE_HTTPS")
    if jwks_uri != expected_jwks_url:
        raise ValueError(
            f"OIDC_JWKS_URI_MISMATCH:{jwks_uri!r}!={expected_jwks_url!r}"
        )

    response_types = {str(x) for x in payload.get("response_types_supported", [])}
    if "code" not in response_types:
        raise ValueError("OIDC_AUTHORIZATION_CODE_RESPONSE_TYPE_REQUIRED")

    grants = {str(x) for x in payload.get("grant_types_supported", [])}
    if "authorization_code" not in grants:
        raise ValueError("OIDC_AUTHORIZATION_CODE_GRANT_REQUIRED")

    pkce = {str(x) for x in payload.get("code_challenge_methods_supported", [])}
    if "S256" not in pkce:
        raise ValueError("OIDC_PKCE_S256_REQUIRED")

    signing_algs = {
        str(x) for x in payload.get("id_token_signing_alg_values_supported", [])
    }
    if signing_algs and not signing_algs & {
        "RS256", "RS384", "RS512",
        "PS256", "PS384", "PS512",
        "ES256", "ES384", "ES512",
        "EdDSA",
    }:
        raise ValueError("OIDC_ASYMMETRIC_SIGNING_ALGORITHM_REQUIRED")

    return {
        "status": "PASS",
        "issuer": issuer,
        "authorization_endpoint": authorization_endpoint,
        "token_endpoint": token_endpoint,
        "jwks_uri": jwks_uri,
        "authorization_code": True,
        "pkce_s256": True,
    }


def fetch_json(url: str, *, timeout: float = 10.0) -> dict:
    request = Request(url, headers={"Accept": "application/json"})
    with urlopen(request, timeout=timeout) as response:
        if response.status != 200:
            raise ValueError(f"OIDC_METADATA_HTTP_{response.status}")
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("OIDC_METADATA_NOT_OBJECT")
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Verify an OAuth/OIDC authorization server used by Vida exposes "
            "authorization-code flow with PKCE S256."
        )
    )
    parser.add_argument("--metadata-url", required=True)
    parser.add_argument("--issuer", required=True)
    parser.add_argument("--jwks-url", required=True)
    parser.add_argument("--timeout", type=float, default=10.0)
    args = parser.parse_args()

    try:
        result = validate_authorization_server_metadata(
            fetch_json(args.metadata_url, timeout=args.timeout),
            expected_issuer=args.issuer,
            expected_jwks_url=args.jwks_url,
        )
    except Exception as exc:
        print(json.dumps({"status": "FAIL", "reason": str(exc)}, indent=2))
        return 1

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
