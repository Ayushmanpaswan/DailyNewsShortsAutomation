import json
import unittest
from unittest.mock import Mock, patch

import facebook_upload
import publisher_auth
from google.auth.exceptions import RefreshError


class PublisherAuthTests(unittest.TestCase):
    @patch("google.oauth2.credentials.Credentials.from_authorized_user_info")
    def test_refresh_without_upload_or_file(self, factory):
        creds = factory.return_value
        creds.valid = True
        creds.granted_scopes = [publisher_auth.YOUTUBE_SCOPE]
        publisher_auth.check_youtube(json.dumps({"refresh_token": "test", "client_id": "test", "client_secret": "test"}))
        creds.refresh.assert_called_once()
        creds.to_json.assert_not_called()

    @patch("google.oauth2.credentials.Credentials.from_authorized_user_info")
    def test_revoked_token_is_redacted(self, factory):
        factory.return_value.refresh.side_effect = RefreshError("sensitive provider detail", {"error": "invalid_grant"})
        with self.assertRaisesRegex(RuntimeError, "invalid_grant") as error:
            publisher_auth.check_youtube(json.dumps({"refresh_token": "test", "client_id": "test", "client_secret": "test"}))
        self.assertNotIn("sensitive provider detail", str(error.exception))

    @patch("facebook_upload.requests.get")
    def test_facebook_190(self, get):
        get.return_value = Mock(ok=False, status_code=401)
        get.return_value.json.return_value = {"error": {"code": 190, "message": "sensitive provider detail"}}
        with self.assertRaisesRegex(RuntimeError, "code 190") as error:
            facebook_upload.verify_page("123", "test", "newsandawarenesstez")
        self.assertNotIn("sensitive provider detail", str(error.exception))

    @patch("facebook_upload.requests.get")
    def test_missing_expected_page_fails_closed(self, get):
        with self.assertRaises(RuntimeError):
            facebook_upload.verify_page("123", "test", "")
        get.assert_not_called()
