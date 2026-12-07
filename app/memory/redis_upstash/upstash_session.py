## UpstashSession — Redis-backed session compatible with OpenAI Agents SDK session protocol
# Used when the agent framework accepts a session= parameter (e.g. OpenAI SDK Runner).
# For CrewAI history injection use conversation_history.py instead.

import os
from dataclasses import dataclass
from typing import Any

from upstash_redis import Redis
from dotenv import load_dotenv

load_dotenv()

_redis = Redis(
    url=os.getenv("UPSTASH_REDIS_REST_URL"),
    token=os.getenv("UPSTASH_REDIS_REST_TOKEN"),
)

_TTL = int(os.getenv("REDIS_CHAT_HISTORY_TTL_SECONDS", "7776000"))


class UpstashSession:
    def __init__(self, session_id: str, ttl: int = _TTL):
        self.session_id = session_id
        self.ttl = ttl

    async def get_items(self) -> list[dict[str, Any]]:
        history = _redis.lrange(self.session_id, -6, -1)
        if not history:
            return []
        items = []
        for entry in history:
            if isinstance(entry, str):
                if entry.startswith("User: "):
                    items.append({"role": "user", "content": entry[6:]})
                elif entry.startswith("AI: "):
                    items.append({"role": "assistant", "content": entry[4:]})
        return items

    async def add_items(self, items: list[dict[str, Any]]) -> None:
        for item in items:
            role = item.get("role", "")
            content = item.get("content", "")
            if role == "user":
                _redis.rpush(self.session_id, f"User: {content}")
            elif role == "assistant":
                _redis.rpush(self.session_id, f"AI: {content}")
        _redis.expire(self.session_id, self.ttl)

    async def pop_item(self) -> dict[str, Any] | None:
        entry = _redis.rpop(self.session_id)
        if not entry:
            return None
        if entry.startswith("User: "):
            return {"role": "user", "content": entry[6:]}
        elif entry.startswith("AI: "):
            return {"role": "assistant", "content": entry[4:]}
        return None

    async def clear_session(self) -> None:
        _redis.delete(self.session_id)


@dataclass
class UserContext:
    user_id: str
    namespace: str
