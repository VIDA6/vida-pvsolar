from unittest.mock import patch
import pytest
from app.services.whop_webhook_verify import verify_whop_webhook, WhopWebhookRejected

def test_missing_secret_rejected():
    with pytest.raises(WhopWebhookRejected):
        verify_whop_webhook(b'{}', {}, "")

def test_empty_body_rejected():
    with pytest.raises(WhopWebhookRejected):
        verify_whop_webhook(b'', {}, "whsec_fake")

def test_oversized_body_rejected():
    with pytest.raises(WhopWebhookRejected):
        verify_whop_webhook(b'x' * (1024*1024+1), {}, "whsec_fake")

def test_bad_signature_rejected():
    with pytest.raises(WhopWebhookRejected):
        verify_whop_webhook(b'{"type":"test"}', {}, "whsec_fake")

def test_verified_dict_accepted():
    with patch("app.services.whop_webhook_verify.Webhook") as wh:
        wh.return_value.verify.return_value={"type":"membership.went_valid","data":{"id":"mem_1"}}
        assert verify_whop_webhook(b'{"type":"membership.went_valid"}', {}, "whsec_fake")["type"]=="membership.went_valid"
        wh.return_value.verify.assert_called_once()

def test_verified_non_object_rejected():
    with patch("app.services.whop_webhook_verify.Webhook") as wh:
        wh.return_value.verify.return_value=[]
        with pytest.raises(WhopWebhookRejected):
            verify_whop_webhook(b'[]', {}, "whsec_fake")
