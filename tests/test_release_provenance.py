import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.build_info import current_build_info
from app.main import app


client = TestClient(app)


def _clear_provenance_env(monkeypatch):
    for name in (
        "VIDA_GIT_SHA",
        "RENDER_GIT_COMMIT",
        "GITHUB_SHA",
        "VIDA_GIT_BRANCH",
        "RENDER_GIT_BRANCH",
        "GITHUB_REF_NAME",
        "VIDA_BUILD_ID",
        "RENDER_DEPLOY_ID",
        "GITHUB_RUN_ID",
        "VIDA_BUILD_TIMESTAMP",
        "RENDER_BUILD_TIMESTAMP",
    ):
        monkeypatch.delenv(name, raising=False)


def test_build_info_is_explicitly_unverified_without_runtime_metadata(monkeypatch):
    _clear_provenance_env(monkeypatch)
    info = current_build_info()
    assert info.source_commit == "UNVERIFIED"
    assert info.source_branch == "UNVERIFIED"
    assert info.build_id == "UNVERIFIED"
    assert info.build_timestamp == "UNVERIFIED"
    assert info.commit_source == "none"


def test_build_info_prefers_explicit_build_metadata_over_provider_fallback(monkeypatch):
    _clear_provenance_env(monkeypatch)
    monkeypatch.setenv("RENDER_GIT_COMMIT", "render-sha")
    monkeypatch.setenv("RENDER_GIT_BRANCH", "main")
    monkeypatch.setenv("RENDER_DEPLOY_ID", "render-deploy")
    monkeypatch.setenv("VIDA_GIT_SHA", "built-sha")
    monkeypatch.setenv("VIDA_GIT_BRANCH", "hardening")
    monkeypatch.setenv("VIDA_BUILD_ID", "ci-123")
    monkeypatch.setenv("VIDA_BUILD_TIMESTAMP", "2026-10-03T18:00:00Z")

    info = current_build_info()
    assert info.source_commit == "built-sha"
    assert info.source_branch == "hardening"
    assert info.build_id == "ci-123"
    assert info.build_timestamp == "2026-10-03T18:00:00Z"
    assert info.commit_source == "VIDA_GIT_SHA"


def test_build_info_uses_render_runtime_commit_when_image_has_no_embedded_sha(monkeypatch):
    _clear_provenance_env(monkeypatch)
    monkeypatch.setenv("RENDER_GIT_COMMIT", "render-live-sha")
    monkeypatch.setenv("RENDER_GIT_BRANCH", "main")
    monkeypatch.setenv("RENDER_DEPLOY_ID", "dep-1")
    info = current_build_info()
    assert info.source_commit == "render-live-sha"
    assert info.source_branch == "main"
    assert info.build_id == "dep-1"
    assert info.commit_source == "RENDER_GIT_COMMIT"


def test_health_reports_runtime_build_provenance(monkeypatch):
    _clear_provenance_env(monkeypatch)
    monkeypatch.setenv("VIDA_GIT_SHA", "abc123")
    monkeypatch.setenv("VIDA_GIT_BRANCH", "vida-v1.1.0-rc2-hardening")
    monkeypatch.setenv("VIDA_BUILD_ID", "build-9")
    payload = client.get("/health").json()
    assert payload["ok"] is True
    assert payload["build"]["source_commit"] == "abc123"
    assert payload["build"]["source_branch"] == "vida-v1.1.0-rc2-hardening"
    assert payload["build"]["build_id"] == "build-9"


def test_all_generated_release_json_files_are_valid_json():
    root = Path(__file__).resolve().parents[1]
    names = (
        "manifest.json",
        "acceptance.json",
        "FINAL_AUDIT.json",
        "implementation-proof.json",
        "feature-matrix.json",
        "professional-audit.json",
        "master-engineering-matrix.json",
        "professional-maturity-matrix.json",
    )
    for name in names:
        with (root / "release" / name).open(encoding="utf-8") as handle:
            parsed = json.load(handle)
        assert isinstance(parsed, (dict, list)), name


def test_live_provenance_verifier_rejects_mismatch_and_accepts_exact_sha():
    from scripts.verify_live_provenance import validate_health_payload

    payload = {
        "ok": True,
        "version": "1.1.0-rc2",
        "build": {
            "source_commit": "abc123",
            "source_branch": "main",
            "build_id": "dep-1",
        },
    }
    result = validate_health_payload(
        payload,
        expected_sha="abc123",
        expected_version="1.1.0-rc2",
    )
    assert result["status"] == "PASS"
    assert result["reported_sha"] == "abc123"

    import pytest
    with pytest.raises(ValueError, match="LIVE_COMMIT_MISMATCH"):
        validate_health_payload(payload, expected_sha="different")


def test_docker_and_ci_embed_and_verify_commit_provenance():
    root = Path(__file__).resolve().parents[1]
    dockerfile = (root / "Dockerfile").read_text(encoding="utf-8")
    workflow = (root / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")

    assert 'ARG VIDA_GIT_SHA=""' in dockerfile
    assert 'org.opencontainers.image.revision="${VIDA_GIT_SHA}"' in dockerfile
    assert '--build-arg VIDA_GIT_SHA="$GITHUB_SHA"' in workflow
    assert 'build.get("source_commit") == os.environ["GITHUB_SHA"]' in workflow
    assert 'backend.get("build", {}).get("source_commit") == os.environ["GITHUB_SHA"]' in workflow
