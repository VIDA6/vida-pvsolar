"""Tests for strictly authenticated and issuer-bound premium exceptions."""
from pathlib import Path
import pytest
from app.services.whop_premium_gate import PremiumGateConfig, PremiumRequired, require_premium

@pytest.fixture
def cfg(tmp_path, monkeypatch):
    monkeypatch.setenv("VIDA_PREMIUM_ALLOWLIST_SUBJECTS", "https://issuer.test|auth0|approved")
    return PremiumGateConfig(tmp_path / "absent.sqlite", "", "", "", enabled=True)

def test_verified_subject_allowed(cfg):
    require_premium("https://issuer.test", "auth0|approved", True, cfg)

def test_anonymous_cannot_use_allowlist(cfg):
    with pytest.raises(PremiumRequired):
        require_premium("https://issuer.test", "auth0|approved", False, cfg)

def test_other_issuer_cannot_reuse_subject(cfg):
    with pytest.raises(PremiumRequired):
        require_premium("https://evil.test", "auth0|approved", True, cfg)

def test_other_subject_still_requires_subscription(cfg):
    with pytest.raises(PremiumRequired):
        require_premium("https://issuer.test", "auth0|other", True, cfg)

def test_empty_subject_is_denied(cfg):
    with pytest.raises(PremiumRequired):
        require_premium("https://issuer.test", "", True, cfg)
