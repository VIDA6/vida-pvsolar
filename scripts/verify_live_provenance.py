from __future__ import annotations

import argparse
import json
import sys
from urllib.request import Request, urlopen


def validate_health_payload(
    payload: dict,
    *,
    expected_sha: str,
    expected_version: str | None = None,
) -> dict:
    if payload.get("ok") is not True:
        raise ValueError("LIVE_HEALTH_NOT_OK")
    if expected_version is not None and payload.get("version") != expected_version:
        raise ValueError(
            f"LIVE_VERSION_MISMATCH:{payload.get('version')!r}!={expected_version!r}"
        )
    build = payload.get("build")
    if not isinstance(build, dict):
        raise ValueError("LIVE_BUILD_PROVENANCE_MISSING")
    reported = str(build.get("source_commit") or "").strip()
    if not reported or reported == "UNVERIFIED":
        raise ValueError("LIVE_COMMIT_UNVERIFIED")
    if reported != expected_sha:
        raise ValueError(f"LIVE_COMMIT_MISMATCH:{reported}!={expected_sha}")
    return {
        "status": "PASS",
        "expected_sha": expected_sha,
        "reported_sha": reported,
        "version": payload.get("version"),
        "build_id": build.get("build_id"),
        "source_branch": build.get("source_branch"),
    }


def fetch_health(url: str, timeout: float) -> dict:
    target = url.rstrip("/") + "/health"
    request = Request(target, headers={"Accept": "application/json"})
    with urlopen(request, timeout=timeout) as response:
        if response.status != 200:
            raise ValueError(f"LIVE_HEALTH_HTTP_{response.status}")
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("LIVE_HEALTH_INVALID_JSON_OBJECT")
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify that a live Vida PVSolar deployment reports the intended Git commit."
    )
    parser.add_argument("--url", required=True)
    parser.add_argument("--expected-sha", required=True)
    parser.add_argument("--expected-version")
    parser.add_argument("--timeout", type=float, default=10.0)
    args = parser.parse_args()

    try:
        result = validate_health_payload(
            fetch_health(args.url, args.timeout),
            expected_sha=args.expected_sha,
            expected_version=args.expected_version,
        )
    except Exception as exc:
        print(json.dumps({"status": "FAIL", "reason": str(exc)}, indent=2))
        return 1

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
