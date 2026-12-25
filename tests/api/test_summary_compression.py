"""Compressing a conversation again must not lose what the earlier summary held."""
from __future__ import annotations

import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.api.routes import concierge, sessions
from app.memory.redis_upstash import conversation_history as memory

_TURNS = [{"role": "user", "content": "What does the warranty cover?"}]


class CompressSessionTests(unittest.TestCase):
    def test_earlier_summary_reaches_the_summarizer(self) -> None:
        with patch.object(concierge, "run_summarization", return_value="new") as summarize, \
             patch.object(concierge, "set_summary") as store, \
             patch.object(concierge, "trim_history") as trim:
            asyncio.run(concierge._compress_session("k", _TURNS, 1, 60, "Budget: 5000 EUR."))
        summarize.assert_called_once_with(_TURNS, "Budget: 5000 EUR.")
        store.assert_called_once_with("k", "new", 60)
        trim.assert_called_once_with("k", 1)

    def test_empty_summary_keeps_everything(self) -> None:
        with patch.object(concierge, "run_summarization", return_value=""), \
             patch.object(concierge, "set_summary") as store, \
             patch.object(concierge, "trim_history") as trim:
            asyncio.run(concierge._compress_session("k", _TURNS, 1, 60, "Budget: 5000 EUR."))
        store.assert_not_called()
        trim.assert_not_called()


class RenewSessionTests(unittest.TestCase):
    def test_renew_merges_the_stored_summary(self) -> None:
        with patch.object(sessions, "get_history", AsyncMock(return_value=_TURNS)), \
             patch.object(sessions, "get_summary", return_value="Budget: 5000 EUR."), \
             patch.object(sessions, "run_summarization", return_value="new") as summarize, \
             patch.object(sessions, "set_summary"), \
             patch.object(sessions, "clear_history", AsyncMock()):
            asyncio.run(sessions.renew_session("some-id", None))
        summarize.assert_called_once_with(_TURNS, "Budget: 5000 EUR.")


class SummarizationPromptTests(unittest.TestCase):
    def _prompt(self, prior: str | None) -> str:
        sent: list[str] = []

        class FakeChat:
            def __init__(self, **_: object) -> None: ...

            def invoke(self, prompt: str) -> SimpleNamespace:
                sent.append(prompt)
                return SimpleNamespace(content="ok")

        with patch.object(memory, "_SUMMARIZATION_PROVIDER", "openai"), \
             patch("langchain_openai.ChatOpenAI", FakeChat):
            memory.run_summarization(_TURNS, prior)
        return sent[0]

    def test_prompt_carries_the_earlier_summary(self) -> None:
        prompt = self._prompt("Budget: 5000 EUR.")
        self.assertLess(prompt.index("Budget: 5000 EUR."), prompt.index("What does the warranty cover?"))

    def test_first_compression_prompt_is_unchanged(self) -> None:
        self.assertNotIn("earlier part of this conversation", self._prompt(None))


if __name__ == "__main__":
    unittest.main()
