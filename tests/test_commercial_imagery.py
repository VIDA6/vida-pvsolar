import os
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from app.services import commercial_imagery as m

class ImageryTests(unittest.TestCase):
    def req(self, **kw):
        return m.ImagerySearchRequest(bbox=[54.23,31.88,54.24,31.90], **kw)
    def test_invalid_bbox(self):
        with self.assertRaises(ValueError):
            m.ImagerySearchRequest(bbox=[180,0,190,1])
    def test_missing_configuration(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(m, "_request_json") as call:
            self.assertEqual(m._search(self.req())["state"], "CONFIGURATION_REQUIRED")
            call.assert_not_called()
    def test_vantor_key_header_and_redaction(self):
        data = {"features":[{"id":"scene", "properties":{"gsd":0.3}, "assets":{"secret":{"href":"secret-key"}}}]}
        with patch.dict(os.environ, {"VIDA_VANTOR_API_KEY":"secret-key"}), patch.object(m, "_request_json", return_value=data) as call:
            r=m._search(self.req())
            self.assertEqual(r["state"], "LIVE")
            self.assertEqual(call.call_args.args[1], {"maxar-api-key":"secret-key"})
            self.assertNotIn("secret-key", str(r))
    def test_up42_auth_and_search(self):
        with patch.dict(os.environ, {"VIDA_UP42_USERNAME":"u","VIDA_UP42_PASSWORD":"p"}), patch.object(m, "_request_json", side_effect=[{"access_token":"token"},{"features":[]}]) as call:
            self.assertEqual(m._search(self.req(provider="UP42"))["state"], "NO_RESULTS")
            self.assertEqual(call.call_count,2)
            self.assertEqual(call.call_args.args[0],"https://api.up42.com/catalog/hosts/oneatlas/stac/search")
    def test_authorization_failure(self):
        with patch.dict(os.environ, {"VIDA_VANTOR_API_KEY":"secret"}), patch.object(m, "_request_json", side_effect=HTTPError("https://api.maxar.com",403,"secret",{},None)):
            r=m._search(self.req())
            self.assertEqual(r["warnings"],["PROVIDER_AUTHORIZATION_FAILED"])
            self.assertNotIn("secret",str(r))
    def test_malformed_response(self):
        with patch.dict(os.environ, {"VIDA_VANTOR_API_KEY":"k"}), patch.object(m, "_request_json", return_value={}):
            self.assertEqual(m._search(self.req())["state"],"ERROR")

if __name__=="__main__":
    unittest.main()
