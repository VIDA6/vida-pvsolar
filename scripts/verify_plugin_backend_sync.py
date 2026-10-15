from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import __version__
from app.plugin_compatibility import (
    CONTRACT_VERSION,
    PLUGIN_BASELINE,
    REQUIRED_BACKEND_TOOLS,
    compatibility_payload,
)


def inspect_plugin_zip(path: Path) -> dict[str, object]:
    raw = path.read_bytes()
    sha256 = hashlib.sha256(raw).hexdigest()
    with zipfile.ZipFile(path) as archive:
        bad = archive.testzip()
        if bad is not None:
            raise ValueError(f"PLUGIN_ZIP_INTEGRITY_FAILED:{bad}")
        files = [name for name in archive.namelist() if not name.endswith("/")]
        skill_files = [
            name for name in files
            if name.endswith("/SKILL.md") or name == "SKILL.md"
        ]

        plugin_candidates = [
            name for name in files
            if name == "plugin.json" or name.endswith("/plugin.json")
        ]
        root_candidates = [
            name
            for name in plugin_candidates
            if "/.codex-plugin/" not in name
        ]
        root_plugin = (
            min(root_candidates, key=lambda name: (name.count("/"), len(name)))
            if root_candidates
            else None
        )
        if root_plugin is None:
            raise ValueError("PLUGIN_ROOT_MANIFEST_MISSING")
        plugin = json.loads(archive.read(root_plugin).decode("utf-8"))

        app_candidates = [
            name for name in files
            if name == ".app.json" or name.endswith("/.app.json")
        ]
        app_json = None
        if app_candidates:
            app_json = json.loads(
                archive.read(app_candidates[0]).decode("utf-8")
            )

        mcp_urls: set[str] = set()
        for name in files:
            if not (name.endswith("/mcp.json") or name.endswith("/.mcp.json")):
                continue
            try:
                payload = json.loads(archive.read(name).decode("utf-8"))
            except Exception:
                continue
            servers = payload.get("mcpServers", {})
            if isinstance(servers, dict):
                for server in servers.values():
                    if isinstance(server, dict) and server.get("url"):
                        mcp_urls.add(str(server["url"]).rstrip("/"))

    return {
        "filename": path.name,
        "sha256": sha256,
        "file_count": len(files),
        "skill_count": len(skill_files),
        "version": plugin.get("version"),
        "name": plugin.get("name"),
        "author_url": (plugin.get("author") or {}).get("url"),
        "homepage": plugin.get("homepage"),
        "mcp_urls": sorted(mcp_urls),
        "app_json": app_json,
    }


def _json_contains(value: object, needle: str) -> bool:
    if isinstance(value, str):
        return value == needle
    if isinstance(value, dict):
        return any(
            _json_contains(key, needle) or _json_contains(item, needle)
            for key, item in value.items()
        )
    if isinstance(value, list):
        return any(_json_contains(item, needle) for item in value)
    return False


def validate_plugin_zip(
    path: Path,
    *,
    baseline: dict[str, object] | None = None,
) -> dict[str, object]:
    baseline = dict(PLUGIN_BASELINE if baseline is None else baseline)
    inspected = inspect_plugin_zip(path)

    checks = {
        "sha256": inspected["sha256"] == baseline["sha256"],
        "file_count": inspected["file_count"] == baseline["file_count"],
        "skill_count": inspected["skill_count"] == baseline["skill_count"],
        "version": inspected["version"] == baseline["version"],
        "app_id": _json_contains(
            inspected["app_json"],
            str(baseline["app_id"]),
        ),
        "author_url": inspected["author_url"] == baseline["author_url"],
        "homepage": inspected["homepage"] == baseline["homepage"],
        "mcp_url": inspected["mcp_urls"] == [str(baseline["mcp_url"]).rstrip("/")],
    }
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise ValueError(
            "PLUGIN_BASELINE_MISMATCH:" + ",".join(sorted(failed))
        )
    return {
        "status": "PASS",
        "baseline": baseline,
        "inspected": {
            key: value
            for key, value in inspected.items()
            if key != "app_json"
        },
        "checks": checks,
    }


def validate_backend_context(
    payload: dict,
    *,
    expected_commit: str | None = None,
) -> dict[str, object]:
    if payload.get("contract_version") != CONTRACT_VERSION:
        raise ValueError("PLUGIN_BACKEND_CONTRACT_VERSION_MISMATCH")

    baseline = payload.get("plugin_baseline")
    if not isinstance(baseline, dict):
        raise ValueError("PLUGIN_BASELINE_CONTEXT_MISSING")
    for key in ("version", "sha256", "skill_count", "file_count", "app_id"):
        if baseline.get(key) != PLUGIN_BASELINE[key]:
            raise ValueError(f"PLUGIN_BASELINE_CONTEXT_MISMATCH:{key}")

    backend = payload.get("backend")
    if not isinstance(backend, dict):
        raise ValueError("PLUGIN_BACKEND_CONTEXT_MISSING")
    if backend.get("version") != __version__:
        raise ValueError(
            f"PLUGIN_BACKEND_VERSION_MISMATCH:{backend.get('version')!r}"
        )
    tools = backend.get("mcp_tool_names")
    if list(tools or []) != list(REQUIRED_BACKEND_TOOLS):
        raise ValueError("PLUGIN_BACKEND_TOOL_SURFACE_MISMATCH")

    compatibility = payload.get("compatibility")
    if not isinstance(compatibility, dict):
        raise ValueError("PLUGIN_BACKEND_COMPATIBILITY_MISSING")
    if compatibility.get("state") != "SOURCE_COMPATIBLE":
        raise ValueError(
            f"PLUGIN_BACKEND_INCOMPATIBLE:{compatibility.get('state')!r}"
        )

    build = backend.get("build") or {}
    reported_commit = str(build.get("source_commit") or "UNVERIFIED")
    if expected_commit is not None:
        if reported_commit == "UNVERIFIED":
            raise ValueError("PLUGIN_BACKEND_COMMIT_UNVERIFIED")
        if reported_commit != expected_commit:
            raise ValueError(
                f"PLUGIN_BACKEND_COMMIT_MISMATCH:{reported_commit}:"
                f"{expected_commit}"
            )

    return {
        "status": "PASS",
        "plugin_version": baseline["version"],
        "backend_version": backend["version"],
        "mcp_tool_count": backend["mcp_tool_count"],
        "reported_commit": reported_commit,
        "expected_commit": expected_commit,
    }


def fetch_backend_context(
    base_url: str,
    *,
    timeout: float = 10.0,
) -> dict:
    url = base_url.rstrip("/") + "/v1/plugin/context"
    headers = {"Accept": "application/json"}
    token = os.getenv("VIDA_PLUGIN_SYNC_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(url, headers=headers)
    with urlopen(request, timeout=timeout) as response:
        if response.status != 200:
            raise ValueError(f"PLUGIN_BACKEND_HTTP_{response.status}")
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("PLUGIN_BACKEND_CONTEXT_NOT_OBJECT")
    return payload


def git_source_state() -> dict[str, object]:
    try:
        head = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        status = subprocess.check_output(
            ["git", "status", "--porcelain"],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        return {
            "base_commit": head,
            "dirty": bool(status),
            "state": "DIRTY_WORKTREE" if status else "COMMITTED_SOURCE",
        }
    except Exception:
        return {
            "base_commit": "UNVERIFIED",
            "dirty": None,
            "state": "GIT_UNAVAILABLE",
        }


def source_release_record() -> dict[str, object]:
    payload = compatibility_payload()
    source = git_source_state()
    return {
        "contract_version": CONTRACT_VERSION,
        "source": source,
        "generated_from_source_commit": source["base_commit"],
        "source_tree_dirty": source["dirty"],
        "releaseable_source_snapshot": source["dirty"] is False,
        "plugin_baseline": payload["plugin_baseline"],
        "backend_target": {
            "version": payload["backend"]["version"],
            "mcp_tool_count": payload["backend"]["mcp_tool_count"],
            "mcp_tool_names": payload["backend"]["mcp_tool_names"],
            "feature_counts": payload["backend"]["feature_counts"],
        },
        "deployment": {
            "url": PLUGIN_BASELINE["mcp_url"],
            "verified": False,
            "note": (
                "Set verified=true only after the live plugin context and "
                "release provenance both report the intended commit."
            ),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify Vida plugin 1.0.4 baseline and backend compatibility."
    )
    parser.add_argument("--plugin-zip", type=Path)
    parser.add_argument("--backend-url")
    parser.add_argument("--expected-commit")
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--write-release-record", action="store_true")
    args = parser.parse_args()

    result: dict[str, object] = {
        "source": source_release_record(),
    }
    try:
        if args.plugin_zip:
            result["plugin_zip"] = validate_plugin_zip(args.plugin_zip)
        if args.backend_url:
            result["backend"] = validate_backend_context(
                fetch_backend_context(
                    args.backend_url,
                    timeout=args.timeout,
                ),
                expected_commit=args.expected_commit,
            )
        if args.write_release_record:
            target = ROOT / "release" / "plugin-backend-compatibility.json"
            target.write_text(
                json.dumps(
                    result["source"],
                    ensure_ascii=False,
                    indent=2,
                    sort_keys=True,
                ) + "\n",
                encoding="utf-8",
            )
            result["release_record"] = str(target.relative_to(ROOT))
    except Exception as exc:
        print(json.dumps({"status": "FAIL", "reason": str(exc)}, indent=2))
        return 1

    print(json.dumps({"status": "PASS", **result}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
