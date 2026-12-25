## Conversation history helpers backed by Upstash Redis
# get_history        — load prior turns for a session
# append_turn        — persist a new turn after each exchange
# get_summary        — read the compressed context string
# set_summary        — write the compressed context string
# run_summarization  — call local Ollama to produce a summary (sync)

import os
import logging
from pathlib import Path
from typing import Any, Optional

from dotenv import load_dotenv
from upstash_redis import Redis

load_dotenv()

logger = logging.getLogger(__name__)

_redis = Redis(
    url=os.getenv("UPSTASH_REDIS_REST_URL"),
    token=os.getenv("UPSTASH_REDIS_REST_TOKEN"),
)

_TTL         = int(os.getenv("REDIS_CHAT_HISTORY_TTL_SECONDS", "7776000"))
_SUMMARY_TTL = int(os.getenv("REDIS_SESSION_TTL_SECONDS",      "2592000"))

# SUMMARIZATION_PROVIDER defaults to LLM_PROVIDER so switching the main provider
# automatically switches summarization too; override independently if needed.
_SUMMARIZATION_PROVIDER = (
    os.getenv("SUMMARIZATION_PROVIDER") or os.getenv("LLM_PROVIDER", "ollama")
).lower()

_SUMMARIZATION_URL   = os.getenv("OLLAMA_SUMMARIZATION_URL",   "http://localhost:11434")
_SUMMARIZATION_MODEL = os.getenv("OLLAMA_SUMMARIZATION_MODEL", "ministral-3:3b")
_SUMMARY_MAX_TOKENS  = int(os.getenv("REDIS_HISTORY_SUMMARY_MAX_TOKENS", "150"))
_SUMMARIZATION_PROMPT_FILE = os.getenv(
    "SUMMARIZATION_PROMPT_FILE",
    "data/input/prompts/clockwise_prompt_summarization.md",
)


async def get_history(session_key: str, max_turns: int = 6) -> list[dict[str, Any]]:
    """Return the last max_turns messages for a session as [{"role": ..., "content": ...}]."""
    entries = _redis.lrange(session_key, -max_turns, -1)
    if not entries:
        return []
    items = []
    for entry in entries:
        if isinstance(entry, str):
            if entry.startswith("User: "):
                items.append({"role": "user", "content": entry[6:]})
            elif entry.startswith("AI: "):
                items.append({"role": "assistant", "content": entry[4:]})
    return items


async def append_turn(session_key: str, role: str, content: str, ttl: Optional[int] = None) -> None:
    """Append one turn to the session list and reset the TTL (ttl: retention.conversation_ttl; default
    REDIS_CHAT_HISTORY_TTL_SECONDS). The summary, when there is one, expires with the history."""
    prefix = "User: " if role == "user" else "AI: "
    _redis.rpush(session_key, f"{prefix}{content}")
    _redis.expire(session_key, ttl or _TTL)
    if ttl:
        _redis.expire(_summary_redis_key(session_key), ttl)


async def clear_history(session_key: str) -> None:
    """Delete all history for a session."""
    _redis.delete(session_key)


# ── Summary helpers ───────────────────────────────────────────────────────────

def _summary_redis_key(session_key: str) -> str:
    return f"{session_key}:summary"


def get_summary(session_key: str) -> str | None:
    """Return the stored compressed context string, or None if absent."""
    val = _redis.get(_summary_redis_key(session_key))
    return str(val) if val else None


def set_summary(session_key: str, summary: str, ttl: Optional[int] = None) -> None:
    """Persist a compressed context string with the session TTL (or the conversation's own)."""
    _redis.set(_summary_redis_key(session_key), summary, ex=ttl or _SUMMARY_TTL)


# ── User ↔ conversation index ─────────────────────────────────────────────────

def register_conversation(session_id: str, conversation_id: str, ttl: Optional[int] = None) -> None:
    """Add conversation_id to the customer's conversation set in Redis.
    Key: user:{session_id}:conversations  (Redis Set)
    Used by support agents to retrieve the full interaction history for a customer.
    """
    key = f"user:{session_id}:conversations"
    _redis.sadd(key, conversation_id)
    _redis.expire(key, ttl or _SUMMARY_TTL)


def get_user_conversations(session_id: str) -> list[str]:
    """Return all conversation IDs registered for a customer session."""
    members = _redis.smembers(f"user:{session_id}:conversations")
    return list(members) if members else []


def trim_history(session_key: str, keep_from: int) -> None:
    """Keep only Redis list entries at index keep_from and beyond (0-based absolute).
    Entries appended after a snapshot of length keep_from are preserved.
    If keep_from >= current list length the list becomes empty; this is intentional
    only when called after new turns have already been appended.
    """
    _redis.ltrim(session_key, keep_from, -1)


# Added in front of the conversation when there is an earlier summary: the turns it covers are gone
# from Redis, so whatever the new summary leaves out is lost for good.
_PRIOR_SUMMARY_RULE = (
    "Summary of the earlier part of this conversation (its messages are no longer available):\n"
    "{prior_summary}\n\n"
    "Write one updated summary covering both that earlier part and the new messages below. Keep every "
    "earlier fact that still holds (needs, budget, products, order numbers, decisions, open questions). "
    "When a new message changes a fact, keep only the new value.\n\n"
    "New messages:\n"
)


def run_summarization(turns: list[dict[str, Any]], prior_summary: Optional[str] = None) -> str:
    """
    Synchronous. Compress a list of turns to a short context string.
    prior_summary: the stored summary this one will replace; its facts are carried over.
    Provider is controlled by SUMMARIZATION_PROVIDER (defaults to LLM_PROVIDER).
    Suitable for ThreadPoolExecutor — do not await directly.
    """
    conversation = "\n".join(
        f"{'User' if t['role'] == 'user' else 'Agent'}: {t['content']}"
        for t in turns
    )
    if prior_summary:
        conversation = _PRIOR_SUMMARY_RULE.replace("{prior_summary}", prior_summary) + conversation
    path = Path(_SUMMARIZATION_PROMPT_FILE)
    if not path.is_absolute():
        path = Path(__file__).resolve().parents[3] / path
    prompt = path.read_text(encoding="utf-8").replace("{conversation}", conversation)

    if _SUMMARIZATION_PROVIDER in ("ollama", "ollama_cloud"):
        from langchain_ollama import ChatOllama
        llm = ChatOllama(
            base_url=_SUMMARIZATION_URL,
            model=_SUMMARIZATION_MODEL,
            temperature=0,
            num_predict=_SUMMARY_MAX_TOKENS,
            client_kwargs={
                "headers": {
                    "Authorization": "Bearer " + os.getenv("OLLAMA_API_KEY", "ollama")
                }
            },
        )

    elif _SUMMARIZATION_PROVIDER == "openai":
        from langchain_openai import ChatOpenAI
        llm = ChatOpenAI(
            model=os.getenv("OPENAI_SUMMARIZATION_MODEL") or os.getenv("OPENAI_CHAT_MODEL", "gpt-4.1-mini"),
            api_key=os.getenv("OPENAI_API_KEY"),
            temperature=0,
            max_tokens=_SUMMARY_MAX_TOKENS,
        )

    elif _SUMMARIZATION_PROVIDER == "anthropic":
        from langchain_anthropic import ChatAnthropic
        llm = ChatAnthropic(
            model=os.getenv("ANTHROPIC_SUMMARIZATION_MODEL") or os.getenv("ANTHROPIC_CHAT_MODEL", "claude-haiku-4-5-20251001"),
            api_key=os.getenv("ANTHROPIC_API_KEY"),
            temperature=0,
            max_tokens=_SUMMARY_MAX_TOKENS,
        )

    elif _SUMMARIZATION_PROVIDER == "mistral":
        from langchain_mistralai import ChatMistralAI
        llm = ChatMistralAI(
            mistral_api_key=os.getenv("MISTRAL_API_KEY"),
            model=os.getenv("MISTRAL_SUMMARIZATION_MODEL") or os.getenv("MISTRAL_CHAT_MODEL", "mistral-small-latest"),
            temperature=0,
            max_tokens=_SUMMARY_MAX_TOKENS,
        )

    else:
        raise ValueError(
            f"SUMMARIZATION_PROVIDER '{_SUMMARIZATION_PROVIDER}' not supported. "
            "Set to: ollama | openai | anthropic | mistral"
        )

    response = llm.invoke(prompt)

    if _SUMMARIZATION_PROVIDER in ("ollama", "ollama_cloud"):
        reported_model = response.response_metadata.get("model")
        requested_family = _SUMMARIZATION_MODEL.removesuffix(":latest")
        model_matches = (
            reported_model == _SUMMARIZATION_MODEL
            or (
                _SUMMARIZATION_MODEL.endswith(":latest")
                and isinstance(reported_model, str)
                and reported_model.split(":", 1)[0] == requested_family
            )
        )
        if not model_matches:
            raise RuntimeError(
                "Ollama summarization model mismatch: requested "
                f"{_SUMMARIZATION_MODEL!r}, response reported {reported_model!r}"
            )
        logger.info("Ollama confirmed summarization model %s", reported_model)

    text = (response.content or "").strip()
    if not text:
        # Nothing is stored then, and turns past AGENT_HISTORY_RAW_TURNS no longer reach the agent.
        logger.warning("Summarization returned no text: a reasoning model can spend the whole "
                       "REDIS_HISTORY_SUMMARY_MAX_TOKENS (%d) before writing", _SUMMARY_MAX_TOKENS)
    return text
