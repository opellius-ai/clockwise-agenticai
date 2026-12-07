from __future__ import annotations

import unittest
from unittest.mock import patch

from fastapi import HTTPException

from app.api.routes import admin_access_keys as route
from app.db.postgres.repositories.access_keys import DuplicateKeyValue

_FAKE_ROW = {
    "id": 1,
    "key_value": "x",
    "label": None,
    "created_at": "2026-09-10 00:00:00+00",
    "disabled": False,
    "disabled_at": None,
    "first_used_at": None,
    "last_used_at": None,
    "use_count": 0,
    "expires_at": None,
}


class ManualKeyRegexTests(unittest.TestCase):
    def test_accepts_reasonable_values(self) -> None:
        for v in ("a" * 16, "acme-recruiting-2026-q3", "A_b.c~d-" + "0" * 12, "f" * 128):
            self.assertRegex(v, route._MANUAL_KEY_RE)

    def test_rejects_too_short_too_long_or_bad_chars(self) -> None:
        for v in ("short", "x" * 15, "y" * 129, "has space xxxxxxxx", "bad/slash/xxxxxxxx", "off#key#xxxxxxxxx"):
            self.assertNotRegex(v, route._MANUAL_KEY_RE)


class CreateAccessKeyTests(unittest.TestCase):
    def test_blank_key_value_generates_one(self) -> None:
        with patch.object(route.repo, "create_key", return_value=dict(_FAKE_ROW)) as create:
            route.create_access_key(route.CreateKeyInput(keyValue="  "))
        passed_value = create.call_args.args[0]
        self.assertEqual(len(passed_value), 48)  # secrets.token_hex(24)

    def test_valid_manual_value_is_stored_verbatim(self) -> None:
        with patch.object(route.repo, "create_key", return_value=dict(_FAKE_ROW)) as create:
            route.create_access_key(
                route.CreateKeyInput(keyValue="  acme-recruiting-2026-q3  ", label="ACME")
            )
        self.assertEqual(create.call_args.args[0], "acme-recruiting-2026-q3")
        self.assertEqual(create.call_args.args[1], "ACME")

    def test_invalid_manual_value_is_422_and_never_hits_the_repo(self) -> None:
        with patch.object(route.repo, "create_key") as create:
            with self.assertRaises(HTTPException) as ctx:
                route.create_access_key(route.CreateKeyInput(keyValue="tooshort"))
        self.assertEqual(ctx.exception.status_code, 422)
        create.assert_not_called()

    def test_duplicate_value_becomes_409(self) -> None:
        with patch.object(route.repo, "create_key", side_effect=DuplicateKeyValue("dup")):
            with self.assertRaises(HTTPException) as ctx:
                route.create_access_key(
                    route.CreateKeyInput(keyValue="already-taken-key-1234")
                )
        self.assertEqual(ctx.exception.status_code, 409)


if __name__ == "__main__":
    unittest.main()
