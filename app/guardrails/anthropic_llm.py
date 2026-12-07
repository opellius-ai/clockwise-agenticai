"""
Claude as a guardrail classifier LLM: a model listed as "anthropic:<model id>" in a guard's
model list (e.g. HYBRID_LLM_FALLBACK_MODELS=mistral-large-4,anthropic:claude-haiku-5-5) is
called through the Anthropic SDK instead of Ollama. Same prompt and the same JSON schema as
the Ollama path (prompt_injection.py / content_llm.py), which parse the answer.

Haiku 5.5: thinking disabled (allowed at its default effort, medium), no temperature (a
non-default value is rejected), structured outputs via output_config.format.

Configuration (.env):
  ANTHROPIC_API_KEY   the Anthropic API key
"""

from __future__ import annotations

import copy
import os
from typing import Any, Optional

import anthropic

PREFIX = "anthropic:"
_client: Optional[anthropic.AsyncAnthropic] = None


def is_anthropic(model: Optional[str]) -> bool:
    return bool(model) and model.startswith(PREFIX)


def _get_client() -> anthropic.AsyncAnthropic:
    global _client
    if _client is None:
        # No SDK retries: a failure moves on to the next model in the guard's list.
        _client = anthropic.AsyncAnthropic(api_key=os.getenv("ANTHROPIC_API_KEY"), max_retries=0)
    return _client


async def aclose() -> None:
    global _client
    if _client is not None:
        await _client.close()
    _client = None


def strict_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Structured outputs require additionalProperties: false on every object."""
    out = copy.deepcopy(schema)

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            if node.get("type") == "object":
                node.setdefault("additionalProperties", False)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(out)
    return out


async def complete(messages: list[dict[str, str]], schema: dict[str, Any], model: str, timeout: float) -> str:
    """The model's text answer, constrained to `schema`. Raises on API errors and refusals."""
    model_id = model[len(PREFIX):] if is_anthropic(model) else model
    system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
    turns = [{"role": m["role"], "content": m["content"]} for m in messages if m["role"] != "system"]
    kwargs: dict[str, Any] = {"system": system} if system else {}   # works on SDK 0.x and 1.x alike
    response = await _get_client().with_options(timeout=timeout).messages.create(
        model=model_id,
        max_tokens=256,
        messages=turns,
        thinking={"type": "disabled"},
        output_config={"format": {"type": "json_schema", "schema": strict_schema(schema)}},
        **kwargs,
    )
    if response.stop_reason == "refusal":
        raise RuntimeError(f"{model_id} refused to classify")
    return "".join(block.text for block in response.content if block.type == "text")
