"""Showcase usage limits: per key per day, global per day, burst, owner unlimited, message length.

Run: .venv/bin/python -m unittest tests.api.test_usage_limits
"""

import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import HTTPException

from app.api import usage_limits as ul


def env(**values):
    return patch.dict(os.environ, {k: str(v) for k, v in values.items()})


class LimitTests(unittest.TestCase):
    def setUp(self):
        ul._local.clear()
        # Redis unavailable: the in-process counter is used (also exercises the fallback).
        self.redis = patch.object(ul, "_get_redis", side_effect=RuntimeError("no redis in tests"))
        self.redis.start()
        self.addCleanup(self.redis.stop)
        self.env = env(CHAT_LIMITS_ENABLED="true", CHAT_DAILY_LIMIT_PER_KEY="3", CHAT_GLOBAL_DAILY_LIMIT="5",
                       CHAT_BURST_PER_MINUTE="100")
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_daily_limit_per_key(self):
        left = [ul.consume("key:1").messages_left for _ in range(3)]
        self.assertEqual(left, [2, 1, 0])
        q = ul.consume("key:1")
        self.assertEqual((q.allowed, q.reason, q.messages_left), (False, "daily", 0))
        self.assertTrue(ul.consume("key:2").allowed)          # another key has its own quota
        self.assertEqual(ul.status("key:1").messages_left, 0)

    def test_refused_message_is_not_counted(self):
        for _ in range(4):
            ul.consume("key:1")
        self.assertEqual(ul._get(ul._keys("key:1")[0]), 3)
        self.assertEqual(ul._get(ul._keys("key:1")[1]), 3)   # global counted only the allowed ones

    def test_global_limit(self):
        for k in ("key:1", "key:1", "key:1", "key:2", "key:2"):
            self.assertTrue(ul.consume(k).allowed)
        q = ul.consume("key:3")
        self.assertEqual((q.allowed, q.reason), (False, "global"))
        self.assertFalse(ul.status("key:3").allowed)

    def test_burst(self):
        with env(CHAT_BURST_PER_MINUTE="2", CHAT_DAILY_LIMIT_PER_KEY="30"):
            self.assertTrue(ul.consume("key:9").allowed)
            self.assertTrue(ul.consume("key:9").allowed)
            q = ul.consume("key:9")
            self.assertEqual((q.allowed, q.reason, q.messages_left), (False, "burst", 28))

    def test_owner_unlimited_and_disabled(self):
        for _ in range(10):
            self.assertTrue(ul.consume(None).allowed)
        self.assertTrue(ul.status(None).unlimited)
        with env(CHAT_LIMITS_ENABLED="false"):
            self.assertTrue(ul.consume("key:1").unlimited)

    def test_visitor_id(self):
        with patch.object(ul, "site_access_identity", return_value={"key_id": 7}):
            self.assertEqual(ul.visitor_id("tok", "s"), "key:7")
        with patch.object(ul, "site_access_identity", return_value={"key_id": None}):
            self.assertIsNone(ul.visitor_id("tok", "s"))     # bootstrap key: the owner
        with patch.object(ul, "site_access_identity", return_value=None):
            self.assertEqual(ul.visitor_id("bad", "s1"), "session:s1")
        self.assertEqual(ul.visitor_id(None, "s2"), "session:s2")

    def test_replies(self):
        self.assertIn("30", ul.refusal_reply(ul.QuotaStatus(False, limit=30, reason="daily")))
        self.assertIn("tomorrow", ul.refusal_reply(ul.QuotaStatus(False, reason="global")))


class EndpointTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        from app.api.routes import concierge
        self.c = concierge
        ul._local.clear()
        self.redis = patch.object(ul, "_get_redis", side_effect=RuntimeError("no redis in tests"))
        self.redis.start()
        self.addCleanup(self.redis.stop)
        self.env = env(CHAT_LIMITS_ENABLED="true", CHAT_DAILY_LIMIT_PER_KEY="1", CHAT_GLOBAL_DAILY_LIMIT="100",
                       CHAT_BURST_PER_MINUTE="100", CHAT_MAX_MESSAGE_CHARS="20",
                       GUARDRAIL_STRATEGY="classifier", SAFEGUARD_MODE="off", INJECTION_GUARD_MODE="off")
        self.env.start()
        self.addCleanup(self.env.stop)
        state = SimpleNamespace(rag_chain=object(), retriever=object(), answer_chain=object(), vector_db=object())
        self.request = SimpleNamespace(app=SimpleNamespace(state=state), cookies={})

    async def send(self, message):
        crew = MagicMock()
        crew.kickoff.return_value = "Hello"
        crew.usage_metrics = None
        body = self.c.ConciergeChatInput(message=message, sessionId="s", conversationId="c1")
        c = self.c
        with patch.object(c, "get_history", new=AsyncMock(return_value=[])), \
                patch.object(c, "get_summary", return_value=None), \
                patch.object(c, "append_turn", new=AsyncMock()), patch.object(c, "register_conversation"), \
                patch.object(c, "build_crew", return_value=crew) as build:
            reply = await c.concierge_agent(body, self.request, MagicMock(), None)
        return reply, build

    async def test_quota_in_reply_then_refused_without_calls(self):
        reply, build = await self.send("hi")
        self.assertEqual((reply.reply, reply.messagesLeft, reply.messageLimit, reply.limitReached), ("Hello", 0, 1, False))
        reply, build = await self.send("hi again")
        self.assertTrue(reply.limitReached)
        self.assertIn("today's 1 messages", reply.reply)
        build.assert_not_called()                              # nothing called once over the limit

    async def test_message_too_long(self):
        with self.assertRaises(HTTPException) as ctx:
            await self.send("x" * 21)
        self.assertEqual(ctx.exception.status_code, 422)

    def test_quota_endpoint(self):
        q = self.c.concierge_quota(self.request, sessionId="s")
        self.assertEqual((q.unlimited, q.messagesLeft, q.messageLimit, q.maxMessageChars), (False, 1, 1, 20))


if __name__ == "__main__":
    unittest.main()
