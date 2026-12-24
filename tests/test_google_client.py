"""All three token checks reject tokens issued to another application."""
import os
import unittest
from unittest.mock import Mock, patch

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from api.live_map.party.security import authenticate_party_user
from util.auth import verify_google_access_token
from util.location_auth import verify_location_token

CHECKS = {
    "http": (verify_google_access_token, "util.auth"),
    "location": (verify_location_token, "util.location_auth"),
    "party": (lambda token: authenticate_party_user(
        HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)), "api.live_map.party.security"),
}


class GoogleClientTest(unittest.TestCase):
    def verify(self, name, info, clients="ours.apps.example,second"):
        check, module = CHECKS[name]
        response = Mock(status_code=200, json=lambda: {"email": "a@example.test", "email_verified": "true"} | info)
        with patch.dict(os.environ, {"GOOGLE_TOKEN_INFO_URL": "https://auth.example.test", "GOOGLE_CLIENT_IDS": clients}), \
             patch(f"{module}.requests.get", return_value=response):
            return check("token")

    def test_only_our_clients_are_accepted(self):
        for name in CHECKS:
            for info in ({"aud": "ours.apps.example"}, {"audience": "second"}, {"issued_to": "second"}):
                self.assertEqual(self.verify(name, info), "a@example.test")
            for info in ({"aud": "other"}, {}, {"aud": "other", "issued_to": "second"}, {"azp": "second"}):
                with self.subTest(name=name, info=info), self.assertRaises(HTTPException) as raised:
                    self.verify(name, info)
                self.assertEqual(raised.exception.status_code, 401)

    def test_unset_variable_rejects_authentication(self):
        for name in CHECKS:
            with self.assertRaises(HTTPException) as raised:
                self.verify(name, {"aud": "other"}, clients=" ")
            self.assertEqual(raised.exception.status_code, 503)

    def test_email_is_not_logged(self):
        with self.assertLogs("api.auth.google", "INFO") as logs:
            self.verify("http", {"aud": "second"})
        self.assertNotIn("a@example.test", "".join(logs.output))
