import unittest
from types import SimpleNamespace
from unittest.mock import patch

from oauthlib.oauth2 import AccessDeniedError, MismatchingStateError

from services.oauth import ADS_SCOPE, GoogleConnection


class GoogleConnectionTests(unittest.TestCase):
    def authorize(self, *, token="new-refresh-token", error=None):
        connection = GoogleConnection(" client-id ", " client-secret ")
        with patch("services.oauth.InstalledAppFlow.from_client_config") as factory:
            flow = factory.return_value
            flow.run_local_server.return_value = SimpleNamespace(refresh_token=token)
            flow.run_local_server.side_effect = error
            connection._authorize()
        self.assertTrue(connection.done.is_set())
        return connection, factory, flow

    def test_success_requests_consent_offline_access_and_local_callback(self):
        connection, factory, flow = self.authorize()
        self.assertEqual(connection.refresh_token, "new-refresh-token")
        self.assertFalse(connection.error)
        self.assertEqual(connection.client_id, "client-id")
        self.assertEqual(factory.call_args.kwargs["scopes"], [ADS_SCOPE])
        self.assertTrue(factory.call_args.kwargs["autogenerate_code_verifier"])
        options = flow.run_local_server.call_args.kwargs
        self.assertEqual(options["bind_addr"], "127.0.0.1")
        self.assertEqual(options["port"], 8765)
        self.assertEqual(options["prompt"], "consent")
        self.assertEqual(options["access_type"], "offline")
        self.assertEqual(options["timeout_seconds"], 180)

    def test_missing_refresh_token_is_failure(self):
        connection, _, _ = self.authorize(token=None)
        self.assertTrue(connection.error)
        self.assertFalse(connection.refresh_token)

    def test_failures_complete_without_exposing_sensitive_details(self):
        for error in (AccessDeniedError(), MismatchingStateError(),
                      OSError("secret callback"), AttributeError(),
                      RuntimeError("secret callback")):
            with self.subTest(error=type(error).__name__):
                connection, _, _ = self.authorize(error=error)
                self.assertTrue(connection.error)
                self.assertNotIn("secret callback", connection.error)
                self.assertFalse(connection.refresh_token)


if __name__ == "__main__":
    unittest.main()
