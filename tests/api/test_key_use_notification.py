from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from app.api import email


class KeyUseNotifyModeTests(unittest.TestCase):
    def mode_for(self, value: str | None) -> str:
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("NOTIFY_ON_KEY_USE", None)
            if value is not None:
                os.environ["NOTIFY_ON_KEY_USE"] = value
            return email.key_use_notify_mode()

    def test_defaults_to_all_when_unset_or_unrecognised(self) -> None:
        self.assertEqual(self.mode_for(None), "all")
        self.assertEqual(self.mode_for("all"), "all")
        self.assertEqual(self.mode_for("something-else"), "all")

    def test_off_and_first_aliases(self) -> None:
        for off in ("off", "OFF", "false", "no", "0", "none"):
            self.assertEqual(self.mode_for(off), "off", off)
        for first in ("first", "First-Use", "first_only"):
            self.assertEqual(self.mode_for(first), "first", first)


class NotifyKeyUsedTests(unittest.TestCase):
    common = dict(
        key_id=7,
        label="Recruiter link, Sept 2026",
        first_used_at="2026-09-10 09:00:00+00",
        last_used_at="2026-09-10 09:00:00+00",
        expires_at=None,
        client_ip="203.0.113.9",
    )

    def call(self, *, mode: str, use_count: int, to: str = "admin@example.com", **overrides):
        with patch.dict(os.environ, {"NOTIFY_ON_KEY_USE": mode, "ADMIN_NOTIFY_EMAIL": to}), patch.object(
            email, "send_email", return_value=True
        ) as send:
            result = email.notify_key_used(**{**self.common, **overrides, "use_count": use_count})
        return result, send

    def test_mode_off_never_sends(self) -> None:
        result, send = self.call(mode="off", use_count=1)
        self.assertFalse(result)
        send.assert_not_called()

    def test_mode_first_sends_only_on_first_use(self) -> None:
        _, send_first = self.call(mode="first", use_count=1)
        send_first.assert_called_once()
        _, send_repeat = self.call(mode="first", use_count=4)
        send_repeat.assert_not_called()

    def test_mode_all_sends_every_time(self) -> None:
        for count in (1, 2, 25):
            _, send = self.call(mode="all", use_count=count)
            send.assert_called_once()

    def test_no_recipient_skips_send(self) -> None:
        result, send = self.call(mode="all", use_count=1, to="")
        self.assertFalse(result)
        send.assert_not_called()

    def test_subject_and_body_carry_key_and_visitor(self) -> None:
        _, send = self.call(mode="all", use_count=1)
        kwargs = send.call_args.kwargs
        self.assertIn("Recruiter link, Sept 2026", kwargs["subject"])
        self.assertIn("first time", kwargs["subject"])
        self.assertIn("203.0.113.9", kwargs["text"])
        self.assertIn("Total uses:  1", kwargs["text"])

    def test_repeat_use_body_reports_the_count(self) -> None:
        _, send = self.call(mode="all", use_count=6)
        text = send.call_args.kwargs["text"]
        self.assertIn("used again — 6 times in total", text)

    def test_unlabelled_key_falls_back_to_id(self) -> None:
        _, send = self.call(mode="all", use_count=1, label=None)
        self.assertIn("key #7", send.call_args.kwargs["subject"])


if __name__ == "__main__":
    unittest.main()
