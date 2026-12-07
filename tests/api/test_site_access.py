from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import jwt

from app.api import site_access


class SiteAccessSessionTests(unittest.TestCase):
    secret = "test-site-access-secret-at-least-32-bytes"

    def configured(self, *, ttl_seconds: int = 8 * 3600):
        return patch.multiple(
            site_access,
            _SECRET=self.secret,
            _TTL_SECONDS=ttl_seconds,
        )

    def test_session_is_valid_and_has_an_absolute_expiry(self) -> None:
        with self.configured():
            session = site_access.create_site_access_session()
            claims = jwt.decode(session.token, self.secret, algorithms=["HS256"])

            self.assertTrue(site_access.verify_site_access_token(session.token))
            self.assertGreaterEqual(session.max_age, 8 * 3600 - 2)
            self.assertLessEqual(session.max_age, 8 * 3600)
            self.assertEqual(claims["session_version"], site_access._SESSION_VERSION)
            self.assertGreater(claims["exp"], claims["iat"])

    def test_session_cannot_outlive_database_key(self) -> None:
        with self.configured():
            key_expiry = datetime.now(timezone.utc) + timedelta(minutes=5)
            session = site_access.create_site_access_session(key_expiry)

            self.assertGreaterEqual(session.max_age, 298)
            self.assertLessEqual(session.max_age, 300)
            self.assertLessEqual(session.expires_at, key_expiry)

    def test_disabled_key_revokes_its_already_issued_session(self) -> None:
        with self.configured(), patch.object(
            site_access.access_keys_repo, "is_active", return_value=False
        ) as mock_is_active:
            session = site_access.create_site_access_session(key_id=42)

            self.assertFalse(site_access.verify_site_access_token(session.token))
            mock_is_active.assert_called_once_with(42)

    def test_active_key_session_still_verifies(self) -> None:
        with self.configured(), patch.object(
            site_access.access_keys_repo, "is_active", return_value=True
        ):
            session = site_access.create_site_access_session(key_id=42)

            self.assertTrue(site_access.verify_site_access_token(session.token))

    def test_bootstrap_session_has_no_key_id_and_skips_the_database(self) -> None:
        with self.configured(), patch.object(
            site_access.access_keys_repo, "is_active"
        ) as mock_is_active:
            session = site_access.create_site_access_session()

            self.assertTrue(site_access.verify_site_access_token(session.token))
            mock_is_active.assert_not_called()

    def test_legacy_token_without_issue_time_and_version_is_rejected(self) -> None:
        with self.configured():
            legacy_token = jwt.encode(
                {
                    "scope": "site_access",
                    "exp": datetime.now(timezone.utc) + timedelta(days=7),
                },
                self.secret,
                algorithm="HS256",
            )

            self.assertFalse(site_access.verify_site_access_token(legacy_token))

    def test_lowering_ttl_invalidates_older_session(self) -> None:
        with self.configured(ttl_seconds=60):
            now = datetime.now(timezone.utc)
            token = jwt.encode(
                {
                    "scope": "site_access",
                    "session_version": site_access._SESSION_VERSION,
                    "iat": now - timedelta(minutes=2),
                    "exp": now + timedelta(hours=1),
                    "key_id": None,
                },
                self.secret,
                algorithm="HS256",
            )

            self.assertFalse(site_access.verify_site_access_token(token))


if __name__ == "__main__":
    unittest.main()
